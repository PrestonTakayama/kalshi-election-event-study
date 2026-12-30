"""
build.py -- turns the files in data/ into the site (index.html). Run it after pull.py.

Run:   python build.py      (needs: pip install matplotlib)

What it does:
  1. Reads the live odds and the stock prices.
  2. Draws the two live charts into charts/.
  3. Saves today's numbers into snapshots/ so there is a dated record.
  4. Writes index.html with four tabs. The election case study and the method tab come from
     site/case_study.html and site/method.html, which are written by hand and never overwritten.
"""
import os, json
import pandas as pd
import logging
import matplotlib
matplotlib.use("Agg")
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)   # hide the note about fonts this computer lacks
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

HERE = os.path.dirname(os.path.abspath(__file__))
DATA, LIVE, OUT = os.path.join(HERE, "data"), os.path.join(HERE, "data", "live"), os.path.join(HERE, "charts")
S = json.load(open(os.path.join(HERE, "settings.json")))
NOW = json.load(open(os.path.join(LIVE, "now.json")))
EV = pd.Timestamp(S["election"]["reaction_day"])          # Nov 4, the first trading day after the result
THIN = 100                                                 # fewer contracts traded than this and the odds are only a quote
BIG_ODDS_MOVE = 10                                         # points in a week that count as a big move in odds
BLUE, ORANGE, INK, NOTE, GRID = "#257de0", "#f47230", "#191919", "#444444", "#e6e6e6"
LEFT = 0.03
plt.rcParams.update({"font.size": 11, "text.color": INK, "xtick.color": INK, "ytick.color": INK,
                     "axes.edgecolor": GRID, "font.family": ["Arial", "Liberation Sans", "DejaVu Sans"]})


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

close = pd.read_csv(os.path.join(DATA, "stocks_close.csv"), index_col=0, parse_dates=True)
ret = close.pct_change() * 100
texas, comp = ret[S["texas_group"]].mean(axis=1), ret[S["comparison_group"]].mean(axis=1)
gap = texas - comp                                         # the same daily gap the case study uses
typical = gap.loc[:EV].iloc[:-1].std()                     # how big the gap usually was before the election
after = gap.loc[EV:].iloc[1:]                              # every trading day since Nov 4
since = close.loc[EV:]                                    # prices from the Nov 4 close on
grow = lambda names: ((since[names] / since[names].iloc[0] - 1).mean(axis=1) * 100).iloc[1:]   # average of each stock's own move
texas_total, comp_total = grow(S["texas_group"]), grow(S["comparison_group"])
running = texas_total - comp_total                        # Texas group ahead (+) or behind (-), in points
running = pd.concat([pd.Series([0.0], index=[EV]), running])   # both groups start level at the Nov 4 close
big_days = after[after.abs() > 2 * typical]
last_day = close.index[-1]


# ---------- 2. charts ----------
def heading(ax, title, sub):
    kw = dict(xy=(LEFT, 1), xycoords=("figure fraction", "axes fraction"), textcoords="offset points", ha="left", va="bottom")
    ax.annotate(title, xytext=(0, 32), fontsize=13, fontweight="bold", color=INK, **kw)
    ax.annotate(sub, xytext=(0, 13), fontsize=10.5, color=NOTE, **kw)


def style(ax):
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="y", color=GRID, linewidth=1)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %-d"))


def save(fig, name, note):
    fig.text(LEFT, 0.0, note, color=NOTE, fontsize=8.5, va="top")
    fig.savefig(os.path.join(OUT, name), dpi=200, bbox_inches="tight", pad_inches=0.25, facecolor="white")
    plt.close(fig)


start = pd.Timestamp("2026-11-01")
end = max(m["hist"].index[-1] for m in open_markets)
fig, ax = plt.subplots(figsize=(11, 4.6))
fig.subplots_adjust(left=0.08, right=0.98, top=0.84, bottom=0.1)
charted = [m for m in open_markets if len(m["hist"]) >= 10]   # a market needs some history before a line means anything
only_law = all(m["source"] == "polymarket" for m in charted)
for m in charted:
    h = m["hist"].loc[start:]
    color = BLUE if m["source"] == "kalshi" else ORANGE    # blue = the governor's pause, orange = a law
    ax.plot(h.index, h.values, color=color, linewidth=2)
    ax.plot(h.index[-1:], h.values[-1:], "o", color=color, markersize=5)
    ax.text(end + pd.Timedelta(days=2), h.values[-1], f"{h.values[-1]:.0f}%  {m['short']}", va="center", ha="left", fontsize=10)
ax.axvline(pd.Timestamp("2026-11-03"), color=INK, linewidth=1, ymax=0.9)
ax.text(pd.Timestamp("2026-11-03"), 93, "Election", ha="center", va="bottom", fontsize=10)
ax.set_xlim(start - pd.Timedelta(days=2), end + pd.Timedelta(days=16))
ax.set_ylim(0, 100); ax.set_yticks([0, 25, 50, 75, 100]); ax.set_yticklabels(["0%", "25%", "50%", "75%", "100%"])
if only_law:
    heading(ax, "Odds of a data center moratorium law in Texas", "Chance Texas passes one by each date")
else:
    heading(ax, "Odds of a data center pause or moratorium law in Texas", "Chance each one happens. Blue is a pause ordered by the governor, orange is a law.")
style(ax)
save(fig, "live_odds.png", "Source: Polymarket." if only_law else "Sources: Kalshi (pause, midpoint of the buy and sell quotes) and Polymarket (law).")

fig, ax = plt.subplots(figsize=(11, 4.2))
fig.subplots_adjust(left=0.08, right=0.98, top=0.82, bottom=0.1)
ax.axhline(0, color=INK, linewidth=1)
ax.plot(running.index, running.values, color=BLUE, linewidth=2)
ax.plot(running.index[-1:], running.values[-1:], "o", color=BLUE, markersize=5)
ax.text(last_day + pd.Timedelta(days=2), running.iloc[-1], f"{running.iloc[-1]:+.1f} points".replace("-", "\u2212"), va="center", ha="left", fontsize=10)
ax.set_xlim(start - pd.Timedelta(days=2), end + pd.Timedelta(days=16))
top = (int(max(running.max(), 0)) // 5 + 1) * 5
low = -(int(-min(running.min(), 0)) // 5 + 1) * 5
ticks = list(range(low, top + 1, 5))
ax.set_ylim(low - 1, top + 1); ax.set_yticks(ticks)
ax.set_yticklabels([f"+{v}" if v > 0 else str(v).replace("-", "\u2212") for v in ticks])
heading(ax, "Texas group against its peers since the election",
        "Points the Texas group is ahead (+) or behind (\u2212), starting from the Nov 4 close")
style(ax)
save(fig, "live_stocks.png", "Source: Yahoo Finance daily closes. Texas group: " + ", ".join(S["texas_group"]) + ". Peers: " + ", ".join(S["comparison_group"]) + ".")


# ---------- 3. snapshot ----------
pulled = pd.Timestamp(NOW["pulled_at_utc"], tz="UTC").tz_convert("America/New_York")
snap = {"pulled": pulled.strftime("%Y-%m-%d %H:%M ET"), "prices_through": str(last_day.date()),
        "odds": {m["id"]: round(m["now"], 1) for m in markets},
        "texas_since_election": round(texas_total.iloc[-1], 2), "comparison_since_election": round(comp_total.iloc[-1], 2)}
json.dump(snap, open(os.path.join(HERE, "snapshots", pulled.strftime("%Y-%m-%d") + ".json"), "w"), indent=1)


# ---------- 4. the page ----------
def pct(v, signed=False, unit="%", digits=0):
    if v is None or pd.isna(v):
        return "new"
    return (f"{v:+.1f}" if signed else f"{v:.{digits}f}").replace("-", "&minus;") + unit


def traded(m):
    v = m["raw"].get("volume")
    return "not pulled" if v is None else f"{float(v):,.0f}"


updown = lambda v: ("up " if v >= 0 else "down ") + f"{abs(v):.1f}%"
day = lambda d: pd.Timestamp(d).strftime("%b %-d")
groups = []
for m in open_markets:
    if m["group"] not in groups:
        groups.append(m["group"])

live_rows = ""
for g in groups:
    live_rows += f'<tr class="grp"><td colspan="7">{g}</td></tr>\n'
    for m in [x for x in open_markets if x["group"] == g]:
        r = m["raw"]
        quote = lambda k: f"{float(r[k]) * 100:.0f}%" if r.get(k) is not None else "&ndash;"
        count = lambda k: f"{float(r[k]):,.0f}" if r.get(k) is not None else "&ndash;"
        thin = "Thin, quote only" if r.get("volume") is not None and float(r["volume"]) < THIN else ""
        live_rows += (f'<tr><td>{m["label"]}</td><td class="num">{quote("bid")}</td><td class="num">{quote("ask")}</td>'
                      f'<td class="num">{pct(m["now"], digits=1)}</td><td class="num">{count("volume")}</td>'
                      f'<td class="num">{count("open_interest")}</td><td>{thin}</td></tr>\n')

change_rows = ""
for m in open_markets:
    move = None if m["week_ago"] is None else m["now"] - m["week_ago"]
    flag = "Big move" if move is not None and abs(move) >= BIG_ODDS_MOVE else ""
    change_rows += (f'<tr><td>{m["label"]}</td><td class="num">{pct(m["week_ago"], digits=1)}</td><td class="num">{pct(m["now"], digits=1)}</td>'
                    f'<td class="num">{pct(move, True, " pts") if move is not None else "new"}</td><td>{flag}</td></tr>\n')

resolved_rows = "".join(
    f'<tr><td>{m["label"]}</td><td>Closed {day(m["raw"]["close_time"][:10])} at {pct(m["now"])}. {m.get("note", "")}</td></tr>\n'
    for m in markets if m["resolved"])

big_rows = "".join(
    f'<tr><td>{day(d)}</td><td class="num">{pct(texas[d], True)}</td><td class="num">{pct(comp[d], True)}</td><td class="num">{pct(v, True, " pts")}</td></tr>\n'
    for d, v in big_days.items())

read = lambda name: open(os.path.join(HERE, "site", name)).read()
page = read("template.html")
fill = {"UPDATED": f"Odds pulled {day(pulled)}, {pulled.year}. Stock prices through {day(last_day)}, {last_day.year}.",
        "LIVE_ROWS": live_rows, "CHANGE_ROWS": change_rows, "RESOLVED_ROWS": resolved_rows, "BIG_ROWS": big_rows,
        "TEXAS_TOTAL": updown(texas_total.iloc[-1]), "COMP_TOTAL": updown(comp_total.iloc[-1]),
        "RUNNING": f"{abs(running.iloc[-1]):.1f} points " + ("ahead" if running.iloc[-1] >= 0 else "behind"), "DAYS": str(len(after)), "BIG_COUNT": str(len(big_days)),
        "TYPICAL": f"{2 * typical:.1f}", "BIG_ODDS_MOVE": str(BIG_ODDS_MOVE),
        "CASE_STUDY": read("case_study.html"), "METHOD": read("method.html")}
for k, v in fill.items():
    page = page.replace("{{" + k + "}}", v)
open(os.path.join(HERE, "index.html"), "w").write(page)
print(f"Built index.html. {len(open_markets)} open markets, {len(markets) - len(open_markets)} resolved, {len(big_days)} big gap days since the election.")
