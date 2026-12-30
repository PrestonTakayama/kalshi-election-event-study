"""
analysis.py -- Texas governor odds vs Texas-exposed data center stocks.

Run:  python analysis.py
Reads the files in data/ made by pull.py. Prints results and saves data/daily_table.csv.

Basket was set on Dec 17, 2026, after the election result was known.
"""
import os
import numpy as np
import pandas as pd

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
TEXAS = ["CIFR", "GLXY", "IREN", "CORZ", "CLSK"]
COMP = ["APLD", "KEEL"]
COMP_WIDE = ["APLD", "KEEL", "WULF"]          # WULF had its own news on Nov 4, shown only as a check
ELECTION_REACTION_DAY = "2026-11-04"          # first trading day after the result

# Trading days when a basket company's own earnings were the news (first day the market could react).
# These days are dropped from the day-by-day test, because the move is about earnings and not Texas.
EARNINGS_DAYS = {
    "2026-08-04": "CIFR Q2 (before the open)",
    "2026-08-05": "GLXY Q2 (before the open)",
    "2026-08-07": "CLSK fiscal Q3 (after the close Aug 6)",
    "2026-08-10": "KEEL Q2",
    "2026-08-28": "IREN FY26 (after the close Aug 27)",
    "2026-10-08": "APLD fiscal Q1 (after the close Oct 7)",
    "2026-10-27": "GLXY Q3 (before the open)",
    "2026-11-02": "CIFR Q3 (before the open)",
}

# ---------- stock returns ----------
px = pd.read_csv(os.path.join(DATA, "stocks_close.csv"), index_col=0, parse_dates=True)
ret = px.pct_change().dropna(how="all") * 100          # daily % change

# ---------- odds at the 4pm ET stock close ----------
h = pd.read_csv(os.path.join(DATA, "kalshi_hinojosa_hourly_raw.csv"))
h["et"] = (pd.to_datetime(h["end_period_ts"], unit="s", utc=True)
             .dt.tz_convert("America/New_York").dt.tz_localize(None))
h = h.set_index("et").sort_index()
mid = (h["yes_bid_close"] + h["yes_ask_close"]) / 2    # quote midpoint, exists even with no trades
h["odds"] = h["close"].fillna(mid).ffill()             # last trade, else midpoint, else carry forward
h["odds_mid"] = mid.ffill()

def odds_at_close(col):
    out = {}
    for d in px.index:
        cut = d + pd.Timedelta(hours=16)               # 4:00pm ET that day
        s = h.loc[:cut, col]
        out[d] = s.iloc[-1] * 100 if len(s) else np.nan
    return pd.Series(out)

odds = odds_at_close("odds")
odds_m = odds_at_close("odds_mid")

t = pd.DataFrame({
    "texas": ret[TEXAS].mean(axis=1),
    "comp": ret[COMP].mean(axis=1),
    "comp_wide": ret[COMP_WIDE].mean(axis=1),
    "qqq": ret["QQQ"],
    "odds": odds, "d_odds": odds.diff(), "d_odds_mid": odds_m.diff(),
})
t["gap"] = t["texas"] - t["comp"]
t["gap_wide"] = t["texas"] - t["comp_wide"]
t["gap_qqq"] = t["texas"] - t["qqq"]
t = t.dropna(subset=["texas"])
t.round(3).to_csv(os.path.join(DATA, "daily_table.csv"))

ev = pd.Timestamp(ELECTION_REACTION_DAY)
pre = t.loc[t.index < ev].dropna(subset=["d_odds"])

# ---------- 1. election reaction day ----------
print("=== 1. Nov 4, the first trading day after the result ===")
print(ret.loc[ev, TEXAS + COMP + ["WULF", "QQQ"]].round(2).to_string())
print(f"\nTexas group avg {t.loc[ev,'texas']:.2f}%   comparison avg {t.loc[ev,'comp']:.2f}%   QQQ {t.loc[ev,'qqq']:.2f}%")
odds_before = odds.loc[pd.Timestamp('2026-11-03')]
print(f"Hinojosa odds at the Nov 3 close: {odds_before:.0f}%  -> jump to 100 = {100-odds_before:.0f} points")
for name in ["gap", "gap_qqq", "gap_wide"]:
    g = t.loc[ev, name]
    print(f"{name:9s} {g:7.2f} pts   per 1 point of odds: {g/(100-odds_before):.3f}")

# ---------- 2. how unusual was that gap? ----------
print("\n=== 2. Nov 4 gap ranked against every earlier day ===")
for name in ["gap", "gap_qqq", "gap_wide"]:
    s = t.loc[t.index < ev, name].dropna()
    g = t.loc[ev, name]
    worse = int((s <= g).sum())
    print(f"{name:9s} Nov 4 = {g:6.2f}   earlier days: {len(s)}   days at least that negative: {worse}   "
          f"typical day (std) {s.std():.2f}   most negative earlier day {s.min():.2f} on {s.idxmin().date()}")

# ---------- 3. day-by-day test before the election ----------
def ols(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    n = len(x); xm, ym = x.mean(), y.mean()
    sxx = ((x - xm) ** 2).sum()
    b = ((x - xm) * (y - ym)).sum() / sxx
    resid = y - ym - b * (x - xm)
    se = np.sqrt((resid ** 2).sum() / (n - 2) / sxx)
    r = np.corrcoef(x, y)[0, 1]
    return n, b, se, r

print("\n=== 3. Before the election: daily change in odds vs the gap ===")
print(f"days: {len(pre)}  ({pre.index[0].date()} to {pre.index[-1].date()})   odds range {pre['odds'].min():.0f}% to {pre['odds'].max():.0f}%")
for yname in ["gap", "gap_qqq", "gap_wide"]:
    for xname in ["d_odds", "d_odds_mid"]:
        n, b, se, r = ols(pre[xname], pre[yname])
        print(f"{yname:9s} on {xname:10s}  slope {b:7.3f} (se {se:.3f}, t {b/se:5.2f})  r {r:5.2f}  n {n}")
clean = pre.drop(pd.to_datetime(list(EARNINGS_DAYS)), errors="ignore")
print(f"\nSame test without the {len(pre) - len(clean)} earnings days ({len(clean)} days):")
for yname in ["gap", "gap_qqq", "gap_wide"]:
    n, b, se, r = ols(clean["d_odds"], clean[yname])
    print(f"{yname:9s} on d_odds      slope {b:7.3f} (se {se:.3f}, t {b/se:5.2f})  r {r:5.2f}  n {n}")
s2 = t.loc[t.index < ev, "gap"].drop(pd.to_datetime(list(EARNINGS_DAYS)), errors="ignore").dropna()
print(f"Nov 4 gap vs earlier non-earnings days: {len(s2)} days, most negative {s2.min():.2f} on {s2.idxmin().date()}, typical day (std) {s2.std():.2f}")

big = pre[pre["d_odds"].abs() >= 4]
print(f"\nDays the odds moved 4+ points ({len(big)}):")
print(big[["odds", "d_odds", "texas", "comp", "gap", "qqq"]].round(2).to_string())
up, dn = big[big.d_odds > 0]["gap"], big[big.d_odds < 0]["gap"]
print(f"avg gap on big up-days for Hinojosa: {up.mean():.2f} (n={len(up)})   on big down-days: {dn.mean():.2f} (n={len(dn)})")
