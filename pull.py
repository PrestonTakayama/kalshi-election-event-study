"""
pull.py -- downloads everything the tracker needs. Run this first, every time you update.

Run:   python pull.py
Needs: pip install requests pandas yfinance

What it pulls (all free, no login):
  1. Stock closing prices, from settings.json "prices_start" to today      -> data/stocks_close.csv
  2. The live prediction markets listed in settings.json                    -> data/live/<id>.csv and data/live/now.json
  3. The Texas governor election odds (only once, since that market is over)-> data/kalshi_hinojosa_*.csv
"""
import os, json, time, datetime as dt
import requests
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
LIVE = os.path.join(DATA, "live")
os.makedirs(LIVE, exist_ok=True)
S = json.load(open(os.path.join(HERE, "settings.json")))
KALSHI = "https://external-api.kalshi.com/trade-api/v2"
POLY = "https://data-api.polymarket.com/v2/prices-history"
LOG = []


def log(msg):
    print(msg)
    LOG.append(msg)


def first(d, *keys):
    """Kalshi has used both plain names and _dollars / _fp names, so try each."""
    for k in keys:
        if isinstance(d, dict) and d.get(k) is not None:
            return d[k]
    return None


def kalshi_candles(series, ticker, start_ts, end_ts, minutes):
    r = requests.get(f"{KALSHI}/series/{series}/markets/{ticker}/candlesticks",
                     params={"start_ts": start_ts, "end_ts": end_ts, "period_interval": minutes}, timeout=60)
    r.raise_for_status()
    rows = []
    for c in r.json().get("candlesticks", []):
        end = int(c["end_period_ts"])
        rows.append({
            "end_period_ts": end,
            "end_utc": dt.datetime.fromtimestamp(end, dt.timezone.utc).strftime("%Y-%m-%d %H:%M"),
            "close": first(c.get("price", {}), "close_dollars", "close"),
            "yes_bid_close": first(c.get("yes_bid", {}), "close_dollars", "close"),
            "yes_ask_close": first(c.get("yes_ask", {}), "close_dollars", "close"),
            "volume": first(c, "volume_fp", "volume"),
        })
    return pd.DataFrame(rows)


# ---------- 1. stock prices ----------
tickers = S["texas_group"] + S["comparison_group"] + list(S["excluded"]) + [S["broad_comparison"]]
try:
    import yfinance as yf
    end = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    close = yf.download(tickers, start=S["prices_start"], end=end, auto_adjust=False)["Close"].dropna(how="all")
    close.to_csv(os.path.join(DATA, "stocks_close.csv"))
    log(f"OK   Stocks: {close.shape[0]} days x {close.shape[1]} tickers, through {close.index[-1].date()}")
    empty = [c for c in close.columns if close[c].isna().all()]
    if empty:
        log(f"WARN No prices came back for: {empty}")
except Exception as e:
    log(f"FAIL Stocks: {e!r}")

# ---------- 2. live prediction markets ----------
now = {"pulled_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M"), "markets": {}}
now_ts = int(time.time())
for m in S["live_markets"]:
    try:
        if m["source"] == "kalshi":
            info = requests.get(f"{KALSHI}/markets/{m['ticker']}", timeout=60)
            info.raise_for_status()
            mk = info.json().get("market", {})
            opened = int(pd.Timestamp(mk.get("open_time", "2026-10-01T00:00:00Z")).timestamp())
            df = kalshi_candles(m["series"], m["ticker"], opened, now_ts, 1440)
            now["markets"][m["id"]] = {
                "last": first(mk, "last_price_dollars", "last_price"),
                "bid": first(mk, "yes_bid_dollars", "yes_bid"),
                "ask": first(mk, "yes_ask_dollars", "yes_ask"),
                "volume": first(mk, "volume_fp", "volume"),
                "volume_24h": first(mk, "volume_24h_fp", "volume_24h"),
                "open_interest": first(mk, "open_interest_fp", "open_interest"),
                "status": mk.get("status"), "close_time": mk.get("close_time"),
            }
        else:  # polymarket
            rows, cursor = [], None
            for _ in range(50):
                params = {"token_id": m["token"], "interval": "max", "bucket_seconds": 43200}
                if cursor:
                    params["cursor"] = cursor
                r = requests.get(POLY, params=params, timeout=60)
                r.raise_for_status()
                body = r.json()
                rows += body.get("data", [])
                page = body.get("pagination") or {}
                cursor = page.get("next_cursor")
                if not page.get("has_more") or not cursor:
                    break
            df = pd.DataFrame(rows)
            if len(df):
                unit = "ms" if df["timestamp"].max() > 1e11 else "s"
                df["end_utc"] = pd.to_datetime(df["timestamp"], unit=unit, utc=True).dt.strftime("%Y-%m-%d %H:%M")
                df = df.rename(columns={"price": "close"})
                now["markets"][m["id"]] = {"last": float(df["close"].iloc[-1])}
        df.to_csv(os.path.join(LIVE, m["id"] + ".csv"), index=False)
        log(f"OK   {m['id']}: {len(df)} rows")
    except Exception as e:
        detail = getattr(getattr(e, "response", None), "text", "")[:200]
        log(f"FAIL {m['id']}: {e!r} {detail}")
json.dump(now, open(os.path.join(LIVE, "now.json"), "w"), indent=1)

# ---------- 3. election odds (that market is finished, so this only runs once) ----------
E = S["election"]
start, stop = int(pd.Timestamp("2026-07-31", tz="UTC").timestamp()), int(pd.Timestamp("2026-11-05", tz="UTC").timestamp())
for minutes, name in [(1440, "kalshi_hinojosa_daily_raw.csv"), (60, "kalshi_hinojosa_hourly_raw.csv")]:
    path = os.path.join(DATA, name)
    if os.path.exists(path):
        log(f"OK   {name}: already saved, skipped")
        continue
    try:
        df = kalshi_candles(E["kalshi_series"], E["kalshi_market"], start, stop, minutes)
        df.to_csv(path, index=False)
        log(f"OK   {name}: {len(df)} rows")
    except Exception as e:
        log(f"FAIL {name}: {e!r}")

open(os.path.join(DATA, "pull_log.txt"), "w").write("\n".join(LOG))
print("\nDone. Next: python build.py")
