"""Entry-point analysis from daily price history.

Finds support and resistance levels (moving averages, swing lows/highs, high-volume price zones, unfilled gaps,
the 52-week range, round numbers), merges nearby ones, scores them by how many independent reasons point at
the same price, and estimates how likely the stock is to trade down to each level within N sessions.

The probabilities assume a driftless random walk with the stock's implied (or recent) volatility. They are a
yardstick for "how far is that level, in this stock's normal movement", not a forecast.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

# How much each kind of evidence counts when several point at the same price.
W = {"ma20": 1.0, "ma50": 2.0, "ma100": 1.5, "ma200": 2.5, "swing_old": 1.0, "swing": 1.5, "swing_recent": 2.0, "volume": 1.5,
     "gap": 1.0, "hi52": 1.5, "lo52": 1.5, "round": 0.5}
MERGE_PCT = 0.012   # candidates within 1.2% of each other are one level


def _phi(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def touch_prob(price: float, level: float, sigma_d: float, days: int) -> float | None:
    """P(the price trades at `level` at least once within `days` sessions); reflection principle, zero drift."""
    if not (price > 0 and level > 0 and sigma_d > 0 and days > 0):
        return None
    z = abs(math.log(level / price)) / (sigma_d * math.sqrt(days))
    return float(min(1.0, 2.0 * (1.0 - _phi(z))))


def _pivots(s: pd.Series, k: int, lows: bool) -> list[tuple[pd.Timestamp, float]]:
    v = s.to_numpy(float)
    out = []
    for i in range(k, len(v) - k):
        win = v[i - k:i + k + 1]
        if np.isnan(v[i]):
            continue
        if (lows and v[i] == np.nanmin(win)) or (not lows and v[i] == np.nanmax(win)):
            out.append((s.index[i], float(v[i])))
    return out


def _volume_nodes(h, l, c, v, bars: int = 120) -> list[float]:
    """Price zones where the most shares changed hands over the last ~6 months."""
    tp = ((h + l + c) / 3).tail(bars)
    vol = v.tail(bars)
    ok = tp.notna() & vol.notna()
    tp, vol = tp[ok], vol[ok]
    if len(tp) < 30:
        return []
    lo, hi = float(tp.min()), float(tp.max())
    if hi <= lo:
        return []
    nb = int(min(60, max(15, (hi / lo - 1) / 0.01)))
    hist, edges = np.histogram(tp, bins=nb, range=(lo, hi), weights=vol)
    mean = hist.mean()
    out = []
    for i in range(len(hist)):
        left = hist[i - 1] if i > 0 else -1
        right = hist[i + 1] if i < len(hist) - 1 else -1
        if hist[i] >= 1.4 * mean and hist[i] >= left and hist[i] >= right:
            out.append(float((edges[i] + edges[i + 1]) / 2))
    return out


def _round_step(p: float) -> float:
    return 50 if p > 1000 else 10 if p > 200 else 5 if p > 50 else 1 if p > 10 else 0.5


def _cluster(cands: list[dict]) -> list[dict]:
    cands = sorted(cands, key=lambda x: x["price"])
    groups: list[list[dict]] = []
    for c in cands:
        if groups:
            g = groups[-1]
            centre = sum(x["price"] * x["w"] for x in g) / sum(x["w"] for x in g)
            if abs(c["price"] / centre - 1) <= MERGE_PCT:
                g.append(c)
                continue
        groups.append([c])
    out = []
    for g in groups:
        wsum = sum(x["w"] for x in g)
        price = sum(x["price"] * x["w"] for x in g) / wsum
        # Two swing lows at the same price are stronger than one, but not 3x stronger.
        by_kind: dict[str, float] = {}
        for x in g:
            by_kind[x["kind"]] = by_kind.get(x["kind"], 0) + x["w"] * (1.0 if x["kind"] not in by_kind else 0.5)
        reasons = [x["label"] for x in sorted(g, key=lambda x: -x["w"])]
        seen, uniq = set(), []
        for r in reasons:
            if r not in seen:
                seen.add(r)
                uniq.append(r)
        out.append({"price": round(price, 2), "lo": round(min(x["price"] for x in g), 2),
                    "hi": round(max(x["price"] for x in g), 2), "score": round(sum(by_kind.values()), 2),
                    "why": uniq[:4], "kinds": sorted(by_kind)})
    return out


def analyze(o: pd.Series, h: pd.Series, l: pd.Series, c: pd.Series, v: pd.Series,
            iv: float | None = None, last_price: float | None = None) -> dict:
    c = c.dropna()
    if len(c) < 60:
        return {}
    h, l, o, v = h.reindex(c.index), l.reindex(c.index), o.reindex(c.index), v.reindex(c.index)
    price = float(last_price) if last_price and last_price > 0 else float(c.iloc[-1])
    lr = np.log(c).diff().dropna()
    hv20 = float(lr.tail(20).std() * math.sqrt(252))
    hv60 = float(lr.tail(60).std() * math.sqrt(252))
    use_iv = iv is not None and 0.05 < iv < 3.0
    vol_annual = float(iv) if use_iv else max(hv20, hv60)
    sigma_d = vol_annual / math.sqrt(252)

    prev = c.shift(1)
    tr = pd.concat([h - l, (h - prev).abs(), (l - prev).abs()], axis=1).max(axis=1)
    atr14 = float(tr.tail(14).mean())

    ma = {n: float(c.tail(n).mean()) for n in (20, 50, 100, 200) if len(c) >= n}
    year = c.tail(252)
    hi52, lo52 = float(h.tail(252).max()), float(l.tail(252).min())

    cands: list[dict] = []
    for n, val in ma.items():
        cands.append({"price": val, "w": W[f"ma{n}"], "kind": f"ma{n}", "label": f"{n}-day average"})
    recent_cut = c.index[-60] if len(c) > 60 else c.index[0]
    year_cut = c.index[-252] if len(c) > 252 else c.index[0]

    def swing_kind(d):
        return "swing_recent" if d >= recent_cut else "swing" if d >= year_cut else "swing_old"

    def swing_label(d, word):
        # Month + day only for the last ~7 months; older dates get the year so "Dec 12" can't read as upcoming.
        return f"{d:%b} {d.day} {word}" if d >= c.index[-1] - pd.Timedelta(days=210) else f"{d:%b} {d.year} {word}"

    for d, val in _pivots(l, 5, lows=True):
        cands.append({"price": val, "w": W[swing_kind(d)], "kind": "swing", "label": swing_label(d, "low")})
    for d, val in _pivots(h, 5, lows=False):
        cands.append({"price": val, "w": W[swing_kind(d)], "kind": "swing", "label": swing_label(d, "high")})
    for val in _volume_nodes(h, l, c, v):
        cands.append({"price": val, "w": W["volume"], "kind": "volume", "label": "heavy-volume zone"})
    # Unfilled gaps in the last ~6 months: the old price never got revisited.
    hh, ll = h.tail(130), l.tail(130)
    for i in range(1, len(hh)):
        if ll.iloc[i] > hh.iloc[i - 1] * 1.01 and ll.iloc[i:].min() > hh.iloc[i - 1]:
            cands.append({"price": float(hh.iloc[i - 1]), "w": W["gap"], "kind": "gap",
                          "label": f"unfilled gap ({hh.index[i]:%b} {hh.index[i].day})"})
        if hh.iloc[i] < ll.iloc[i - 1] * 0.99 and hh.iloc[i:].max() < ll.iloc[i - 1]:
            cands.append({"price": float(ll.iloc[i - 1]), "w": W["gap"], "kind": "gap",
                          "label": f"unfilled gap ({hh.index[i]:%b} {hh.index[i].day})"})
    cands.append({"price": hi52, "w": W["hi52"], "kind": "hi52", "label": "52-week high"})
    cands.append({"price": lo52, "w": W["lo52"], "kind": "lo52", "label": "52-week low"})
    step = _round_step(price)
    for k in range(-6, 7):
        r = (math.floor(price / step) + k) * step
        if r > 0 and abs(r / price - 1) < 0.15:
            cands.append({"price": float(r), "w": W["round"], "kind": "round", "label": f"round number ${r:g}"})

    groups = _cluster([x for x in cands if 0.6 * price < x["price"] < 1.5 * price])

    def enrich(g: dict) -> dict:
        g = dict(g)
        g["dist"] = round(g["price"] / price - 1, 4)
        g["p5"] = touch_prob(price, g["price"], sigma_d, 5)
        g["p10"] = touch_prob(price, g["price"], sigma_d, 10)
        g["p21"] = touch_prob(price, g["price"], sigma_d, 21)
        g["sigmas"] = round(abs(math.log(g["price"] / price)) / sigma_d, 2) if sigma_d else None  # in daily moves
        return g

    supports = [enrich(g) for g in groups if g["price"] < price * 0.997 and g["score"] >= 1.5]
    supports = sorted(supports, key=lambda g: -g["price"])[:8]
    resist = [enrich(g) for g in groups if g["price"] > price * 1.003 and g["score"] >= 1.5]
    resist = sorted(resist, key=lambda g: g["price"])[:4]

    # Entry plan: up to three distinct zones, nearest first, skipping weak levels that crowd a stronger one.
    # A limit order only makes sense meaningfully below the price: at least 1% or ~half a normal day's move.
    min_gap = max(0.01, 0.4 * sigma_d)
    # ...and within reach: no deeper than ~1.5 typical monthly moves (at least 12%), or it would almost never fill.
    max_gap = max(0.12, 1.5 * sigma_d * math.sqrt(21))
    plan, names = [], ["Starter", "Core", "Deep value"]
    for g in supports:
        if g["dist"] > -min_gap or g["dist"] < -max_gap:
            continue
        if len(plan) == 3:
            break
        if g["score"] < 2.0 and len(plan) < 2 and any(s["score"] >= 2.0 for s in supports if s["price"] < g["price"]):
            continue
        if plan and g["price"] > plan[-1]["price"] * (1 - 0.02):
            continue
        plan.append(g)
    # Not enough chart levels below (e.g. the stock sits at a 52-week low): fall back to the stock's own
    # typical weekly / two-week downside, which is where dip buyers usually show up.
    for days, label in ((5, "a typical 1-week drop (1 sigma)"), (10, "a typical 2-week drop (1 sigma)"),
                        (21, "a typical 1-month drop (1 sigma)")):
        if len(plan) >= 3:
            break
        lvl = price * math.exp(-sigma_d * math.sqrt(days))
        if plan and lvl > plan[-1]["price"] * (1 - 0.02):
            continue
        if lvl < 0.5 * price:
            break
        plan.append(enrich({"price": round(lvl, 2), "lo": round(lvl, 2), "hi": round(lvl, 2), "score": 1.0,
                            "why": [label], "kinds": ["vol"]}))
    plan = sorted(plan, key=lambda g: -g["price"])
    alloc = {1: [100], 2: [40, 60], 3: [30, 40, 30]}.get(len(plan), [])
    zones = []
    for i, g in enumerate(plan):
        span = max(g["hi"] - g["lo"], g["price"] * 0.008)
        zones.append({**g, "name": names[i], "alloc": alloc[i],
                      "zlo": round(g["price"] - span / 2, 2), "zhi": round(g["price"] + span / 2, 2)})

    def rng(days: int, k: float = 1.0) -> dict:
        m = k * sigma_d * math.sqrt(days)
        return {"lo": round(price * math.exp(-m), 2), "hi": round(price * math.exp(m), 2), "pct": round(math.exp(m) - 1, 4)}

    # RSI(14), Wilder-style smoothing.
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = float((100 - 100 / (1 + up / dn.replace(0, np.nan))).iloc[-1])

    return {
        "price": round(price, 2), "atr14": round(atr14, 2), "atr_pct": round(atr14 / price, 4),
        "hv20": round(hv20, 4), "hv60": round(hv60, 4), "vol_used": round(vol_annual, 4),
        "vol_source": "options" if use_iv else "history", "sigma_d": round(sigma_d, 5),
        "ma": {str(k): round(val, 2) for k, val in ma.items()},
        "vs_ma": {str(k): round(price / val - 1, 4) for k, val in ma.items()},
        "hi52": round(hi52, 2), "lo52": round(lo52, 2), "from_high": round(price / hi52 - 1, 4),
        "rsi14": None if np.isnan(rsi) else round(rsi, 1),
        "ret": {k: (round(float(c.iloc[-1] / c.iloc[-n - 1] - 1), 4) if len(c) > n else None)
                for k, n in (("1d", 1), ("5d", 5), ("1m", 21), ("3m", 63), ("6m", 126), ("1y", 252))},
        "ytd": round(float(c.iloc[-1] / year[year.index.year < c.index[-1].year].iloc[-1] - 1), 4)
               if (year.index.year < c.index[-1].year).any() else None,
        "supports": supports, "resistances": resist, "zones": zones,
        "ranges": {"1d": rng(1), "1w": rng(5), "1m": rng(21), "1m2": rng(21, 2.0)},
    }


def next_day_stats(c: pd.Series) -> dict | None:
    """Base rates from this stock's own history: what happened the session after a day like today."""
    c = c.dropna()
    r = c.pct_change().dropna()
    if len(r) < 150:
        return None
    last = float(r.iloc[-1])
    sd = float(r.tail(250).std())
    nxt = r.shift(-1)

    def summarise(mask: pd.Series, label: str) -> dict | None:
        m = mask & nxt.notna()
        n = int(m.sum())
        if n < 8:
            return None
        x = nxt[m]
        return {"label": label, "n": n, "up": round(float((x > 0).mean()), 3), "avg": round(float(x.mean()), 4),
                "med": round(float(x.median()), 4)}

    if last <= -1.5 * sd:
        cond = summarise(r <= -1.5 * sd, f"after a drop bigger than {1.5 * sd:.1%}")
    elif last >= 1.5 * sd:
        cond = summarise(r >= 1.5 * sd, f"after a jump bigger than {1.5 * sd:.1%}")
    elif last < 0:
        cond = summarise((r < 0) & (r > -1.5 * sd), "after a modest down day")
    else:
        cond = summarise((r >= 0) & (r < 1.5 * sd), "after a modest up day")

    # Consecutive down/up sessions ending today.
    sign = np.sign(r.to_numpy())
    streak = 0
    for s in sign[::-1]:
        if s == sign[-1] and s != 0:
            streak += 1
        else:
            break
    streak_stat = None
    if streak >= 2:
        run = pd.Series(sign, index=r.index)
        cnt = run.groupby((run != run.shift()).cumsum()).cumcount() + 1
        mask = (run == sign[-1]) & (cnt >= streak)
        word = "down" if sign[-1] < 0 else "up"
        streak_stat = summarise(mask, f"after {streak}+ {word} days in a row")
    return {"last": round(last, 4), "streak": int(streak * (1 if sign[-1] > 0 else -1)), "cond": cond,
            "streak_stat": streak_stat, "all_up": round(float((r > 0).mean()), 3), "sd": round(sd, 4)}
