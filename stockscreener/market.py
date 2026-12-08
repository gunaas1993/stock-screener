"""Market-wide context shared by every stock page: macro dashboard, sector ETFs, the event calendar, peers."""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
import yfinance as yf

from . import calendar_data as cal
from .cache import cached
from .config import INDUSTRY_ETF, MACRO_TICKERS, MAG7, SECTOR_ETF

SECTOR_LABEL = {
    "XLK": "Tech sector (XLK)", "XLV": "Health care (XLV)", "XLF": "Financials (XLF)", "XLY": "Consumer discretionary (XLY)",
    "XLC": "Communication services (XLC)", "XLI": "Industrials (XLI)", "XLP": "Consumer staples (XLP)",
    "XLE": "Energy (XLE)", "XLU": "Utilities (XLU)", "XLRE": "Real estate (XLRE)", "XLB": "Materials (XLB)",
    "SMH": "Semiconductors (SMH)",
}

# Companies whose results reliably move another company (customers, suppliers, close rivals).
LINKED = {
    "NVDA": ["AVGO", "AMD", "MU", "MSFT", "META", "GOOGL", "AMZN", "ORCL"],
    "AMD": ["NVDA", "AVGO", "MU", "INTC"], "AVGO": ["NVDA", "AMD", "MRVL"], "MU": ["NVDA", "WDC", "STX"],
    "AAPL": ["QCOM", "AVGO", "SWKS"], "TSLA": ["GM", "F"], "ORCL": ["MSFT", "AMZN", "NVDA"],
}


def _r(s: pd.Series, n: int) -> float | None:
    s = s.dropna()
    if len(s) <= n:
        return None
    v = s.iloc[-1] / s.iloc[-1 - n] - 1
    return None if not np.isfinite(v) else round(float(v), 4)


def _download(refresh: bool) -> pd.DataFrame:
    syms = sorted(set(MACRO_TICKERS) | set(SECTOR_ETF.values()) | set(INDUSTRY_ETF.values()) | {"SPY", "QQQ"})

    def go():
        raw = yf.download(syms, period="2y", auto_adjust=True, progress=False, threads=True)
        return raw["Close"]
    return cached("market_closes", 1, go, refresh)


def macro_dashboard(closes: pd.DataFrame) -> dict:
    tiles = []
    for sym, label in MACRO_TICKERS.items():
        if sym not in closes:
            continue
        s = closes[sym].dropna()
        if s.empty:
            continue
        is_rate = sym in ("^TNX", "^FVX", "^IRX")
        last = float(s.iloc[-1])
        tile = {"sym": sym, "label": label, "last": round(last, 3 if is_rate else 2), "rate": is_rate,
                "d1": _r(s, 1), "d5": _r(s, 5), "m1": _r(s, 21), "ytd": None,
                "spark": [round(float(x), 3) for x in s.tail(66).to_numpy()]}
        if is_rate and len(s) > 21:  # yields: show changes in percentage points, which is how they're quoted
            tile["d1"] = round(float(s.iloc[-1] - s.iloc[-2]), 3)
            tile["d5"] = round(float(s.iloc[-1] - s.iloc[-6]), 3)
            tile["m1"] = round(float(s.iloc[-1] - s.iloc[-22]), 3)
        tiles.append(tile)
    get = {t["sym"]: t for t in tiles}
    notes = []
    vix = get.get("^VIX")
    if vix:
        v = vix["last"]
        mood = "calm" if v < 15 else "normal" if v < 20 else "nervous" if v < 28 else "fearful"
        notes.append({"lvl": "good" if v < 20 else "warn" if v < 28 else "bad",
                      "text": f"VIX {v:.1f}: the market is {mood}. Above 20 means bigger daily swings than usual, so limit orders fill more often."})
    tnx = get.get("^TNX")
    if tnx and tnx.get("m1") is not None:
        ch = tnx["m1"]
        notes.append({"lvl": "warn" if ch > 0.15 else "good" if ch < -0.15 else "info",
                      "text": f"10-year Treasury yield {tnx['last']:.2f}% ({ch:+.2f} pts in a month). "
                              + ("Rising yields pressure high-P/E growth stocks." if ch > 0.15 else
                                 "Falling yields support growth-stock valuations." if ch < -0.15 else "Little changed, so a neutral backdrop.")})
    spx = get.get("^GSPC")
    if spx and "^GSPC" in closes:
        s = closes["^GSPC"].dropna()
        ma200 = float(s.tail(200).mean())
        above = spx["last"] > ma200
        notes.append({"lvl": "good" if above else "bad",
                      "text": f"S&P 500 is {'above' if above else 'below'} its 200-day average ({spx['last'] / ma200 - 1:+.1%}): "
                              + ("the market's long-term trend is up." if above else "the market is in a correction, so be patient with entries.")})
    dxy = get.get("DX-Y.NYB")
    if dxy and dxy.get("m1") is not None and abs(dxy["m1"]) >= 0.02:
        notes.append({"lvl": "info", "text": f"US dollar {dxy['m1']:+.1%} in a month. A strong dollar trims overseas profits for US multinationals."})
    return {"tiles": tiles, "notes": notes}


def peers_map(df: pd.DataFrame, tickers: list[str], info: dict) -> dict:
    """Upcoming earnings of each stock's industry peers and linked companies (next 45 days)."""
    today = date.today()
    end = today + timedelta(days=45)

    def next_earn(t):
        i = info.get(t) or {}
        ts = i.get("earningsTimestampStart") or i.get("earningsTimestamp")
        if not ts:
            return None
        d = pd.Timestamp(ts, unit="s", tz="UTC").tz_convert("America/New_York").date()
        return d if today <= d <= end else None

    names = dict(zip(df["ticker"], df["name"]))
    mcap = dict(zip(df["ticker"], pd.to_numeric(df["mcap"], errors="coerce").fillna(0)))
    by_ind = df.groupby("industry")["ticker"].apply(list).to_dict()
    ind_of = dict(zip(df["ticker"], df["industry"]))
    out = {}
    for t in tickers:
        cands: dict[str, str] = {}
        for p in LINKED.get(t, []):
            cands[p] = "Customer, supplier or close rival: its results often move this stock."
        ind = ind_of.get(t)
        for p in sorted(by_ind.get(ind, []), key=lambda x: -mcap.get(x, 0))[:5]:
            cands.setdefault(p, f"Same industry ({ind}).")
        if t in MAG7:
            for p in MAG7:
                cands.setdefault(p, "Fellow Magnificent 7 stock: AI spending and guidance move the group.")
        rows = []
        for p, why in cands.items():
            if p == t:
                continue
            d = next_earn(p)
            if d:
                rows.append({"t": p, "name": names.get(p, p), "date": d.isoformat(), "why": why})
        out[t] = sorted(rows, key=lambda r: r["date"])[:6]
    return out


def build(df: pd.DataFrame, tickers: list[str], ctx: dict, refresh: bool) -> dict:
    closes = _download(refresh)
    spy = ctx["ohlcv"]["Close"]["SPY"] if "SPY" in ctx["ohlcv"]["Close"] else closes.get("SPY")
    sector_of = {}
    for _, r in df[df["ticker"].isin(tickers)].iterrows():
        sector_of[r["ticker"]] = INDUSTRY_ETF.get(r.get("industry")) or SECTOR_ETF.get(r.get("sector"))
    series = {c: closes[c].dropna() for c in closes.columns}
    series["SPY"] = spy.dropna() if spy is not None else series.get("SPY")
    today = date.today()
    return {
        "closes": series, "sector_of": sector_of, "sector_label": SECTOR_LABEL,
        "macro": macro_dashboard(closes),
        "macro_events": cal.macro_events(today, today + timedelta(days=45)),
        "peers": peers_map(df, tickers, ctx["info"]),
    }
