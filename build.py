"""
build.py -- turns the files in data/ into the site (index.html). Run it after pull.py.

Run:   python build.py      (needs: pip install pandas)

What it does:
  1. Reads the live odds and the stock prices.
  2. Works out the numbers for the Market snapshot and Weekly changes tabs.
  3. Saves today's numbers into snapshots/ so there is a dated record.
  4. Writes index.html from site/template.html. The template holds the page design, the election
     study and the method tab, which are written by hand. build.py only fills in the {{...}} slots.
"""
import os, json
from datetime import datetime
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DATA, LIVE = os.path.join(HERE, "data"), os.path.join(HERE, "data", "live")
S = json.load(open(os.path.join(HERE, "settings.json")))
NOW = json.load(open(os.path.join(LIVE, "now.json")))
EV = pd.Timestamp(S["election"]["reaction_day"])          # Nov 4, the first trading day after the result
THIN = 100                                                 # fewer contracts traded than this and the odds are only a quote
BIG_ODDS_MOVE = 10                                         # points in a week that count as a big move in odds
CHART_START = pd.Timestamp("2026-11-01")                   # the law chart starts just before the election
MINUS = "\u2212"


# ---------- 1. read the data ----------
def odds_history(m):
    """One number per day, in percent, for one market."""
    df = pd.read_csv(os.path.join(LIVE, m["id"] + ".csv"))
    if df.empty:
        return pd.Series(dtype=float)
    if m["source"] == "kalshi":
        # Kalshi's daily bar ends at midnight Eastern, so it covers the day before its timestamp.
        day = pd.to_datetime(df["end_period_ts"], unit="s", utc=True).dt.tz_convert("America/New_York").dt.normalize() - pd.Timedelta(days=1)
        mid = (df["yes_bid_close"] + df["yes_ask_close"]) / 2    # halfway between the best buy and sell quotes
        value = mid.where(mid.notna(), df["close"])              # this market trades so rarely that the last trade can be days old
    else:
        day = pd.to_datetime(df["end_utc"], utc=True).dt.tz_convert("America/New_York").dt.normalize()
        value = df["close"]
    s = pd.Series(value.values * 100, index=day.dt.tz_localize(None)).dropna()
    return s.groupby(level=0).last()


def live_now(m):
    """The latest odds in percent, plus how much has traded."""
    n = NOW["markets"].get(m["id"], {})
    if m["source"] == "kalshi" and n.get("status") == "active" and float(n["ask"]) > 0:
        return (float(n["bid"]) + float(n["ask"])) / 2 * 100, n
    return float(n.get("last", "nan")) * 100, n


markets = []
for m in S["live_markets"]:
    hist = odds_history(m)
    now, raw = live_now(m)
    week_ago = hist.loc[:hist.index[-1] - pd.Timedelta(days=7)]
    markets.append({**m, "hist": hist, "now": now, "raw": raw,
                    "resolved": raw.get("status") in ("finalized", "settled", "closed", "determined"),
                    "week_ago": week_ago.iloc[-1] if len(week_ago) else None})
open_markets = [m for m in markets if not m["resolved"]]
pauses = [m for m in open_markets if m.get("series") == "KXTXDCPAUSE"]      # Kalshi, a pause ordered by the governor
laws = [m for m in open_markets if m["source"] == "polymarket"]              # Polymarket, a law passed by the legislature

close = pd.read_csv(os.path.join(DATA, "stocks_close.csv"), index_col=0, parse_dates=True)
ret = close.pct_change() * 100
texas, comp = ret[S["texas_group"]].mean(axis=1), ret[S["comparison_group"]].mean(axis=1)
gap = texas - comp                                         # the same daily gap the election study uses
typical = gap.loc[:EV].iloc[:-1].std()                     # how big the gap usually was before the election
after = gap.loc[EV:].iloc[1:]                              # every trading day since Nov 4
since = close.loc[EV:]                                    # prices from the Nov 4 close on
each = (since.iloc[-1] / since.iloc[0] - 1) * 100         # each stock's own move since the Nov 4 close
grow = lambda names: ((since[names] / since[names].iloc[0] - 1).mean(axis=1) * 100).iloc[1:]   # average of each stock's own move
texas_total, comp_total = grow(S["texas_group"]), grow(S["comparison_group"])
running = texas_total - comp_total                        # Texas group ahead (+) or behind (-), in points
running = pd.concat([pd.Series([0.0], index=[EV]), running])   # both groups start level at the Nov 4 close
big_days = after[after.abs() > 2 * typical]
last_day = close.index[-1]


# ---------- 2. snapshot ----------
pulled = pd.Timestamp(NOW["pulled_at_utc"], tz="UTC").tz_convert("America/New_York")
snap = {"pulled": pulled.strftime("%Y-%m-%d %H:%M ET"), "prices_through": str(last_day.date()),
        "odds": {m["id"]: round(m["now"], 1) for m in markets},
        "texas_since_election": round(texas_total.iloc[-1], 2), "comparison_since_election": round(comp_total.iloc[-1], 2)}
json.dump(snap, open(os.path.join(HERE, "snapshots", pulled.strftime("%Y-%m-%d") + ".json"), "w"), indent=1)


# ---------- 3. the tables and sentences ----------
def pct(v, signed=False, unit="%", digits=0):
    if v is None or pd.isna(v):
        return "new"
    return (f"{v:+.1f}" if signed else f"{v:.{digits}f}").replace("-", "&minus;") + unit


def bar(v):
    """The odds as a number with a thin bar under it."""
    return f'{pct(v, digits=1)}<span class="obar" style="--w:{v:.1f}%"></span>'


updown = lambda v: ("up " if v >= 0 else "down ") + f"{abs(v):.1f}%"
day = lambda d: pd.Timestamp(d).strftime("%b %-d")
iso = lambda d: pd.Timestamp(d).strftime("%Y-%m-%d")
groups = []
for m in open_markets:
    if m["group"] not in groups:
        groups.append(m["group"])

live_rows = ""
for g in groups:
    live_rows += f'  <tr class="grp"><td colspan="7">{g}</td></tr>\n'
    for m in [x for x in open_markets if x["group"] == g]:
        r = m["raw"]
        quote = lambda k: f"{float(r[k]) * 100:.0f}%" if r.get(k) is not None else "&ndash;"
        count = lambda k: f"{float(r[k]):,.0f}" if r.get(k) is not None else "&ndash;"
        note = "Thin, quote only" if r.get("volume") is not None and float(r["volume"]) < THIN else ""
        if m["source"] == "polymarket":
            note = "Last observation " + day(m["hist"].index[-1])
        live_rows += (f'<tr><td>{m["label"]}</td><td class="num">{quote("bid")}</td><td class="num">{quote("ask")}</td>'
                      f'<td class="num">{bar(m["now"])}</td><td class="num">{count("volume")}</td>'
                      f'<td class="num">{count("open_interest")}</td><td>{note}</td></tr>\n')

change_rows = ""
for m in open_markets:
    move = None if m["week_ago"] is None else m["now"] - m["week_ago"]
    flag = "Big move" if move is not None and abs(move) >= BIG_ODDS_MOVE else ""
    change_rows += (f'<tr><td>{m["label"]}</td><td class="num">{pct(m["week_ago"], digits=1)}</td><td class="num">{bar(m["now"])}</td>'
                    f'<td class="num">{pct(move, True, " pts") if move is not None else "new"}</td><td>{flag}</td></tr>\n')

resolved_rows = "".join(
    f'<tr><td>{m["label"]}</td><td>Closed {day(m["raw"]["close_time"][:10])} at {pct(m["now"])}. {m.get("note", "")}</td></tr>\n'
    for m in markets if m["resolved"])

big_rows = "".join(
    f'<tr><td>{day(d)}</td><td class="num">{pct(texas[d], True)}</td><td class="num">{pct(comp[d], True)}</td><td class="num">{pct(v, True, " pts")}</td></tr>\n'
    for d, v in big_days.items())

# One box per stock with its move since the Nov 4 close. Texas stocks first, best to worst, then the peers.
order = sorted(S["texas_group"], key=lambda name: -each[name]) + S["comparison_group"]
longest = max(40, each[order].abs().max())                 # the bar under each number is drawn against this
strip = ""
for name in order:
    is_texas = name in S["texas_group"]
    move = each[name]
    shown = ("+" if move > 0 else MINUS if move < 0 else "") + f"{abs(move):.1f}%"
    strip += (f'<div class="{"tx" if is_texas else "pr"}"><small>{"Texas" if is_texas else "Peer"}</small><b>{name}</b>'
              f'<em>{shown}</em><i style="--w:{abs(move) / longest * 100:.0f}%"></i></div>')

all_thin = all(m["raw"].get("volume") is not None and float(m["raw"]["volume"]) < THIN for m in pauses)
pause_sub = f"Kalshi quote midpoints on {day(pulled)}." + (" Thinly traded." if all_thin else "")


# ---------- 4. the chart data ----------
def rows(pairs):
    """Turns a list of rows into the lines the page's charts read."""
    return ",\n".join("      " + json.dumps(p) for p in pairs)


deadline = lambda m: datetime.strptime(m["ticker"].split("-")[-1], "%y%b%d").strftime("%Y-%m-%d")   # 27FEB01 -> 2027-02-01
law_lines = ",\n".join(
    '      {name: ' + json.dumps(m["short"]) + ', data: [\n'
    + rows([iso(d), round(float(v), 2)] for d, v in m["hist"].loc[CHART_START:].items()).replace("      [", "        [") + '\n      ]}'
    for m in laws)
live_data = f"""    // After the election. Each row holds the date and cumulative gap in points.
    after: [
{rows([iso(d), round(float(v), 5)] for d, v in running.items())}
    ],

    // Texas law contracts by deadline. Each row holds the date and odds in percent.
    law: [
{law_lines}
    ],

    // Governor's pause contracts. Each row holds the deadline and the quote midpoint in percent.
    pause: [
{rows([deadline(m), round(m["now"], 1)] for m in pauses)}
    ],

    // Trading days after November 4. Each row holds the date, Texas %, peers % and gap in points.
    post: [
{rows([iso(d), round(float(texas[d]), 3), round(float(comp[d]), 3), round(float(v), 3)] for d, v in after.items())}
    ],
    postThreshold: {2 * typical:.3f},
"""


# ---------- 5. the page ----------
page = open(os.path.join(HERE, "site", "template.html"), encoding="utf-8").read()
fill = {"UPDATED": f"Odds pulled {day(pulled)}, {pulled.year}. Stock prices through {day(last_day)}, {last_day.year}.",
        "PULLED": f"{day(pulled)}, {pulled.year}", "PAUSE_SUB": pause_sub,
        "THROUGH_LONG": last_day.strftime("%B %-d, %Y"), "THROUGH_DAY": last_day.strftime("%B %-d"), "THROUGH_SHORT": day(last_day),
        "LIVE_ROWS": live_rows, "CHANGE_ROWS": change_rows, "RESOLVED_ROWS": resolved_rows, "BIG_ROWS": big_rows, "STRIP": strip,
        "TEXAS_TOTAL": updown(texas_total.iloc[-1]), "COMP_TOTAL": updown(comp_total.iloc[-1]),
        "RUNNING": f"{abs(running.iloc[-1]):.1f} points " + ("ahead" if running.iloc[-1] >= 0 else "behind"), "DAYS": str(len(after)), "BIG_COUNT": str(len(big_days)),
        "TYPICAL": f"{2 * typical:.1f}", "BIG_ODDS_MOVE": str(BIG_ODDS_MOVE), "LIVE_DATA": live_data}
for k, v in fill.items():
    page = page.replace("{{" + k + "}}", v)
if "{{" in page:
    raise SystemExit("A {{...}} slot in site/template.html was not filled. Check the names in the template against build.py.")
open(os.path.join(HERE, "index.html"), "w", encoding="utf-8").write(page)
print(f"Built index.html. {len(open_markets)} open markets, {len(markets) - len(open_markets)} resolved, {len(big_days)} big gap days since the election.")
