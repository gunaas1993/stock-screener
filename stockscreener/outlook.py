"""Turns a stock's data into decisions: upcoming catalysts, red/green flags, an investor scorecard and a
trade plan ("buy now" vs "place a limit order at $X") that explains itself with last week's moves and the
events coming up. Rule-based and transparent on purpose: every number shown can be traced to the data.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np

from .calendar_data import trading_days_between

WEEKDAY = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _d(s: str) -> date:
    return date.fromisoformat(s)


def _when(s: str) -> str:
    d = _d(s)
    return f"{WEEKDAY[d.weekday()]} {d:%b} {d.day}"


def _pct(x: float | None, nd: int = 1, sign: bool = True) -> str:
    if x is None:
        return "n/a"
    return f"{x * 100:+.{nd}f}%" if sign else f"{x * 100:.{nd}f}%"


def _usd(x: float | None) -> str:
    return "n/a" if x is None else f"${x:,.2f}"


def _big(x: float | None) -> str:
    if x is None:
        return "n/a"
    a = abs(x)
    s = f"{a / 1e12:.2f}T" if a >= 1e12 else f"{a / 1e9:.1f}B" if a >= 1e9 else f"{a / 1e6:.0f}M"
    return ("-$" if x < 0 else "$") + s


# ------------------------------------------------------------------------------------------- catalysts
def catalysts(doc: dict, market: dict, horizon_days: int = 45) -> list[dict]:
    today = date.today()
    end = today + timedelta(days=horizon_days)
    t = doc["t"]
    es = doc.get("event_stats") or {}
    normal = es.get("normal_mean")
    out = []
    ne = doc.get("next_earnings")
    if ne and today <= _d(ne["date"]) <= end:
        move, src = (ne.get("implied_move"), "options") if ne.get("implied_move") else (ne.get("hist_move"), "history")
        parts = []
        if ne.get("eps") is not None:
            parts.append(f"EPS estimate ${ne['eps']:.2f}" + (f" (range ${ne['eps_lo']:.2f}-${ne['eps_hi']:.2f})" if ne.get("eps_lo") else ""))
        if ne.get("rev"):
            parts.append(f"revenue estimate {_big(ne['rev'])}" + (f" ({_pct(ne.get('rev_g'), 0)} YoY)" if ne.get("rev_g") is not None else ""))
        out.append({"date": ne["date"], "kind": "earnings", "impact": "high",
                    "title": f"{t} earnings" + (f" ({ne['when']})" if ne.get("when") else "") + (" - date not confirmed" if ne.get("estimated") else ""),
                    "detail": "; ".join(parts), "move": move, "move_src": src})
    ex = (doc.get("stats") or {}).get("ex_div")
    if ex and today <= _d(ex) <= end:
        dr = (doc.get("stats") or {}).get("div_rate")
        out.append({"date": ex, "kind": "dividend", "impact": "low", "title": "Ex-dividend date",
                    "detail": f"Buy before this date to receive the next dividend" + (f" (${dr / 4:.2f}/share est.)" if dr else "") +
                              ". The price typically drops by the dividend amount at the open.", "move": None})
    for ev in market.get("macro_events", []):
        if not (today <= _d(ev["date"]) <= end):
            continue
        e = dict(ev)
        st = es.get(ev["kind"])
        if st:
            e["move"], e["move_src"] = st["avg"], "history"
            e["stock_note"] = (f"{t} moved {_pct(st['avg'], 1, False)} on average on the last {st['n']} of these days"
                               + (f", vs {_pct(normal, 1, False)} on a normal day" if normal else ""))
        out.append(e)
    for p in market.get("peers", {}).get(t, []):
        if today <= _d(p["date"]) <= end:
            out.append({"date": p["date"], "kind": "peer", "impact": "medium", "title": f"{p['t']} earnings ({p['name']})",
                        "detail": p.get("why") or "Same industry: its results and guidance often move this stock too.",
                        "move": None})
    for e in out:
        e["sessions"] = trading_days_between(today, _d(e["date"]))
        e["when"] = _when(e["date"])
    rank = {"high": 0, "medium": 1, "low": 2}
    return sorted(out, key=lambda e: (e["date"], rank.get(e["impact"], 3)))


# ------------------------------------------------------------------------------------------- flags
def _streak(earn: list[dict], beat: bool) -> int:
    n = 0
    for e in reversed(earn):
        if e.get("beat") is None:
            break
        if e["beat"] == beat:
            n += 1
        else:
            break
    return n


def flags(doc: dict) -> list[dict]:
    out: list[dict] = []

    def add(lvl, area, text):
        out.append({"lvl": lvl, "area": area, "text": text})

    earn = [e for e in doc.get("earnings") or [] if e.get("beat") is not None]
    if earn:
        last = earn[-1]
        misses, beats = _streak(earn, False), _streak(earn, True)
        when = f"{_d(last['date']):%b} {_d(last['date']).day}"
        if misses >= 2:
            add("bad", "earnings", f"Missed EPS estimates in each of the last {misses} reports (latest {when}: "
                f"${last['act']:.2f} vs ${last['est']:.2f} expected, {last['sur']:+.1f}%).")
        elif misses == 1:
            add("bad", "earnings", f"Missed the EPS estimate in the latest report ({when}): ${last['act']:.2f} vs "
                f"${last['est']:.2f} expected ({last['sur']:+.1f}%)."
                + (f" Before that it beat {_streak(earn[:-1], True)} quarters in a row." if _streak(earn[:-1], True) >= 2 else ""))
        elif beats >= 4:
            add("good", "earnings", f"Beat EPS estimates {beats} quarters in a row (latest {when}: {last['sur']:+.1f}%).")
        elif beats >= 1:
            add("good", "earnings", f"Beat the EPS estimate in the latest report ({when}: {last['sur']:+.1f}%).")
        odd = [e for e in earn[-4:] if e.get("sur") is not None and abs(e["sur"]) >= 50]
        if odd:
            add("warn", "earnings", f"{len(odd)} of the last 4 EPS surprises were over 50% in size "
                f"({', '.join(f'{e['sur']:+.0f}%' for e in odd)}). Swings that big usually come from one-time items, such as "
                "gains on investments, so check operating income too.")
        if last.get("beat") and last.get("react") is not None and last["react"] <= -0.03:
            add("warn", "earnings", f"Beat estimates last time but the stock fell {_pct(last['react'])} on the report. "
                "Investors wanted more, often on guidance.")
    q = doc.get("quarters") or {}
    yoy = [x for x in (q.get("rev_yoy") or []) if x is not None]
    if yoy:
        g = yoy[-1]
        accel = f", up from {_pct(yoy[-2], 0)} the quarter before" if len(yoy) >= 2 and g > yoy[-2] + 0.02 else \
                f", slowing from {_pct(yoy[-2], 0)}" if len(yoy) >= 2 and g < yoy[-2] - 0.03 else ""
        if g >= 0.15:
            add("good", "growth", f"Revenue grew {_pct(g, 0)} year over year last quarter{accel}.")
        elif g < 0:
            add("bad", "growth", f"Revenue is shrinking: {_pct(g, 0)} year over year last quarter{accel}.")
        elif g < 0.05:
            add("warn", "growth", f"Revenue growth is slow at {_pct(g, 0)} year over year{accel}.")
    st = doc.get("stats") or {}
    fin = doc.get("sector") == "Financials"
    if not fin and st.get("fcf_ttm") is not None:
        rev = st.get("rev_ttm")
        m = st["fcf_ttm"] / rev if rev else None
        if st["fcf_ttm"] < 0:
            add("bad", "cash", f"Burning cash: free cash flow was {_big(st['fcf_ttm'])} over the last 12 months.")
        elif m is not None and m >= 0.15:
            add("good", "cash", f"Strong cash generation: {_big(st['fcf_ttm'])} free cash flow over 12 months ({_pct(m, 0, False)} of revenue).")
    om = [x for x in (q.get("om") or []) if x is not None]
    if len(om) >= 5:
        ch = om[-1] - om[-5]
        if ch >= 0.02:
            add("good", "margins", f"Operating margin expanded to {_pct(om[-1], 0, False)} from {_pct(om[-5], 0, False)} a year ago.")
        elif ch <= -0.03:
            add("warn", "margins", f"Operating margin fell to {_pct(om[-1], 0, False)} from {_pct(om[-5], 0, False)} a year ago.")
    if st.get("net_cash") is not None and st.get("mcap"):
        if st["net_cash"] > 0.03 * st["mcap"]:
            add("good", "balance", f"Net cash of {_big(st['net_cash'])} (cash minus debt).")
        elif st.get("de") and st["de"] > 200 and not fin:
            add("warn", "balance", f"Heavy debt: debt is {st['de'] / 100:.1f}x equity.")
    sc = doc.get("screener") or {}
    if sc.get("pe_vs_sector") is not None and st.get("fwd_pe"):
        v = sc["pe_vs_sector"]
        if v <= -0.15:
            add("good", "valuation", f"Cheaper than its sector: forward P/E {st['fwd_pe']:.1f}, {_pct(-v, 0, False)} below the sector median.")
        elif v >= 0.40:
            add("warn", "valuation", f"Expensive vs its sector: forward P/E {st['fwd_pe']:.1f}, {_pct(v, 0, False)} above the sector median.")
    an = doc.get("analysts") or {}
    if an.get("upside") is not None and an.get("n"):
        if an["upside"] >= 0.20:
            add("good", "analysts", f"{int(an['n'])} analysts' average target {_usd(an['mean'])} is {_pct(an['upside'], 0)} above the price.")
        elif an["upside"] <= 0:
            add("warn", "analysts", f"Trading above the analysts' average target of {_usd(an['mean'])}.")
    l30 = an.get("last30") or {}
    if l30.get("cut", 0) >= 3 and l30["cut"] > l30.get("raised", 0):
        add("warn", "analysts", f"{l30['cut']} analysts cut their price targets in the last 30 days ({l30.get('raised', 0)} raised).")
    elif l30.get("raised", 0) >= 3 and l30["raised"] > l30.get("cut", 0):
        add("good", "analysts", f"{l30['raised']} analysts raised their price targets in the last 30 days.")
    est = (doc.get("estimates") or {}).get("+1y") or {}
    if est.get("rev90") is not None:
        if est["rev90"] <= -0.05:
            add("bad", "estimates", f"Next year's EPS estimate was cut {_pct(-est['rev90'], 0, False)} in the last 90 days.")
        elif est["rev90"] >= 0.05:
            add("good", "estimates", f"Next year's EPS estimate was raised {_pct(est['rev90'], 0, False)} in the last 90 days.")
    lv = doc.get("levels") or {}
    vm = lv.get("vs_ma") or {}
    if vm.get("50") is not None and vm.get("200") is not None:
        if vm["50"] < 0 and vm["200"] < 0:
            add("warn", "trend", f"Downtrend: {_pct(vm['50'], 0)} vs the 50-day average and {_pct(vm['200'], 0)} vs the 200-day.")
        elif vm["50"] > 0 and vm["200"] > 0:
            add("good", "trend", "Uptrend: trading above both its 50-day and 200-day averages.")
    if lv.get("from_high") is not None and lv["from_high"] <= -0.30:
        add("warn", "trend", f"{_pct(-lv['from_high'], 0, False)} below its 52-week high.")
    r5 = (lv.get("ret") or {}).get("5d")
    if r5 is not None and r5 <= -0.08:
        add("warn", "trend", f"Down {_pct(-r5, 1, False)} in the last 5 sessions.")
    rsi = lv.get("rsi14")
    if rsi is not None and rsi <= 30:
        add("info", "trend", f"Oversold (RSI {rsi:.0f}). Bounces are common from here, but not guaranteed.")
    elif rsi is not None and rsi >= 70:
        add("warn", "trend", f"Overbought (RSI {rsi:.0f}). Pullbacks are common from here.")
    ne = doc.get("next_earnings")
    if ne and ne.get("days") is not None and 0 <= ne["days"] <= 14:
        mv = ne.get("implied_move") or ne.get("hist_move")
        add("warn", "event", f"Earnings in {ne['days']} days ({_when(ne['date'])})" + (f": expect a move of about +/-{_pct(mv, 1, False)}." if mv else "."))
    order = {"bad": 0, "warn": 1, "info": 2, "good": 3}
    areas = ["earnings", "growth", "cash", "margins", "estimates", "event", "trend", "analysts", "valuation", "balance"]
    return sorted(out, key=lambda x: (order[x["lvl"]], areas.index(x["area"]) if x["area"] in areas else 99))


# ------------------------------------------------------------------------------------------- scorecard
def scorecard(doc: dict) -> list[dict]:
    st, q, lv, an = doc.get("stats") or {}, doc.get("quarters") or {}, doc.get("levels") or {}, doc.get("analysts") or {}
    fin = doc.get("sector") == "Financials"
    rows = []

    def add(key, label, status, value, note):
        rows.append({"key": key, "label": label, "status": status, "value": value, "note": note})

    yoy = [x for x in (q.get("rev_yoy") or []) if x is not None]
    g = yoy[-1] if yoy else st.get("rev_g")
    add("growth", "Revenue growth", "na" if g is None else "good" if g >= 0.10 else "ok" if g >= 0.03 else "bad",
        _pct(g, 0), "Latest quarter vs the same quarter last year. 10%+ is strong.")
    earn = [e for e in doc.get("earnings") or [] if e.get("beat") is not None][-4:]
    nb = sum(1 for e in earn if e["beat"])
    last_beat = earn[-1]["beat"] if earn else None
    add("eps", "Beating EPS estimates", "na" if not earn else "good" if nb >= 3 and last_beat else "bad" if not last_beat else "ok",
        f"{nb}/{len(earn)}" if earn else "n/a", "Reports in the last year that beat the consensus EPS estimate. The latest one counts most.")
    om = st.get("om")
    add("profit", "Operating margin", "na" if om is None else "good" if om >= 0.20 else "ok" if om >= 0.08 else "bad",
        _pct(om, 0, False), "Operating profit per dollar of sales. 20%+ means pricing power.")
    if fin:
        add("fcf", "Free cash flow", "na", "n/a", "Not meaningful for banks and insurers.")
    else:
        fcf, rev = st.get("fcf_ttm"), st.get("rev_ttm")
        m = fcf / rev if fcf is not None and rev else None
        add("fcf", "Free cash flow", "na" if m is None else "good" if m >= 0.10 else "ok" if m > 0 else "bad",
            _big(fcf) if fcf is not None else "n/a", f"Last 12 months{f', {_pct(m, 0, False)} of revenue' if m is not None else ''}. "
            "The cash left after running and investing in the business.")
    nc, de = st.get("net_cash"), st.get("de")
    status = "na" if nc is None and de is None else "good" if (nc or 0) > 0 else "ok" if (de or 0) < 150 else "bad"
    add("balance", "Balance sheet", "na" if fin else status, ("net cash " + _big(nc)) if (nc or 0) > 0 else
        ("net debt " + _big(-nc)) if nc is not None else "n/a", "Cash minus debt. Net cash gives a company room in a downturn.")
    pv = (doc.get("screener") or {}).get("pe_vs_sector")
    fpe = st.get("fwd_pe")
    add("value", "Valuation", "na" if pv is None else "good" if pv <= -0.10 else "ok" if pv <= 0.30 else "bad",
        f"{fpe:.1f}x fwd P/E" if fpe else "n/a", "Forward P/E against the median of its sector."
        + (f" This stock: {_pct(pv, 0)} vs sector." if pv is not None else ""))
    up = an.get("upside")
    add("analysts", "Analyst upside", "na" if up is None else "good" if up >= 0.15 else "ok" if up >= 0.03 else "bad",
        _pct(up, 0), f"Average 12-month target {_usd(an.get('mean'))} from {int(an['n']) if an.get('n') else 'n/a'} analysts.")
    vm = lv.get("vs_ma") or {}
    s200, s50 = vm.get("200"), vm.get("50")
    add("trend", "Price trend", "na" if s200 is None else "good" if s200 > 0 and (s50 or 0) > 0 else "bad" if s200 < 0 and (s50 or 0) < 0 else "ok",
        f"{_pct(s200, 0)} vs 200-day" if s200 is not None else "n/a", "Above the 200-day average means the long-term trend is up.")
    return rows


# ------------------------------------------------------------------------------------------- trade plan
def _limit_price(z: dict, price: float) -> float:
    """A limit a hair above the level (buyers tend to step in just before the exact price), never above the zone."""
    lp = min(z.get("zhi") or z["price"], z["price"] * 1.004, price * 0.99)
    return round(lp, 2)


def trade_plan(doc: dict) -> dict:
    t = doc["t"]
    lv = doc.get("levels") or {}
    if not lv:
        return {"verdict": "N/A", "headline": "Not enough price history to build a plan.", "orders": [], "reasons": []}
    price = lv["price"]
    sigma_d = lv["sigma_d"]
    sigma_w = sigma_d * math.sqrt(5)
    zones = lv.get("zones") or []
    ret = lv.get("ret") or {}
    vm = lv.get("vs_ma") or {}
    rsi = lv.get("rsi14")
    sc = doc.get("screener") or {}
    opts = doc.get("options") or {}
    cats = doc.get("catalysts") or []
    fl = doc.get("flags") or []
    moves = doc.get("moves") or []
    ne = doc.get("next_earnings")

    # ---- what happened: last 5 sessions
    last5 = moves[-5:]
    spy5 = None
    sp = [m.get("spy") for m in last5 if m.get("spy") is not None]
    if sp:
        spy5 = float(np.prod([1 + x for x in sp]) - 1)
    r5 = ret.get("5d")
    big = sorted([m for m in moves[-5:] if m.get("big")], key=lambda m: -abs(m["pct"] or 0))
    lw_text = f"{t} is {_pct(r5)} over the last 5 sessions" + (f" (S&P 500 {_pct(spy5)})" if spy5 is not None else "") + "."
    if big:
        b = big[0]
        lw_text += f" Biggest move: {_when(b['d'])} {_pct(b['pct'])}" + (f" - {b.get('ai') or b['reason']}" if (b.get('ai') or b.get('reason')) else "") + "."

    # ---- what's coming: next 10 sessions
    soon = [c for c in cats if c["sessions"] <= 10 and c["impact"] in ("high", "medium")]
    high_soon = [c for c in soon if c["impact"] == "high" and c["sessions"] <= 5]
    earn_soon = ne is not None and ne.get("sessions") is not None and ne["sessions"] <= 7
    week_move = opts.get("week_move")

    bad_flags = sum(1 for x in fl if x["lvl"] == "bad")
    bad_text = [x["text"] for x in fl if x["lvl"] == "bad"]
    signal = sc.get("signal") or ""
    sharp_drop = r5 is not None and r5 <= -1.5 * sigma_w
    downtrend = (vm.get("50") or 0) < -0.10 and (vm.get("20") or 0) < -0.03
    extended = (rsi is not None and rsi >= 70) or ((vm.get("20") or 0) >= max(0.06, 2 * sigma_w))
    sups = lv.get("supports") or []
    near = sups[0] if sups else None
    at_support = near is not None and near["dist"] >= -0.015 and near["score"] >= 2.0

    reasons: list[str] = []
    orders: list[dict] = []

    def zone_order(z, alloc, label=None):
        return {"type": "limit", "label": label or f"{z['name']} limit", "price": _limit_price(z, price), "alloc": alloc,
                "level": z["price"], "dist": round(_limit_price(z, price) / price - 1, 4), "fill5": z.get("p5"),
                "fill10": z.get("p10"), "fill21": z.get("p21"), "why": z.get("why") or []}

    def ladder(zs):
        zs = zs[:3]
        alloc = {1: [100], 2: [40, 60], 3: [30, 40, 30]}.get(len(zs), [])
        return [zone_order(z, a) for z, a in zip(zs, alloc)]

    if bad_flags >= 3 or (signal == "AVOID" and bad_flags >= 2):
        verdict = "AVOID"
        headline = f"Red flags outweigh the price: don't buy {t} yet. If you still want a position, only bid at the deepest levels"
        orders = ladder(zones[-2:])
        reasons.append(f"{bad_flags} red flags: " + " ".join(bad_text[:3]))
    elif signal == "AVOID":
        verdict = "WAIT"
        why = bad_text[0] if bad_text else "it ranks in the bottom half of the S&P 500 on value, momentum and analyst upside"
        headline = f"Weak setup (Buy Score {sc.get('buy_score') or 0:.0f}). Only buy on a dip" + \
            (f": limit orders at {', '.join(_usd(_limit_price(z, price)) for z in zones[-2:])}" if zones else "")
        orders = ladder(zones[-2:])
        reasons.append(f"Why wait: {why[0].lower() + why[1:] if why else why}")
    elif earn_soon:
        mv = ne.get("implied_move") or ne.get("hist_move")
        verdict = "WAIT"
        headline = f"Earnings {_when(ne['date'])}: wait for the report, or leave limit orders where a sell-off would land"
        reach = [z for z in zones if mv is None or abs(z["dist"]) <= mv * 1.3] or zones[:1]
        alloc = [100] if len(reach) == 1 else [40, 60] if len(reach) == 2 else [30, 40, 30]
        orders = [zone_order(z, a) for z, a in zip(reach[:3], alloc)]
        if mv:
            reasons.append(f"The options market expects about +/-{_pct(mv, 1, False)} on earnings, i.e. {_usd(price * (1 - mv))} to "
                           f"{_usd(price * (1 + mv))}. Buying the day before is a coin flip on the result.")
    elif sharp_drop or downtrend:
        verdict = "LIMIT"
        lvls = ", ".join(_usd(_limit_price(z, price)) for z in zones[:3])
        if sharp_drop:
            headline = f"Falling fast: don't buy it all now. Ladder limit orders at {lvls}"
            reasons.append(f"Down {_pct(-r5, 1, False)} in 5 sessions, more than 1.5x its normal weekly move ({_pct(sigma_w, 1, False)}). "
                           "Sharp drops often overshoot, and the bottom is rarely the first dip.")
        else:
            headline = f"Still in a downtrend: build the position with limit orders at {lvls} rather than all at once"
            reasons.append(f"{_pct(-vm['50'], 0, False)} below its 50-day average. Until it gets back above that line, "
                           "rallies tend to fade and lower prices are likely to come back.")
        orders = ladder(zones)
    elif extended:
        verdict = "LIMIT"
        headline = f"Stretched after a run-up. Wait for a pullback: limit at {_usd(_limit_price(zones[0], price)) if zones else 'n/a'}"
        orders = [zone_order(z, a) for z, a in zip(zones[:2], [50, 50])] if len(zones) >= 2 else [zone_order(z, 100) for z in zones]
        reasons.append(f"{_pct(vm.get('20'), 1)} above its 20-day average" + (f", RSI {rsi:.0f}" if rsi else "") +
                       ". After runs like this the stock usually gives some back before the next leg.")
    elif at_support and not high_soon:
        verdict = "BUY NOW"
        headline = f"Sitting on support near {_usd(near['price'])}: buying here gives a clear line to manage risk against"
        orders = [{"type": "market", "label": "Buy now", "price": price, "alloc": 60, "dist": 0.0, "why": near.get("why") or []}]
        below = [z for z in zones if z["price"] < near["price"] * 0.99]
        if below:
            orders.append(zone_order(below[0], 40))
        else:
            orders[0]["alloc"] = 100
    else:
        verdict = "SCALE IN"
        first = "Buy a third now" if not high_soon else "Buy a small starter now (or wait until after the event)"
        headline = f"{first}, and set limit orders lower for the rest"
        orders = [{"type": "market", "label": "Buy now", "price": price, "alloc": 30 if not high_soon else 20, "dist": 0.0, "why": []}]
        rest = 100 - orders[0]["alloc"]
        zs = zones[:2]
        split = [rest] if len(zs) == 1 else [round(rest * 0.45), rest - round(rest * 0.45)]
        orders += [zone_order(z, a) for z, a in zip(zs, split)]
        if not zs:
            orders[0]["alloc"] = 100

    if high_soon:
        ev = high_soon[0]
        mv = ev.get("move")
        reasons.append(f"{ev['title']} on {ev['when']}" + (f": {t} has moved {_pct(mv, 1, False)} on average on these days" if mv and ev["kind"] != "earnings" else "")
                       + ". Limit orders placed before the event can catch a volatility dip; market orders take whatever price the news leaves.")
    for c in soon:
        if c is (high_soon[0] if high_soon else None):
            continue
        if c["kind"] in ("peer", "cpi", "fomc", "jobs", "ppi", "pce") and len(reasons) < 5:
            reasons.append(f"{c['title']} on {c['when']}" + (f" ({c['stock_note']})" if c.get("stock_note") else "") + ".")
    if week_move:
        reasons.append(f"Options price a move of about +/-{_pct(week_move, 1, False)} by {_when(opts['week_exp'])} "
                       f"({_usd(price * (1 - week_move))} to {_usd(price * (1 + week_move))}).")
    for o in orders:
        if o["type"] == "limit" and o.get("fill10") is not None:
            o["note"] = f"{_pct(o['fill10'], 0, False)} chance it trades there within 2 weeks at normal volatility"

    # Keep orders open through the last important event in the next 2 weeks, plus two sessions.
    gt = None
    if soon:
        last = max(_d(c["date"]) for c in soon)
        gt = last + timedelta(days=4)
    else:
        gt = date.today() + timedelta(days=14)
    deepest = min((o.get("level") or o["price"]) for o in orders) if orders else price
    # One day's true range below the deepest level, capped so a volatile week can't push the line absurdly far away.
    buf = min(lv.get("atr14") or price * 0.03, 1.5 * (lv.get("sigma_d") or 0.03) * price, 0.06 * deepest)
    stop = round(deepest - buf, 2)
    res = lv.get("resistances") or []
    targets = [{"price": r["price"], "label": ", ".join(r["why"][:2]), "dist": r["dist"]} for r in res[:2]]
    an = doc.get("analysts") or {}
    if an.get("mean"):
        targets.append({"price": an["mean"], "label": f"analysts' average 12-month target ({int(an['n']) if an.get('n') else '?'} analysts)",
                        "dist": an.get("upside")})

    nd = doc.get("next_day") or {}
    tom = None
    if lv.get("ranges"):
        r1 = lv["ranges"]["1d"]
        tom = {"lo": r1["lo"], "hi": r1["hi"], "pct": r1["pct"], "text": None}
        stat = nd.get("cond") if not nd.get("streak_stat") or abs(nd.get("streak", 0)) < 3 else nd["streak_stat"]
        if stat:
            tom["text"] = (f"{stat['label'].capitalize()}, {t} closed higher the next day {_pct(stat['up'], 0, False)} of the time "
                           f"(last 2 years, {stat['n']} cases, average {_pct(stat['avg'])}).")
        tmr = [c for c in cats if c["sessions"] == 1 and c["impact"] in ("high", "medium")]
        if tmr:
            tom["event"] = f"Tomorrow: {tmr[0]['title']}."

    risk = "high" if sigma_d * math.sqrt(252) >= 0.55 or high_soon or earn_soon else "medium" if sigma_d * math.sqrt(252) >= 0.30 else "low"
    return {
        "verdict": verdict, "headline": headline, "orders": orders, "good_till": gt.isoformat() if gt else None,
        "stop": {"price": stop, "dist": round(stop / price - 1, 4),
                 "text": f"A daily close below {_usd(stop)} ({_pct(stop / price - 1)}) means the support levels failed. Reassess rather than keep buying."},
        "targets": targets, "last_week": {"ret5": r5, "spy5": spy5, "text": lw_text},
        "next_events": soon[:5], "tomorrow": tom, "reasons": reasons, "risk": risk,
        "week": {"move": week_move, "exp": opts.get("week_exp"), "range": lv["ranges"]["1w"]},
        "vol": {"annual": lv.get("vol_used"), "source": lv.get("vol_source"), "daily": sigma_d},
    }
