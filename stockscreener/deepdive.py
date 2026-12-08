"""Per-stock research pages: fetch the extra data and assemble one JSON document per ticker."""
from __future__ import annotations

import math
from datetime import date, datetime, timezone

import numpy as np
import pandas as pd
import yfinance as yf

from . import levels, outlook, timeline
from .calendar_data import trading_days_between

NaN = float("nan")


# ----------------------------------------------------------------------------------------------- helpers
def f(x, nd: int = 4):
    """JSON-safe float."""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if not math.isfinite(x) else round(x, nd)


def _row(df: pd.DataFrame | None, names: list[str]) -> pd.Series | None:
    if df is None or getattr(df, "empty", True):
        return None
    for n in names:
        if n in df.index:
            s = pd.to_numeric(df.loc[n], errors="coerce")
            if isinstance(s, pd.DataFrame):
                s = s.iloc[0]
            s.index = pd.to_datetime(s.index)
            if getattr(s.index, "tz", None) is not None:
                s.index = s.index.tz_localize(None)
            return s.sort_index()
    return None


def _ny_date(ts) -> date | None:
    try:
        return pd.Timestamp(ts, unit="s", tz="UTC").tz_convert("America/New_York").date()
    except Exception:
        return None


# ----------------------------------------------------------------------------------------------- fetch
def _options(t: yf.Ticker, price: float, earn_day: date | None, sigma_d: float | None = None) -> dict:
    """At-the-money straddles: what the options market is pricing as the move by each expiry."""
    out: dict = {"expiries": []}
    try:
        exps = list(t.options)
    except Exception:
        return out
    if not exps or not price:
        return out
    today = date.today()
    ds = [(e, (date.fromisoformat(e) - today).days) for e in exps]
    ds = [(e, n) for e, n in ds if n >= 1]
    if not ds:
        return out
    want = {}
    week = next((e for e, n in ds if n >= 4), None)
    if week:
        want[week] = "week"
    month = min(ds, key=lambda x: abs(x[1] - 30))[0]
    want.setdefault(month, "month")
    if earn_day and 0 <= (earn_day - today).days <= 70:
        e_exp = next((e for e, n in ds if date.fromisoformat(e) >= earn_day), None)
        if e_exp:
            want[e_exp] = "earnings" if want.get(e_exp) is None else want[e_exp] + "+earnings"
    for exp, role in sorted(want.items()):
        try:
            ch = t.option_chain(exp)
        except Exception:
            continue
        calls, puts = ch.calls, ch.puts
        if calls is None or puts is None or calls.empty or puts.empty:
            continue
        strikes = sorted(set(calls["strike"]) & set(puts["strike"]))
        if not strikes:
            continue
        k = min(strikes, key=lambda s: abs(s - price))
        c, p = calls[calls["strike"] == k].iloc[0], puts[puts["strike"] == k].iloc[0]

        def mid(o):
            b, a, lp = float(o.get("bid") or 0), float(o.get("ask") or 0), float(o.get("lastPrice") or 0)
            return (b + a) / 2 if b > 0 and a > 0 else lp

        straddle = mid(c) + mid(p)
        ivs = [float(x) for x in (c.get("impliedVolatility"), p.get("impliedVolatility")) if x and 0.03 < float(x) < 4]
        days = trading_days_between(today, date.fromisoformat(exp))
        move = straddle / price if straddle > 0 else None
        # A straddle prices the *average* absolute move; 1 standard deviation is ~1.25x that.
        iv_from_straddle = (move * math.sqrt(math.pi / 2) / math.sqrt(max(days, 1) / 252)) if move else None
        out["expiries"].append({"exp": exp, "role": role, "strike": f(k, 2), "straddle": f(straddle, 2),
                                "move": f(move), "iv": f(np.mean(ivs)) if ivs else None,
                                "iv_straddle": f(iv_from_straddle), "sessions": days})
    m = next((x for x in out["expiries"] if "month" in x["role"]), None)
    if m:
        out["iv30"] = m["iv_straddle"] if m["iv_straddle"] and 0.05 < m["iv_straddle"] < 3 else m["iv"]
    w = next((x for x in out["expiries"] if "week" in x["role"]), None)
    if w:
        out["week_move"], out["week_exp"] = w["move"], w["exp"]
    e = next((x for x in out["expiries"] if "earnings" in x["role"]), None)
    if e and e["move"] and earn_day:
        # The straddle prices every session until expiry. Strip out the normal days so only the
        # earnings-day move is left:  sigma_total^2 = sigma_day^2 * (n - 1) + sigma_event^2
        n = max(e["sessions"], 1)
        extra_days = trading_days_between(earn_day, date.fromisoformat(e["exp"]))
        if extra_days <= 10:
            tot = e["move"] / math.sqrt(2 / math.pi)
            sd = sigma_d or 0.0
            ev = tot ** 2 - sd ** 2 * (n - 1)
            if ev > 0:
                out["earn_move"] = f(math.sqrt(ev) * math.sqrt(2 / math.pi))
                out["earn_exp"] = e["exp"]
    return out


def fetch_extra(ticker: str, info: dict, raw: dict | None, sigma_d: float | None = None) -> dict:
    """Network calls for one ticker. Never raises; missing pieces are simply absent."""
    t = yf.Ticker(ticker)
    out: dict = {"ticker": ticker}
    raw = dict(raw or {})
    if not info:
        try:
            info = t.info or {}
            out["info"] = info
        except Exception:
            info = {}
    try:
        if raw.get("_ed") is None:
            raw["_ed"] = t.get_earnings_dates(limit=16)
    except Exception:
        pass
    try:
        if raw.get("_ud") is None:
            ud = t.upgrades_downgrades
            raw["_ud"] = ud.head(60) if ud is not None else None
    except Exception:
        pass
    try:
        if raw.get("_inc") is None:
            raw["_inc"], raw["_cf"] = t.quarterly_income_stmt, t.quarterly_cashflow
    except Exception:
        pass
    out["raw"] = raw
    for key, getter in (("recs", lambda: t.recommendations), ("eps_est", lambda: t.earnings_estimate),
                        ("rev_est", lambda: t.revenue_estimate), ("eps_trend", lambda: t.eps_trend),
                        ("eps_revs", lambda: t.eps_revisions), ("inc_y", lambda: t.income_stmt),
                        ("cf_y", lambda: t.cashflow), ("bs_q", lambda: t.quarterly_balance_sheet)):
        try:
            out[key] = getter()
        except Exception:
            out[key] = None
    try:
        s = yf.Search(ticker, news_count=15, include_research=False, enable_fuzzy_query=False)
        out["news"] = [{"title": n.get("title"), "publisher": n.get("publisher"), "link": n.get("link"),
                        "time": n.get("providerPublishTime"), "related": n.get("relatedTickers") or []}
                       for n in (s.news or []) if n.get("title")]
    except Exception:
        out["news"] = []
    price = info.get("regularMarketPrice") or info.get("currentPrice")
    earn_day = _ny_date(info.get("earningsTimestampStart") or info.get("earningsTimestamp"))
    try:
        out["options"] = _options(t, float(price) if price else 0.0, earn_day, sigma_d)
    except Exception:
        out["options"] = {"expiries": []}
    return out


# ----------------------------------------------------------------------------------------------- build
def _quarters(inc, cf, bs, earnings: list[dict]) -> dict | None:
    rev = _row(inc, ["Total Revenue", "Operating Revenue"])
    if rev is None or rev.dropna().empty:
        return None
    rev = rev.dropna().tail(6)
    qs = rev.index

    def al(df, names):
        s = _row(df, names)
        return s.reindex(qs) if s is not None else pd.Series(np.nan, index=qs)

    gp = al(inc, ["Gross Profit"])
    op = al(inc, ["Operating Income", "Total Operating Income As Reported"])
    ni = al(inc, ["Net Income", "Net Income Common Stockholders"])
    eps = al(inc, ["Diluted EPS", "Basic EPS"])
    ocf = al(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"])
    capex = al(cf, ["Capital Expenditure"])
    fcf = al(cf, ["Free Cash Flow"])
    if fcf.isna().all():
        fcf = ocf + capex
    buyback = al(cf, ["Repurchase Of Capital Stock", "Common Stock Repurchase"])
    divs = al(cf, ["Cash Dividends Paid", "Common Stock Dividend Paid"])
    cash = al(bs, ["Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"])
    debt = al(bs, ["Total Debt"])
    shares = al(bs, ["Ordinary Shares Number", "Share Issued"])

    # Year-over-year needs the same quarter a year earlier: look it up in the full revenue history.
    full = _row(inc, ["Total Revenue", "Operating Revenue"])
    yoy = []
    for q in qs:
        prior = full[(full.index >= q - pd.Timedelta(days=380)) & (full.index <= q - pd.Timedelta(days=350))] if full is not None else []
        yoy.append(f(rev[q] / prior.iloc[0] - 1) if len(prior) and prior.iloc[0] > 0 else None)

    # Attach the EPS estimate/actual of the report that followed each quarter end.
    rep = [(pd.Timestamp(e["date"]), e) for e in earnings]
    est, act, sur, react = [], [], [], []
    for q in qs:
        m = [e for d, e in rep if q < d <= q + pd.Timedelta(days=120)]
        e = m[0] if m else {}
        est.append(e.get("est")); act.append(e.get("act")); sur.append(e.get("sur")); react.append(e.get("react"))

    def L(s):
        return [f(x, 2) for x in s]

    def ratio(a, b):
        return [f(x / y) if (pd.notna(x) and pd.notna(y) and y) else None for x, y in zip(a, b)]

    return {
        "q": [d.strftime("%b %Y") for d in qs], "end": [d.strftime("%Y-%m-%d") for d in qs],
        "rev": L(rev), "rev_yoy": yoy, "rev_qoq": [None] + [f(rev.iloc[i] / rev.iloc[i - 1] - 1) for i in range(1, len(rev))],
        "gp": L(gp), "op": L(op), "ni": L(ni), "eps": L(eps), "ocf": L(ocf), "capex": L(capex), "fcf": L(fcf),
        "buyback": L(buyback), "divs": L(divs), "cash": L(cash), "debt": L(debt), "shares": L(shares),
        "gm": ratio(gp, rev), "om": ratio(op, rev), "nm": ratio(ni, rev), "fcfm": ratio(fcf, rev),
        "eps_est": est, "eps_act": act, "eps_sur": sur, "react": react,
    }


def _annual(inc_y, cf_y) -> dict | None:
    rev = _row(inc_y, ["Total Revenue", "Operating Revenue"])
    if rev is None or rev.dropna().empty:
        return None
    rev = rev.dropna().tail(4)
    ys = rev.index

    def al(df, names):
        s = _row(df, names)
        return s.reindex(ys) if s is not None else pd.Series(np.nan, index=ys)

    ni = al(inc_y, ["Net Income", "Net Income Common Stockholders"])
    op = al(inc_y, ["Operating Income"])
    eps = al(inc_y, ["Diluted EPS", "Basic EPS"])
    fcf = al(cf_y, ["Free Cash Flow"])
    return {"y": [f"FY{d.year}" if d.month != 12 else str(d.year) for d in ys], "end": [d.strftime("%Y-%m-%d") for d in ys],
            "rev": [f(x, 0) for x in rev], "op": [f(x, 0) for x in op], "ni": [f(x, 0) for x in ni],
            "eps": [f(x, 2) for x in eps], "fcf": [f(x, 0) for x in fcf],
            "rev_g": [None] + [f(rev.iloc[i] / rev.iloc[i - 1] - 1) for i in range(1, len(rev))]}


def _estimates(eps_est, rev_est, eps_trend, eps_revs) -> dict:
    out = {}
    labels = {"0q": "This quarter", "+1q": "Next quarter", "0y": "This year", "+1y": "Next year"}
    for p, lab in labels.items():
        e = {}
        if eps_est is not None and not eps_est.empty and p in eps_est.index:
            r = eps_est.loc[p]
            e.update(eps=f(r.get("avg"), 3), eps_lo=f(r.get("low"), 3), eps_hi=f(r.get("high"), 3),
                     eps_ago=f(r.get("yearAgoEps"), 3), eps_g=f(r.get("growth")), n=f(r.get("numberOfAnalysts"), 0))
        if rev_est is not None and not rev_est.empty and p in rev_est.index:
            r = rev_est.loc[p]
            e.update(rev=f(r.get("avg"), 0), rev_lo=f(r.get("low"), 0), rev_hi=f(r.get("high"), 0),
                     rev_ago=f(r.get("yearAgoRevenue"), 0), rev_g=f(r.get("growth")))
        if eps_trend is not None and not eps_trend.empty and p in eps_trend.index:
            r = eps_trend.loc[p]
            cur, d30, d90 = r.get("current"), r.get("30daysAgo"), r.get("90daysAgo")
            e["rev30"] = f(cur / d30 - 1) if d30 and pd.notna(d30) and abs(d30) > 0.01 else None
            e["rev90"] = f(cur / d90 - 1) if d90 and pd.notna(d90) and abs(d90) > 0.01 else None
        if eps_revs is not None and not eps_revs.empty and p in eps_revs.index:
            r = eps_revs.loc[p]
            e["up30"], e["down30"] = f(r.get("upLast30days"), 0), f(r.get("downLast30days"), 0)
        if e:
            e["label"] = lab
            out[p] = e
    return out


def _analysts(info: dict, recs, ud, price: float) -> dict:
    a = {"mean": f(info.get("targetMeanPrice"), 2), "median": f(info.get("targetMedianPrice"), 2),
         "high": f(info.get("targetHighPrice"), 2), "low": f(info.get("targetLowPrice"), 2),
         "n": f(info.get("numberOfAnalystOpinions"), 0), "rec_mean": f(info.get("recommendationMean"), 2),
         "rec_key": info.get("recommendationKey"), "rating": info.get("averageAnalystRating")}
    a["upside"] = f(a["mean"] / price - 1) if a["mean"] and price else None
    if recs is not None and not recs.empty:
        hist = []
        for _, r in recs.iterrows():
            hist.append({"period": r.get("period"), **{k: int(r.get(k) or 0) for k in ("strongBuy", "buy", "hold", "sell", "strongSell")}})
        a["dist"] = hist[0] if hist else None
        a["dist_hist"] = hist
    actions = []
    if ud is not None and not ud.empty:
        d = ud.copy()
        d.index = pd.to_datetime(d.index)
        d = d.sort_index(ascending=False).head(25)
        for ts, r in d.iterrows():
            cur, pri = f(r.get("currentPriceTarget"), 2), f(r.get("priorPriceTarget"), 2)
            actions.append({"date": ts.strftime("%Y-%m-%d"), "firm": r.get("Firm"), "action": r.get("Action"),
                            "to": r.get("ToGrade"), "from": r.get("FromGrade"), "pt": cur or None, "prior": pri or None,
                            "pt_action": r.get("priceTargetAction")})
        recent = [x for x in actions if pd.Timestamp(x["date"]) >= pd.Timestamp.now() - pd.Timedelta(days=30)]
        a["last30"] = {"n": len(recent), "up": sum(1 for x in recent if x["action"] == "up"),
                       "down": sum(1 for x in recent if x["action"] == "down"),
                       "raised": sum(1 for x in recent if x["pt"] and x["prior"] and x["pt"] > x["prior"]),
                       "cut": sum(1 for x in recent if x["pt"] and x["prior"] and x["pt"] < x["prior"])}
    a["actions"] = actions
    return a


def _stats(info: dict, price: float, quarters: dict | None) -> dict:
    g = info.get
    fcf_ttm = None
    if quarters and sum(1 for x in quarters["fcf"][-4:] if x is not None) == 4:
        fcf_ttm = sum(quarters["fcf"][-4:])
    fcf_ttm = fcf_ttm if fcf_ttm is not None else g("freeCashflow")
    mcap = g("marketCap")
    cash, debt = g("totalCash"), g("totalDebt")
    dy = g("dividendYield")
    if dy is not None and dy > 0.3:  # Yahoo sometimes reports percent units
        dy = dy / 100
    # Yahoo stamps the ex-dividend date at 00:00 UTC of that day; converting to New York would shift it a day back.
    try:
        ex_div = pd.Timestamp(g("exDividendDate"), unit="s").date() if g("exDividendDate") else None
    except Exception:
        ex_div = None
    return {
        "mcap": f(mcap, 0), "ev": f(g("enterpriseValue"), 0), "pe": f(g("trailingPE"), 2), "fwd_pe": f(g("forwardPE"), 2),
        "peg": f(g("trailingPegRatio") or g("pegRatio"), 2), "ps": f(g("priceToSalesTrailing12Months"), 2),
        "pb": f(g("priceToBook"), 2), "ev_ebitda": f(g("enterpriseToEbitda"), 2), "eps": f(g("trailingEps"), 2),
        "fwd_eps": f(g("forwardEps"), 2), "beta": f(g("beta"), 2), "gm": f(g("grossMargins")), "om": f(g("operatingMargins")),
        "nm": f(g("profitMargins")), "roe": f(g("returnOnEquity")), "roa": f(g("returnOnAssets")),
        "rev_g": f(g("revenueGrowth")), "eps_g": f(g("earningsGrowth")), "rev_ttm": f(g("totalRevenue"), 0),
        "ebitda": f(g("ebitda"), 0), "fcf_ttm": f(fcf_ttm, 0), "fcf_yield": f(fcf_ttm / mcap) if fcf_ttm and mcap else None,
        "cash": f(cash, 0), "debt": f(debt, 0), "net_cash": f((cash or 0) - (debt or 0), 0) if cash is not None else None,
        "de": f(g("debtToEquity"), 1), "cur_ratio": f(g("currentRatio"), 2), "div_yield": f(dy), "div_rate": f(g("dividendRate"), 2),
        "payout": f(g("payoutRatio")), "shares": f(g("sharesOutstanding"), 0), "short_float": f(g("shortPercentOfFloat")),
        "short_ratio": f(g("shortRatio"), 2), "inst": f(g("heldPercentInstitutions")), "insider": f(g("heldPercentInsiders")),
        "avg_vol": f(g("averageVolume"), 0), "employees": g("fullTimeEmployees"),
        "ex_div": ex_div.isoformat() if ex_div else None,
    }


def _series(s: pd.Series, nd: int = 2) -> list:
    return [None if not np.isfinite(x) else round(float(x), nd) for x in s.to_numpy(float)]


def build(ticker: str, row: pd.Series, ctx: dict, extra: dict, intraday: dict | None, market: dict) -> dict:
    info = dict(ctx["info"].get(ticker) or {})
    info.update(extra.get("info") or {})
    raw = extra.get("raw") or {}
    oh = ctx["ohlcv"]
    c = oh["Close"][ticker].dropna() if ticker in oh["Close"] else pd.Series(dtype=float)
    o, h, l, v = (oh[k][ticker].reindex(c.index) for k in ("Open", "High", "Low", "Volume"))
    price = float(info.get("regularMarketPrice") or row.get("price") or (c.iloc[-1] if len(c) else 0))

    spy = market["closes"].get("SPY")
    sec_sym = market["sector_of"].get(ticker)
    sec = market["closes"].get(sec_sym) if sec_sym else None

    opts = extra.get("options") or {}
    lv = levels.analyze(o, h, l, c, v, iv=opts.get("iv30"), last_price=price) if len(c) >= 60 else {}
    nd = levels.next_day_stats(c) if len(c) else None

    earnings = timeline.earnings_reactions(raw.get("_ed"), c) if len(c) else []
    quarters = _quarters(raw.get("_inc"), raw.get("_cf"), extra.get("bs_q"), earnings)
    news = [n for n in (extra.get("news") or []) if not n.get("related") or ticker in n["related"] or len(n["related"]) <= 3]
    moves = timeline.build(c, v, spy, sec, market["sector_label"].get(sec_sym, ""), earnings, raw.get("_ud"), news) if len(c) else []
    ev_stats = timeline.event_day_stats(c) if len(c) else {}

    analysts = _analysts(info, extra.get("recs"), raw.get("_ud"), price)
    estimates = _estimates(extra.get("eps_est"), extra.get("rev_est"), extra.get("eps_trend"), extra.get("eps_revs"))
    stats = _stats(info, price, quarters)

    # Next earnings: Yahoo info timestamps, else the first unreported row of the earnings calendar.
    ne = None
    ts = info.get("earningsTimestampStart") or info.get("earningsTimestamp")
    if ts:
        dt = pd.Timestamp(ts, unit="s", tz="UTC").tz_convert("America/New_York")
        if dt.date() >= date.today():
            ne = {"date": dt.strftime("%Y-%m-%d"), "when": "after close" if dt.hour >= 12 else "before open",
                  "estimated": bool(info.get("isEarningsDateEstimate"))}
    if ne is None and isinstance(row.get("next_earnings"), pd.Timestamp) and pd.notna(row.get("next_earnings")):
        ne = {"date": row["next_earnings"].strftime("%Y-%m-%d"), "when": None, "estimated": True}
    if ne:
        q0 = estimates.get("0q", {})
        ne.update(eps=q0.get("eps"), eps_lo=q0.get("eps_lo"), eps_hi=q0.get("eps_hi"), rev=q0.get("rev"),
                  rev_g=q0.get("rev_g"), eps_g=q0.get("eps_g"),
                  days=(date.fromisoformat(ne["date"]) - date.today()).days,
                  sessions=trading_days_between(date.today(), date.fromisoformat(ne["date"])),
                  implied_move=opts.get("earn_move"), implied_exp=opts.get("earn_exp"))
        reacts = [abs(e["react"]) for e in earnings[-8:] if e.get("react") is not None]
        ne["hist_move"] = f(np.mean(reacts)) if reacts else None

    quote = {
        "price": f(price, 2), "prev": f(info.get("regularMarketPreviousClose"), 2),
        "chg": f(info.get("regularMarketChange"), 2), "chg_pct": f((info.get("regularMarketChangePercent") or 0) / 100),
        "open": f(info.get("regularMarketOpen"), 2), "hi": f(info.get("regularMarketDayHigh"), 2),
        "lo": f(info.get("regularMarketDayLow"), 2), "vol": f(info.get("regularMarketVolume"), 0),
        "pre": f(info.get("preMarketPrice"), 2), "pre_pct": f((info.get("preMarketChangePercent") or 0) / 100) if info.get("preMarketPrice") else None,
        "post": f(info.get("postMarketPrice"), 2), "post_pct": f((info.get("postMarketChangePercent") or 0) / 100) if info.get("postMarketPrice") else None,
        "state": info.get("marketState"), "time": info.get("regularMarketTime"),
        "hi52": f(info.get("fiftyTwoWeekHigh"), 2), "lo52": f(info.get("fiftyTwoWeekLow"), 2), "ath": f(info.get("allTimeHigh"), 2),
    }
    if quote["chg_pct"] is None and len(c) > 1:
        quote["chg_pct"] = f(c.iloc[-1] / c.iloc[-2] - 1)

    doc = {
        "t": ticker, "name": info.get("longName") or row.get("name"), "sector": row.get("sector"), "industry": row.get("industry"),
        "exchange": info.get("fullExchangeName") or info.get("exchange"), "currency": info.get("currency", "USD"),
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "profile": {"summary": (info.get("longBusinessSummary") or "")[:900], "website": info.get("website"),
                    "employees": info.get("fullTimeEmployees")},
        "quote": quote, "stats": stats,
        "px": {"d": [d.strftime("%Y-%m-%d") for d in c.index], "c": _series(c), "o": _series(o), "h": _series(h),
               "l": _series(l), "v": _series(v, 0)},
        "bench": {"spy": _series(spy.reindex(c.index)) if spy is not None else None,
                  "sec": _series(sec.reindex(c.index)) if sec is not None else None,
                  "sec_sym": sec_sym, "sec_name": market["sector_label"].get(sec_sym)},
        "intraday": intraday, "earnings": earnings[-12:], "next_earnings": ne, "quarters": quarters,
        "annual": _annual(extra.get("inc_y"), extra.get("cf_y")), "estimates": estimates, "analysts": analysts,
        "levels": lv, "next_day": nd, "event_stats": ev_stats, "options": opts, "moves": moves,
        "news": [{"title": n["title"], "pub": n.get("publisher"), "link": n.get("link"), "time": n.get("time")} for n in news[:12]],
        "screener": {k: (f(row.get(k)) if isinstance(row.get(k), (int, float, np.floating)) else row.get(k))
                     for k in ("buy_score", "signal", "s_upside", "s_momentum", "s_value", "s_growth", "s_quality",
                               "s_consensus", "pe_vs_sector", "score_rank", "chk_pass", "chk_total")},
    }
    doc["screener"]["chk"] = row.get("chk") if isinstance(row.get("chk"), list) else None
    # Headlines since the last close: what is moving the stock *today*, before the daily bar exists.
    if len(c):
        last_close = pd.Timestamp(c.index[-1].date()).tz_localize("America/New_York") + pd.Timedelta(hours=16)
        fresh = [n for n in news if n.get("time") and pd.Timestamp(n["time"], unit="s", tz="UTC") > last_close]
        live_pct = quote["pre_pct"] if quote.get("state") == "PRE" else quote["chg_pct"] if quote.get("state") == "REGULAR" else quote.get("post_pct")
        doc["since_close"] = {"from": c.index[-1].strftime("%Y-%m-%d"), "state": quote.get("state"), "pct": live_pct,
                              "headlines": [{"title": n["title"], "pub": n.get("publisher"), "link": n.get("link"), "time": n.get("time")} for n in fresh[:6]]}
    doc["catalysts"] = outlook.catalysts(doc, market)
    doc["flags"] = outlook.flags(doc)
    doc["scorecard"] = outlook.scorecard(doc)
    doc["plan"] = outlook.trade_plan(doc)
    return doc


# ----------------------------------------------------------------------------------------------- orchestration
def _intraday(tickers: list[str], refresh: bool) -> dict:
    from .cache import cached

    def go():
        raw = yf.download(tickers + ["SPY"], period="5d", interval="15m", auto_adjust=True, progress=False, threads=True)
        return raw["Close"]
    try:
        px = cached("intraday_15m", 0.5, go, refresh)
    except Exception:
        return {}
    out = {}
    for t in tickers:
        if t not in px:
            continue
        s = px[t].dropna()
        if s.empty:
            continue
        out[t] = {"t": [int(x.timestamp()) for x in s.index], "c": [round(float(x), 2) for x in s.to_numpy()]}
    return out


def build_all(df: pd.DataFrame, ctx: dict, tickers: list[str], market: dict, refresh: bool) -> dict[str, dict]:
    from concurrent.futures import ThreadPoolExecutor

    from . import ai
    from .cache import cached
    from .pipeline import _log, _parallel

    _log(f"Deep dives: options, news, ratings, estimates and statements for {len(tickers)} stocks")
    raw_all = ctx.get("raw", {})
    closes = ctx["ohlcv"]["Close"]

    def sigma(t):  # normal daily volatility (last 60 sessions), used to separate earnings from ordinary days
        if t not in closes:
            return None
        r = np.log(closes[t].dropna()).diff().tail(60)
        return float(r.std()) if len(r) > 20 else None

    def one_extra(t):  # cached per ticker for an hour, so local re-runs and --only builds are quick
        return cached(f"deep_{t}", 1, lambda: fetch_extra(t, ctx["info"].get(t) or {}, raw_all.get(t), sigma(t)), refresh)

    extras = _parallel(one_extra, tickers, 6, "deep")
    extras = {e["ticker"]: e for e in extras if isinstance(e, dict) and "ticker" in e}
    intraday = _intraday(tickers, refresh)
    rows = df.set_index("ticker")

    def one(t: str) -> dict | None:
        try:
            doc = build(t, rows.loc[t], ctx, extras.get(t) or {"ticker": t}, intraday.get(t), market)
        except Exception as e:  # one broken stock must not kill the build
            _log(f"  deep dive failed for {t}: {type(e).__name__}: {e}")
            return None
        prev = ai.previous(t)
        ai.explain_moves(doc, prev)
        ai.brief(doc, prev)
        if doc.get("plan") and doc.get("moves"):  # refresh the "last week" line with AI reasons if we got them
            doc["plan"] = outlook.trade_plan(doc)
        return doc

    if ai.enabled():
        _log("  AI explanations enabled (Perplexity)")
    with ThreadPoolExecutor(max_workers=4) as ex:
        docs = dict(zip(tickers, ex.map(one, tickers)))
    return {t: d for t, d in docs.items() if d}
