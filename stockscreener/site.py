"""Writes the static site: index.html (screener + home, data inline), app.js/app.css, one data file per stock.

Stock files are `data/stocks/<T>.js` scripts (`window.STOCKS["T"] = {...}`) rather than JSON so the site also
works when opened straight from disk (file://), where browsers block fetch() but still run <script> tags.
"""
from __future__ import annotations

import json
import shutil
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .calendar_data import trading_days_between
from .config import MAG7, OUTPUT_DIR, TOP_N, WATCHLIST, WEIGHTS
from .report import COLS, _records

WEB = Path(__file__).resolve().parent.parent / "web"
SITE = OUTPUT_DIR / "site"


def _clean(o):
    """Make any nested structure strict-JSON safe (no NaN/inf, no numpy/pandas scalars)."""
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, (pd.Timestamp, datetime, date)):
        return None if pd.isna(o) else o.strftime("%Y-%m-%d")
    if o is pd.NaT:
        return None
    return o


def _dump(o) -> str:
    # "</" must not appear raw inside an inline <script>; JSON allows "<\/".
    return json.dumps(_clean(o), allow_nan=False, separators=(", ", ": ")).replace("</", "<\\/")


def _plan_fields(df: pd.DataFrame, docs: dict) -> pd.DataFrame:
    df = df.copy()
    for c in ("plan_v", "plan_h", "plan_lp", "plan_lpd", "plan_f10", "chg", "r5"):
        df[c] = None
    for t, d in docs.items():
        i = df.index[df["ticker"] == t]
        if not len(i):
            continue
        p = d.get("plan") or {}
        lim = next((o for o in p.get("orders") or [] if o.get("type") == "limit"), None)
        lv = d.get("levels") or {}
        df.loc[i, "plan_v"] = p.get("verdict")
        df.loc[i, "plan_h"] = p.get("headline")
        if lim:
            df.loc[i, "plan_lp"] = lim["price"]
            df.loc[i, "plan_lpd"] = lim.get("dist")
            df.loc[i, "plan_f10"] = lim.get("fill10")
        df.loc[i, "chg"] = (d.get("quote") or {}).get("chg_pct")
        df.loc[i, "r5"] = (lv.get("ret") or {}).get("5d")
        if d.get("next_earnings"):
            df.loc[i, "next_earnings"] = pd.Timestamp(d["next_earnings"]["date"])
    return df


EXTRA = ["plan_v", "plan_h", "plan_lp", "plan_lpd", "plan_f10", "chg", "r5"]


def _rows(df: pd.DataFrame) -> list[dict]:
    recs = _records(df)
    extra = df[EXTRA].to_dict("records")
    for r, e in zip(recs, extra):
        r.update({k: _clean(v) for k, v in e.items()})
    return recs


def _home_events(market: dict, docs: dict) -> list[dict]:
    """Next two weeks: macro events + earnings of covered stocks (biggest companies first on the same day)."""
    end = (date.today() + timedelta(days=14)).isoformat()
    ev = [dict(e) for e in market.get("macro_events", []) if e["date"] <= end]
    for e in ev:
        e["sessions"] = trading_days_between(date.today(), date.fromisoformat(e["date"]))
    earn = []
    for t, d in docs.items():
        ne = d.get("next_earnings")
        if ne and ne["date"] <= end and ne.get("days", 99) >= 0:
            earn.append({"date": ne["date"], "kind": "earnings", "impact": "high" if t in MAG7 else "medium", "t": t,
                         "title": f"{t} earnings" + (f" ({ne['when']})" if ne.get("when") else ""),
                         "detail": f"EPS est. ${ne['eps']:.2f}" if ne.get("eps") is not None else "",
                         "move": ne.get("implied_move") or ne.get("hist_move"),
                         "move_src": "options" if ne.get("implied_move") else "history",
                         "sessions": ne.get("sessions"), "mcap": (d.get("stats") or {}).get("mcap") or 0})
    earn = sorted(earn, key=lambda e: (e["date"], -e["mcap"]))
    out = sorted(ev + earn, key=lambda e: (e["date"], {"high": 0, "medium": 1, "low": 2}.get(e["impact"], 3)))
    return out[:24]


def write(df: pd.DataFrame, docs: dict, market: dict) -> Path:
    if SITE.exists():
        shutil.rmtree(SITE / "data", ignore_errors=True)
    (SITE / "data" / "stocks").mkdir(parents=True, exist_ok=True)
    df = _plan_fields(df, docs)

    mag = df[df["ticker"].isin(MAG7)].sort_values("buy_score", ascending=False).copy()
    top = df[df["in_top"]].sort_values("buy_score", ascending=False).copy()
    watch = df[df.get("in_watch", False) & ~df["ticker"].isin(top["ticker"])].sort_values("buy_score", ascending=False).copy() \
        if "in_watch" in df else df.iloc[0:0]
    for part in (mag, top, watch):
        part["list_rank"] = range(1, len(part) + 1)

    s2 = df[df["stage2"] == True] if "stage2" in df else df.iloc[0:0]  # noqa: E712
    health = {
        "stage2": int(len(s2)),
        "zacks": int(s2["zacks"].notna().sum()) if "zacks" in s2 else 0,
        "finviz": int(s2["fv_target"].notna().sum()) if "fv_target" in s2 else 0,
        "yahoo_extras": int((s2["eps_rev"].notna() | s2["surprise_avg"].notna()).sum()) if "eps_rev" in s2 else 0,
        "quarterly": int(s2["qdata"].map(lambda x: isinstance(x, dict)).sum()) if "qdata" in s2 else 0,
        "pages": len(docs),
        "ai_moves": sum(1 for d in docs.values() for m in d.get("moves") or [] if m.get("ai")),
    }
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = {
        "generated": generated, "health": health, "top_n": TOP_N, "weights": WEIGHTS, "universe": int(len(df)),
        "mag7": _rows(mag), "top": _rows(top), "watch": _rows(watch),
        "macro": market.get("macro"), "events": _home_events(market, docs),
        "pages": {t: d.get("name") for t, d in sorted(docs.items())},
    }
    version = generated.replace(":", "").replace("-", "")
    html = (WEB / "index.html").read_text(encoding="utf-8").replace("__DATA__", _dump(payload)).replace("__VERSION__", version)
    (SITE / "index.html").write_text(html, encoding="utf-8")
    for name in ("app.js", "app.css"):
        shutil.copy(WEB / name, SITE / name)
    for t, d in docs.items():
        (SITE / "data" / "stocks" / f"{t}.js").write_text(
            f"window.STOCKS=window.STOCKS||{{}};window.STOCKS[{json.dumps(t)}] = {_dump(d)};\n", encoding="utf-8")
    (SITE / ".nojekyll").write_text("", encoding="utf-8")

    csv_cols = [c for c in COLS if c not in ("chk", "qdata")] + EXTRA
    pd.concat([mag.assign(section="MAG7"), watch.assign(section="WATCH"), top.assign(section="TOP")])[
        ["section"] + [c for c in csv_cols if c in df.columns or c == "list_rank"]].to_csv(SITE / "ranked.csv", index=False)
    shutil.copy(SITE / "ranked.csv", OUTPUT_DIR / "ranked.csv")
    return SITE / "index.html"
