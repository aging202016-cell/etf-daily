#!/usr/bin/env python3
"""Daily US market chart pack for the LINE Official Account.

Produces 4 images (global indices, sector ETFs, hedges / risk appetite,
key ratios), each panel with daily candles + SMA20/55/200, writes them to
charts/ with the Taipei date in the file name, and updates line_body.json
(the LINE broadcast payload that Make posts as-is).

Env vars:
  FORCE=1    build even if there is no new US session today (manual runs)
  OFFLINE=1  skip yfinance and use only the cached CSVs in data/yf/
"""
import os, sys, json, math, glob, time, datetime as dt
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "data", "yf")
CHARTS = os.path.join(ROOT, "charts")
RAW = "https://raw.githubusercontent.com/aging202016-cell/etf-daily/main/charts/"
SHOW = 126          # ~6 months of candles
RATIO_SHOW = 252    # ~1 year for ratio lines
KEEP_DAYS = 30      # keep old images this long so earlier LINE messages still open

# ---------------------------------------------------------------- font
for p in ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
          "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
          "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"]:
    if os.path.exists(p):
        fm.fontManager.addfont(p)
        matplotlib.rcParams["font.family"] = fm.FontProperties(fname=p).get_name()
        break
matplotlib.rcParams["axes.unicode_minus"] = False

BG, PANEL, GRID, FG = "#0b0b0b", "#141414", "#2a2a2a", "#e8e8e8"
UP, DOWN = "#ff4545", "#2ecc71"          # 紅漲綠跌
SMA_STYLE = [(20, "#f1c40f", 1.0), (55, "#c08a3e", 1.0), (200, "#ff3df5", 2.2)]

# ---------------------------------------------------------------- groups
G1 = ("全球指數", [("SPY", "美股大盤"), ("QQQ", "那斯達克100"), ("IWM", "美國小型股"),
                 ("VGK", "歐洲"), ("EWJ", "日本"), ("FXI", "中國"),
                 ("EWT", "台灣"), ("EEM", "新興市場")])
CAT_COLOR = {"攻擊": "#e74c3c", "循環": "#f39c12", "防守": "#27ae60", "其他": "#7f8c8d"}
G2 = ("類股板塊", [("XLK", "科技", "攻擊"), ("XLY", "非必需消費", "攻擊"), ("XLC", "通訊", "攻擊"),
                 ("XLF", "金融", "攻擊"), ("XLI", "工業", "循環"), ("XLB", "原物料", "循環"),
                 ("XLE", "能源", "循環"), ("XLU", "公用事業", "防守"), ("XLP", "必需消費", "防守"),
                 ("XLV", "醫療", "防守"), ("XLRE", "不動產", "其他"), ("SMH", "半導體", "其他"), ("BUG", "資安", "其他"),
                 ("RSP", "等權重S&P500", "其他"), ("BRK-B", "波克夏", "其他")])
G3 = ("避險／風險偏好", [("GLD", "黃金"), ("SLV", "白銀"), ("CPER", "銅"), ("TLT", "20年美債"),
                      ("^TNX", "10年期美債殖利率"), ("UUP", "美元指數"), ("JPY=X", "美元兌日圓"),
                      ("^VIX", "恐慌指數"), ("HYG", "高收益債")])
RATIOS = [("XLY", "XLP", "XLY ÷ XLP  非必需／必需消費", "往上＝偏好風險"),
          ("IWM", "SPY", "IWM ÷ SPY  小型股／大盤", "往上＝漲勢擴散"),
          ("CPER", "GLD", "CPER ÷ GLD  銅金比", "往上＝景氣樂觀"),
          ("HYG", "IEF", "HYG ÷ IEF  高收益債／公債", "往上＝信用市場放心")]

ALL = sorted({t for t, *_ in G1[1] + G2[1] + G3[1]} | {x for a, b, *_ in RATIOS for x in (a, b)})
DISPLAY = {"BRK-B": "BRK.B"}


def safe(t):
    return t.replace("^", "IDX_").replace("=", "_")


# ---------------------------------------------------------------- data
def _clean(df):
    if df is None or len(df) == 0:
        return None
    df = df.rename(columns=str.title)
    if "Close" not in df:
        return None
    df = df[[c for c in ["Open", "High", "Low", "Close", "Volume"] if c in df]].copy()
    df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
    df = df[~df.index.duplicated(keep="last")].dropna(subset=["Close"]).sort_index()
    return df if len(df) >= 30 else None


def download(tickers):
    import yfinance as yf
    out, todo = {}, list(tickers)
    for attempt in range(3):
        if not todo:
            break
        try:
            raw = yf.download(todo, period="2y", interval="1d", group_by="ticker",
                              auto_adjust=False, progress=False, threads=True)
        except Exception as e:  # noqa: BLE001
            print(f"download attempt {attempt + 1} failed: {e}")
            raw = None
        for t in list(todo):
            sub = None
            if raw is not None and len(raw):
                if isinstance(raw.columns, pd.MultiIndex):
                    if t in raw.columns.get_level_values(0):
                        sub = raw[t]
                else:
                    sub = raw
            sub = _clean(sub)
            if sub is not None:
                out[t] = sub
                todo.remove(t)
        if todo:
            print(f"missing after attempt {attempt + 1}: {todo}")
            time.sleep(15 * (attempt + 1))
    return out


def load_data(offline):
    os.makedirs(CACHE, exist_ok=True)
    fresh = {} if offline else download(ALL)
    data, stale = {}, set()
    for t in ALL:
        path = os.path.join(CACHE, safe(t) + ".csv")
        if t in fresh:
            data[t] = fresh[t]
            fresh[t].to_csv(path)
        elif os.path.exists(path):
            df = _clean(pd.read_csv(path, index_col=0, parse_dates=True))
            if df is not None:
                data[t] = df
                if not offline:
                    stale.add(t)
    return data, stale


# ---------------------------------------------------------------- drawing
def style_ax(ax, edge=None):
    ax.set_facecolor(PANEL)
    ax.grid(color=GRID, lw=0.6, ls=":")
    ax.tick_params(colors=FG, labelsize=11)
    for s in ax.spines.values():
        s.set_color(edge or "#3a3a3a")
        s.set_linewidth(2.2 if edge else 0.8)
    ax.yaxis.tick_right()


def no_data(ax, title, color=FG):
    ax.text(0.5, 0.5, "無資料", ha="center", va="center", fontsize=26, color="#888",
            transform=ax.transAxes)
    ax.set_xticks([]); ax.set_yticks([])
    ax.set_title(title, loc="left", fontsize=17, color=color, fontweight="bold", pad=8)


def set_dates(ax, idx, n=5):
    pos = np.linspace(0, len(idx) - 1, n).round().astype(int)
    ax.set_xticks(pos)
    ax.set_xticklabels([idx[i].strftime("%m/%d") for i in pos])
    ax.set_xlim(-1, len(idx))


def fmt(v):
    return f"{v:,.2f}" if abs(v) < 1000 else f"{v:,.1f}"


def candle_cell(ax, df, ticker, name, stale=False, tag=None):
    edge = CAT_COLOR.get(tag) if tag else None
    style_ax(ax, edge)
    label = f"{DISPLAY.get(ticker, ticker)} {name}"
    if df is None:
        no_data(ax, label)
        return
    smas = {n: df.Close.rolling(n).mean() for n, *_ in SMA_STYLE}
    d = df.iloc[-SHOW:]
    x = np.arange(len(d))
    o, h, l, c = (d[k].values if k in d else d.Close.values for k in ("Open", "High", "Low", "Close"))
    ohlc_ok = all(k in d for k in ("Open", "High", "Low")) and not np.isnan(np.r_[o, h, l]).any() \
        and np.mean(h - l > 0) > 0.5
    if ohlc_ok:
        col = np.where(c >= o, UP, DOWN)
        ax.vlines(x, l, h, colors=col, lw=0.9)
        body = np.maximum(np.abs(c - o), (h.max() - l.min()) * 0.002)
        ax.bar(x, body, bottom=np.minimum(o, c), color=col, width=0.65, edgecolor=col, lw=0)
    else:
        ax.plot(x, c, color="#4fc3f7", lw=1.8)
    for n, color, w in SMA_STYLE:
        s = smas[n].iloc[-SHOW:].values
        if not np.isnan(s).all():
            ax.plot(x, s, color=color, lw=w)
    set_dates(ax, d.index)
    last, prev = df.Close.iloc[-1], df.Close.iloc[-2]
    pct = (last / prev - 1) * 100
    s200 = smas[200].iloc[-1]
    pos = "" if np.isnan(s200) else ("  站上200日線" if last >= s200 else "  跌破200日線")
    head = f"{label}  {fmt(last)}  {pct:+.2f}%"
    ax.set_title(head, loc="left", fontsize=17, fontweight="bold", pad=8,
                 color=UP if pct >= 0 else DOWN)
    note = pos.strip() + ("（舊資料）" if stale else "")
    if note:    # inside the panel, so it never collides with a long title
        ax.text(0.012, 0.035, note, transform=ax.transAxes, ha="left", va="bottom", fontsize=13,
                color="#ff9de2" if "站上" in pos else "#9fd3ff", zorder=5,
                bbox=dict(boxstyle="round,pad=0.25", facecolor=PANEL, edgecolor="none", alpha=0.85))
    if tag:
        ax.text(0.012, 0.965, tag, transform=ax.transAxes, ha="left", va="top", fontsize=13,
                color="white", fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.25", facecolor=edge, edgecolor="none"))


def ratio_cell(ax, a, b, title, note, data):
    style_ax(ax)
    if a not in data or b not in data:
        no_data(ax, title)
        return
    r = (data[a].Close / data[b].Close).dropna()
    if len(r) < 30:
        no_data(ax, title)
        return
    s200 = r.rolling(200).mean()
    d, s = r.iloc[-RATIO_SHOW:], s200.iloc[-RATIO_SHOW:]
    x = np.arange(len(d))
    ax.plot(x, d.values, color="#4fc3f7", lw=2.0)
    if not s.isna().all():
        ax.plot(x, s.values, color="#ff3df5", lw=2.2)
    set_dates(ax, d.index)
    chg = (d.iloc[-1] / d.iloc[-22] - 1) * 100 if len(d) > 22 else float("nan")
    ax.set_title(f"{title}", loc="left", fontsize=17, fontweight="bold", color=FG, pad=8)
    side = "" if np.isnan(s.iloc[-1]) else ("站上200日線" if d.iloc[-1] >= s.iloc[-1] else "跌破200日線")
    ax.text(1.0, 1.02, f"{side}  近1月 {chg:+.1f}%", transform=ax.transAxes,
            ha="right", va="bottom", fontsize=12, color="#ff9de2" if side.startswith("站上") else "#9fd3ff")
    ax.text(0.012, 0.965, note, transform=ax.transAxes, ha="left", va="top", fontsize=12,
            color="white", bbox=dict(boxstyle="round,pad=0.25", facecolor="#333", edgecolor="none"))


def figure(n, ncols, title, data_date, cell_h=4.0, width=13.0):
    # all images are landscape (about 16:9): more columns, fewer rows
    nrows = math.ceil(n / ncols)
    H = cell_h * nrows + 2.0
    fig = plt.figure(figsize=(width, H), facecolor=BG)
    gs = fig.add_gridspec(nrows, ncols, left=0.4 / width, right=1 - 0.9 / width, top=1 - 1.9 / H,
                          bottom=0.45 / H, hspace=0.42, wspace=0.16)
    fig.text(0.4 / width, 1 - 0.45 / H, title, fontsize=28, fontweight="bold", color="white", va="center")
    fig.text(1 - 0.4 / width, 1 - 0.45 / H, f"資料日期 {data_date}", fontsize=17, color="#bbb",
             va="center", ha="right")
    fig.text(0.4 / width, 1 - 1.0 / H, "紅漲綠跌 ‧ 黃線 SMA20 ‧ 棕線 SMA55 ‧ 紫線 SMA200",
             fontsize=13, color="#999", va="center")
    axes = [fig.add_subplot(gs[i // ncols, i % ncols]) for i in range(nrows * ncols)]
    for ax in axes[n:]:
        ax.set_visible(False)
    return fig, axes[:n]


def save(fig, stem):
    png = os.path.join(CHARTS, stem + ".png")
    fig.savefig(png, dpi=110, facecolor=BG)
    plt.close(fig)
    im = Image.open(png).convert("RGB")
    os.remove(png)
    im.save(os.path.join(CHARTS, stem + ".jpg"), quality=86, optimize=True)
    pv = im.copy()
    pv.thumbnail((1024, 1024))
    pv.save(os.path.join(CHARTS, stem + "_preview.jpg"), quality=80, optimize=True)
    return stem


# ---------------------------------------------------------------- main
def main():
    offline = os.environ.get("OFFLINE") == "1"
    force = os.environ.get("FORCE") == "1"
    data, stale = load_data(offline)
    print(f"loaded {len(data)}/{len(ALL)} tickers; stale={sorted(stale)}; "
          f"missing={sorted(set(ALL) - set(data))}")

    spy = data.get("SPY")
    if spy is None or "SPY" in stale:
        sys.exit("SPY data unavailable – aborting without changing the payload")
    last_bar = spy.index[-1].date()
    today_et = dt.datetime.now(ZoneInfo("America/New_York")).date()
    if not force and last_bar != today_et:
        print(f"No US session today (last bar {last_bar}, today ET {today_et}) – nothing to do")
        return
    stamp = dt.datetime.now(ZoneInfo("Asia/Taipei")).strftime("%Y-%m-%d")
    data_date = last_bar.strftime("%Y/%m/%d")
    os.makedirs(CHARTS, exist_ok=True)

    stems = []
    fig, axes = figure(len(G1[1]), 4, G1[0], data_date, cell_h=5.3, width=22.0)
    for ax, (t, nm) in zip(axes, G1[1]):
        candle_cell(ax, data.get(t), t, nm, t in stale)
    stems.append(save(fig, f"{stamp}_1_global"))

    fig, axes = figure(len(G2[1]), 5, G2[0], data_date, cell_h=4.5, width=27.0)
    x0 = 0.4
    for k, col in CAT_COLOR.items():
        fig.text(x0, 1 - 1.0 / fig.get_figheight(), f"■ {k}", color=col, fontsize=14,
                 fontweight="bold", va="center")
        x0 += 0.045
    for ax, (t, nm, cat) in zip(axes, G2[1]):
        candle_cell(ax, data.get(t), t, nm, t in stale, tag=cat)
    stems.append(save(fig, f"{stamp}_2_sectors"))

    fig, axes = figure(len(G3[1]), 5, G3[0], data_date, cell_h=6.2, width=27.0)
    for ax, (t, nm) in zip(axes, G3[1]):
        candle_cell(ax, data.get(t), t, nm, t in stale)
    stems.append(save(fig, f"{stamp}_3_hedges"))

    fig, axes = figure(len(RATIOS), 2, "關鍵比值（約一年）", data_date, cell_h=4.6, width=20.0)
    fig.texts[2].set_text("藍線＝比值 ‧ 紫線＝200日均線")
    for ax, (a, b, title, note) in zip(axes, RATIOS):
        ratio_cell(ax, a, b, title, note, data)
    stems.append(save(fig, f"{stamp}_4_ratios"))

    msgs = [{"type": "image", "originalContentUrl": RAW + s + ".jpg",
             "previewImageUrl": RAW + s + "_preview.jpg"} for s in stems]
    with open(os.path.join(ROOT, "line_body.json"), "w") as f:
        json.dump({"messages": msgs}, f, indent=1)
    with open(os.path.join(ROOT, "latest.json"), "w") as f:
        json.dump({"date": stamp, "data_date": str(last_bar),
                   "images": [RAW + s + ".jpg" for s in stems],
                   "stale": sorted(stale), "missing": sorted(set(ALL) - set(data))}, f, indent=1)

    cutoff = (dt.date.fromisoformat(stamp) - dt.timedelta(days=KEEP_DAYS)).isoformat()
    for p in glob.glob(os.path.join(CHARTS, "*.jpg")):
        name = os.path.basename(p)
        if name[:10] < cutoff or not name[:4].isdigit():
            os.remove(p)
    for s in stems:
        print(s, os.path.getsize(os.path.join(CHARTS, s + ".jpg")) // 1024, "KB")


if __name__ == "__main__":
    main()
