"""'Why did it move?' timeline: each notable trading day with the most likely reason.

Reasons are attributed from data we can verify, in this order of evidence:
  1. the company's own earnings report (reaction day = report day if before the open, next session if after the close)
  2. analyst rating / price-target changes published since the previous close
  3. scheduled macro events (Fed decision, CPI, jobs report)
  4. the whole market or the stock's sector moving the same way on the same day
  5. headlines published since the previous close (Yahoo only keeps the last few days)
An optional AI pass (see ai.py) adds a web-sourced one-line explanation for the biggest moves.
"""
from __future__ import annotations

from datetime import time as dtime

import numpy as np
import pandas as pd

from . import calendar_data as cal
from .config import BIG_MOVE_MIN_PCT, BIG_MOVE_SIGMA, TIMELINE_DAYS

NY = "America/New_York"


def _ny(ts) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    return t.tz_localize("UTC").tz_convert(NY) if t.tzinfo is None else t.tz_convert(NY)


def reaction_day(report_ts, sessions: pd.DatetimeIndex) -> pd.Timestamp | None:
    """First session whose price reflects an earnings report released at `report_ts`."""
    t = _ny(report_ts)
    day = pd.Timestamp(t.date())
    after_close = t.time() >= dtime(12, 0)  # Yahoo stamps after-close reports 16:00 and pre-open ones ~06:00-09:30
    later = sessions[sessions > day] if after_close else sessions[sessions >= day]
    return later[0] if len(later) else None


def earnings_reactions(ed: pd.DataFrame | None, c: pd.Series) -> list[dict]:
    """Every reported quarter with estimate, actual, surprise and how the stock reacted."""
    if ed is None or ed.empty:
        return []
    rep = ed[ed["Reported EPS"].notna()].copy().sort_index()
    sessions = c.index
    r = c.pct_change()
    out = []
    for ts, row in rep.iterrows():
        d = reaction_day(ts, sessions)
        item = {"date": _ny(ts).strftime("%Y-%m-%d"), "when": "after close" if _ny(ts).time() >= dtime(12, 0) else "before open",
                "est": _f(row.get("EPS Estimate")), "act": _f(row.get("Reported EPS")), "sur": _f(row.get("Surprise(%)")),
                "react": None, "react5": None, "rday": None}
        if d is not None and d in r.index:
            i = sessions.get_loc(d)
            item["rday"] = d.strftime("%Y-%m-%d")
            item["react"] = _f(r.iloc[i])
            if i + 4 < len(c):
                item["react5"] = _f(c.iloc[i + 4] / c.iloc[i - 1] - 1)
        if item["est"] is not None and item["act"] is not None:
            item["beat"] = item["act"] >= item["est"]
        out.append(item)
    return out


def _f(x) -> float | None:
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if not np.isfinite(x) else round(x, 4)


def _money(x: float) -> str:
    return f"${x:,.0f}" if abs(x) >= 100 else f"${x:,.2f}"


def _analyst_text(rows: pd.DataFrame) -> tuple[str, list[dict]]:
    items = []
    for ts, a in rows.iterrows():
        firm = str(a.get("Firm", "")).strip()
        act = str(a.get("Action", "")).lower()
        to_g, from_g = str(a.get("ToGrade", "") or ""), str(a.get("FromGrade", "") or "")
        cur, pri = _f(a.get("currentPriceTarget")), _f(a.get("priorPriceTarget"))
        if act == "up":
            txt = f"{firm} upgraded to {to_g}" + (f" (from {from_g})" if from_g else "")
        elif act == "down":
            txt = f"{firm} downgraded to {to_g}" + (f" (from {from_g})" if from_g else "")
        elif act == "init":
            txt = f"{firm} started coverage at {to_g}"
        else:
            txt = f"{firm} {'raised' if (cur and pri and cur > pri) else 'cut' if (cur and pri and cur < pri) else 'kept'} target"
        if cur:
            txt += f", target {_money(cur)}" + (f" (was {_money(pri)})" if pri and pri != cur else "")
        items.append({"firm": firm, "action": act, "to": to_g, "from": from_g, "pt": cur, "prior": pri, "text": txt,
                      "date": _ny(ts).strftime("%Y-%m-%d")})
    if not items:
        return "", []
    ups = sum(1 for i in items if i["action"] == "up")
    downs = sum(1 for i in items if i["action"] == "down")
    cuts = [i for i in items if i["pt"] and i["prior"] and i["pt"] < i["prior"]]
    raises = [i for i in items if i["pt"] and i["prior"] and i["pt"] > i["prior"]]
    if len(items) == 1:
        return items[0]["text"], items
    parts = []
    if ups:
        parts.append(f"{ups} upgrade{'s' * (ups > 1)}")
    if downs:
        parts.append(f"{downs} downgrade{'s' * (downs > 1)}")
    if cuts:
        avg = np.mean([i["pt"] / i["prior"] - 1 for i in cuts])
        parts.append(f"{len(cuts)} target cut{'s' * (len(cuts) > 1)} (avg {avg:+.0%})")
    if raises:
        avg = np.mean([i["pt"] / i["prior"] - 1 for i in raises])
        parts.append(f"{len(raises)} target raise{'s' * (len(raises) > 1)} (avg {avg:+.0%})")
    return "Analysts: " + ", ".join(parts) if parts else items[0]["text"], items


def build(c: pd.Series, v: pd.Series, spy: pd.Series | None, sec: pd.Series | None, sec_name: str,
          earnings: list[dict], ud: pd.DataFrame | None, news: list[dict], macro_moves: dict | None = None) -> list[dict]:
    c = c.dropna()
    if len(c) < 30:
        return []
    r = c.pct_change()
    sd = r.rolling(60, min_periods=20).std().shift(1)
    vr = v.reindex(c.index) / v.reindex(c.index).rolling(50, min_periods=10).mean().shift(1)
    spy_r = spy.reindex(c.index).pct_change() if spy is not None else pd.Series(np.nan, index=c.index)
    sec_r = sec.reindex(c.index).pct_change() if sec is not None else pd.Series(np.nan, index=c.index)
    sessions = c.index
    start = sessions[-1] - pd.Timedelta(days=TIMELINE_DAYS)

    by_rday = {e["rday"]: e for e in earnings if e.get("rday")}
    fomc, cpi, jobs = set(cal.FOMC), set(cal.CPI), set(cal.JOBS)

    uds = pd.DataFrame()
    if ud is not None and not ud.empty:
        uds = ud.copy()
        idx = pd.to_datetime(uds.index)
        uds.index = idx.tz_localize("UTC").tz_convert(NY) if idx.tz is None else idx.tz_convert(NY)
        uds = uds.sort_index()

    news_t = []
    for n in news or []:
        try:
            news_t.append((_ny(pd.Timestamp(n["time"], unit="s")), n))
        except Exception:
            pass

    out = []
    for i in range(1, len(sessions)):
        d = sessions[i]
        if d < start:
            continue
        ret = r.iloc[i]
        if not np.isfinite(ret):
            continue
        ds = d.strftime("%Y-%m-%d")
        thr = max(BIG_MOVE_MIN_PCT, BIG_MOVE_SIGMA * (sd.iloc[i] if np.isfinite(sd.iloc[i]) else 0.02))
        is_earn = ds in by_rday
        big = abs(ret) >= thr or is_earn or (np.isfinite(vr.iloc[i]) and vr.iloc[i] >= 2.5 and abs(ret) >= 0.015)
        recent = i >= len(sessions) - 15
        if not (big or recent):
            continue

        # Window of "news since the previous close" -> this close, in New York time.
        prev_close = pd.Timestamp(sessions[i - 1].date()).tz_localize(NY) + pd.Timedelta(hours=16)
        this_close = pd.Timestamp(d.date()).tz_localize(NY) + pd.Timedelta(hours=16)

        tags, reasons = [], []
        if is_earn:
            e = by_rday[ds]
            tags.append("earnings")
            if e.get("act") is not None and e.get("est") is not None:
                verdict = "beat" if e["act"] >= e["est"] else "missed"
                sur = f" ({e['sur']:+.1f}%)" if e.get("sur") is not None else ""
                reasons.append(f"Earnings: EPS ${e['act']:.2f} {verdict} the ${e['est']:.2f} estimate{sur}")
            else:
                reasons.append("Reacted to its quarterly earnings report")
        analysts = []
        if len(uds):
            w = uds[(uds.index > prev_close) & (uds.index <= this_close)]
            if len(w):
                txt, analysts = _analyst_text(w)
                if txt:
                    tags.append("analyst")
                    reasons.append(txt)
        if ds in fomc:
            tags.append("macro")
            reasons.append("Fed rate-decision day")
        if ds in cpi:
            tags.append("macro")
            reasons.append("CPI inflation report day")
        if ds in jobs:
            tags.append("macro")
            reasons.append("Jobs report day")
        sp, se = spy_r.iloc[i], sec_r.iloc[i]
        same = lambda x, lim: np.isfinite(x) and abs(x) >= lim and np.sign(x) == np.sign(ret)
        market_ok = same(sp, 0.012) and abs(ret) <= abs(sp) * 2.5
        sector_ok = bool(sec_name) and same(se, 0.015) and abs(ret) <= abs(se) * 2.0
        market_driven = market_ok
        if market_ok:
            tags.append("market")
            reasons.append(f"Broad market {'rally' if sp > 0 else 'sell-off'} (S&P 500 {sp:+.1%})")
        if sector_ok:
            tags.append("sector")
            reasons.append(f"{sec_name} {'rose' if se > 0 else 'fell'} together ({se:+.1%})")
        moved_with = (same(sp, 0.012) or same(se, 0.015)) and not (market_ok or sector_ok)
        if moved_with and not is_earn and abs(ret) >= 0.02:
            ctx = f"S&P 500 {sp:+.1%}" + (f", {sec_name} {se:+.1%}" if np.isfinite(se) and sec_name else "")
            reasons.append(f"Mostly company-specific: moved far more than the market ({ctx})")
        heads = [n for t, n in news_t if prev_close < t <= this_close][:4]
        if heads:
            tags.append("news")
        if not reasons:
            if np.isfinite(sp) and abs(ret) >= 2.5 * abs(sp) and abs(ret) >= 0.015:
                reasons.append(f"Company-specific move, market was {sp:+.1%}" + (" - see headlines" if heads else ""))
            elif np.isfinite(sp):
                reasons.append(f"No single catalyst found (S&P 500 {sp:+.1%})")
        out.append({
            "d": ds, "pct": _f(ret), "close": _f(c.iloc[i]), "vr": _f(vr.iloc[i]), "spy": _f(sp), "sec": _f(se),
            "big": bool(big), "tags": sorted(set(tags), key=tags.index), "reason": "; ".join(reasons),
            "market_driven": market_driven, "analysts": analysts[:5],
            "headlines": [{"title": n["title"], "pub": n.get("publisher"), "link": n.get("link")} for n in heads],
        })
    return out


def event_day_stats(c: pd.Series) -> dict:
    """Average absolute move of this stock on past Fed / CPI / jobs days vs a normal day."""
    r = c.pct_change().dropna().abs()
    if len(r) < 100:
        return {}
    idx = {d.strftime("%Y-%m-%d"): v for d, v in r.items()}
    out = {"normal": round(float(r.tail(250).median()), 4), "normal_mean": round(float(r.tail(250).mean()), 4)}
    for kind in ("fomc", "cpi", "jobs"):
        vals = [idx[d] for d in cal.past_dates(kind) if d in idx]
        if len(vals) >= 4:
            out[kind] = {"avg": round(float(np.mean(vals)), 4), "max": round(float(np.max(vals)), 4), "n": len(vals)}
    return out
