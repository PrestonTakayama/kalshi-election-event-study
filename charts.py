"""
charts.py -- draws the three charts for the page from the files in data/.

Run:  python charts.py      (needs: pip install matplotlib)
Run analysis.py first, since it makes data/daily_table.csv.
"""
import os
import pandas as pd
import logging
import matplotlib
matplotlib.use("Agg")
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)   # hide the note about fonts this computer lacks
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

HERE = os.path.dirname(os.path.abspath(__file__))
DATA, OUT = os.path.join(HERE, "data"), os.path.join(HERE, "charts")
os.makedirs(OUT, exist_ok=True)

BLUE, ORANGE, SLATE = "#257de0", "#f47230", "#7d8a99"      # main line, highlighted day, ordinary days
INK, NOTE, GRID = "#191919", "#444444", "#e6e6e6"            # text, small notes, gridlines
LEFT = 0.03                                                  # every title and note starts at this left edge
plt.rcParams.update({"font.size": 11, "text.color": INK, "xtick.color": INK, "ytick.color": INK,
                     "axes.edgecolor": GRID, "font.family": ["Arial", "Liberation Sans", "DejaVu Sans"]})


def heading(ax, title, sub):
    """Title, then one plain line saying what the y-axis numbers are. Both flat, both lined up on the left."""
    kw = dict(xy=(LEFT, 1), xycoords=("figure fraction", "axes fraction"), textcoords="offset points", ha="left", va="bottom")
    ax.annotate(title, xytext=(0, 32), fontsize=13, fontweight="bold", color=INK, **kw)
    ax.annotate(sub, xytext=(0, 13), fontsize=10.5, color=NOTE, **kw)


def style(ax):
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="y", color=GRID, linewidth=1)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def signed(ax, ticks):
    """Y-axis numbers written as +5, 0, -5 so the direction is obvious."""
    ax.set_yticks(ticks)
    ax.set_yticklabels([f"+{v}" if v > 0 else str(v).replace("-", "\u2212") for v in ticks])


def save(fig, name, note):
    fig.text(LEFT, 0.0, note, color=NOTE, fontsize=8.5, va="top")
    fig.savefig(os.path.join(OUT, name), dpi=200, bbox_inches="tight", pad_inches=0.25, facecolor="white")
    plt.close(fig)


table = pd.read_csv(os.path.join(DATA, "daily_table.csv"), index_col=0, parse_dates=True)
EV = pd.Timestamp("2026-11-04")                       # first trading day after the result
full = table.loc[:EV]                                 # every day in the data up to Nov 4 (chart 3)
t = table.loc["2026-07-31":EV]                        # chart 1 starts where the odds data starts
BOX = dict(facecolor="white", edgecolor="none", pad=2)

# ---------- chart 1: odds on top, Texas group vs comparison group below ----------
odds = t["odds"].copy()
odds.loc[EV] = 100.0                                  # the result was known before the Nov 4 open
close = pd.read_csv(os.path.join(DATA, "stocks_close.csv"), index_col=0, parse_dates=True).loc[t.index[0]:EV]
total = lambda names: (close[names] / close[names].iloc[0] - 1).mean(axis=1) * 100   # average of each stock's move since Jul 31
rel = total(["CIFR", "GLXY", "IREN", "CORZ", "CLSK"]) - total(["APLD", "KEEL"])
n3 = pd.Timestamp("2026-11-03")
label_x = EV + pd.Timedelta(days=3)                   # labels sit in the empty space right of the line's end

fig, (a, b) = plt.subplots(2, 1, figsize=(9, 7), sharex=True)
fig.subplots_adjust(left=0.09, right=0.98, top=0.9, bottom=0.08, hspace=0.5)
a.plot(odds.index, odds.values, color=BLUE, linewidth=2)
a.set_xlim(t.index[0] - pd.Timedelta(days=4), EV + pd.Timedelta(days=30))
a.set_ylim(0, 105); a.set_yticks([0, 25, 50, 75, 100]); a.set_yticklabels(["0%", "25%", "50%", "75%", "100%"])
heading(a, "Kalshi odds of a Hinojosa win", "Chance of a win, read at 4pm Eastern each trading day")
a.text(label_x, 100, "100%\nshe wins", va="center", ha="left", fontsize=10.5, linespacing=1.4, bbox=BOX)
a.text(label_x, odds.loc[n3], f"{odds.loc[n3]:.0f}%\nthe day before", va="center", ha="left", fontsize=10.5, linespacing=1.4, bbox=BOX)
style(a)

b.axhline(0, color=INK, linewidth=1)
b.plot(rel.index, rel.values, color=BLUE, linewidth=2)
b.set_ylim(-12, 11); signed(b, [-10, -5, 0, 5, 10])
heading(b, "Texas group against its peers, running total since Jul 31",
        "Points the Texas group is ahead (+) or behind (\u2212)")
b.text(label_x, rel.loc[EV], "Nov 4\nthe day after\nshe won", va="center", ha="left",
       fontsize=10.5, linespacing=1.4, bbox=BOX)
b.set_xticks(pd.to_datetime(["2026-08-01", "2026-09-01", "2026-10-01", "2026-11-01"]))
b.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
style(b)
save(fig, "1_odds_vs_stocks.png",
     "Texas group: CIFR, GLXY, IREN, CORZ, CLSK.  Peers: APLD, KEEL.  Sources: Kalshi, Yahoo Finance.")

# ---------- chart 2: election night, hour by hour ----------
h = pd.read_csv(os.path.join(DATA, "kalshi_hinojosa_hourly_raw.csv"))
h["et"] = pd.to_datetime(h["end_period_ts"], unit="s", utc=True).dt.tz_convert("America/New_York").dt.tz_localize(None)
h = h.set_index("et").sort_index()
mid = (h["yes_bid_close"] + h["yes_ask_close"]) / 2
h["odds"] = h["close"].fillna(mid).ffill() * 100
n = h.loc["2026-11-03 08:00":"2026-11-04 00:00", "odds"]

fig, ax = plt.subplots(figsize=(9, 4.6))
fig.subplots_adjust(left=0.09, right=0.98, top=0.84, bottom=0.12)
close = pd.Timestamp("2026-11-03 16:00")
ax.vlines(close, 0, 100, color=NOTE, linewidth=1)     # stops at 100 so it does not run through its label
ax.text(close, 104, "Stock market closes, 4pm", fontsize=10, ha="center", va="bottom")
ax.plot(n.index, n.values, color=BLUE, linewidth=2, marker="o", markersize=4)
for ts, dx, dy, ha in [("2026-11-03 16:00", -8, 10, "right"), ("2026-11-03 20:00", 0, -16, "center"),
                        ("2026-11-03 21:00", -10, 0, "right"), ("2026-11-03 22:00", 10, -4, "left")]:
    ts = pd.Timestamp(ts)
    ax.annotate(f"{n.loc[ts]:.0f}%", xy=(ts, n.loc[ts]), xytext=(dx, dy), textcoords="offset points", ha=ha, va="center")
ax.set_ylim(0, 112); ax.set_yticks([0, 25, 50, 75, 100]); ax.set_yticklabels(["0%", "25%", "50%", "75%", "100%"])
ax.xaxis.set_major_locator(mdates.HourLocator(byhour=[8, 12, 16, 20, 0]))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%-I%p"))
heading(ax, "Election night, Nov 3", "Kalshi odds of a Hinojosa win, hour by hour (Eastern time)")
style(ax)
save(fig, "2_election_night.png", "Each point is the last price in that hour.  Source: Kalshi.")

# ---------- chart 3: the gap on every day, with Nov 4 highlighted ----------
g = full.loc[full.index <= EV, "gap"].dropna()
gev = g.loc[EV]
before = g.loc[g.index < EV]
x = range(len(g))                                     # one slot per trading day, so weekends leave no holes
worst = before.idxmin(); wi = list(g.index).index(worst)

fig, ax = plt.subplots(figsize=(9, 5))
fig.subplots_adjust(left=0.09, right=0.98, top=0.85, bottom=0.11)
ax.bar(x, g.values, color=[ORANGE if d == EV else SLATE for d in g.index], width=0.8)
ax.axhline(0, color=INK, linewidth=1)
ax.text(len(g) - 1.9, -7.5, f"Nov 4, day after the election\n{abs(gev):.1f} points worse",
        ha="right", va="center", fontsize=10.5, linespacing=1.4)
ax.text(wi + 0.5, before.min() - 0.5, f"Next worst day\n{worst:%b %-d}, {abs(before.min()):.1f} points worse",
        ha="right", va="top", fontsize=10.5, linespacing=1.4)
firsts = [i for i, d in enumerate(g.index) if i > 0 and d.month != g.index[i - 1].month]
ax.set_xticks(firsts); ax.set_xticklabels([g.index[i].strftime("%b") for i in firsts])
ax.set_ylim(-11.5, 6); signed(ax, [-10, -5, 0, 5])
heading(ax, "How the Texas group did against its peers, day by day",
        "Points the Texas group did better (+) or worse (\u2212) than its peers that day")
style(ax)
save(fig, "3_nov4_vs_other_days.png",
     f"One bar per trading day, {g.index[0]:%b %-d} to Nov 4, 2026.  Texas group: CIFR, GLXY, IREN, CORZ, CLSK.  Peers: APLD, KEEL.")
print("Saved 3 charts to", OUT)
