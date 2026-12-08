"""Scheduled market-moving events: Fed decisions, inflation and jobs data, options expiry, market holidays.

Sources (checked 2026-12-08): federalreserve.gov FOMC calendar, bls.gov CPI / PPI / Employment Situation
schedules and archives, bea.gov release schedule. Past dates are kept so we can measure how each stock has
reacted to the same kind of event before. Update the lists once a year (the Fed and BLS publish them ahead).
"""
from __future__ import annotations

from datetime import date, timedelta

# FOMC rate decisions (the second day of each meeting, statement at 2:00pm ET). 2027 dates are tentative.
FOMC = [
    "2024-01-31", "2024-03-20", "2024-05-01", "2024-06-12", "2024-07-31", "2024-09-18", "2024-11-07", "2024-12-18",
    "2025-01-29", "2025-03-19", "2025-05-07", "2025-06-18", "2025-07-30", "2025-09-17", "2025-10-29", "2025-12-10",
    "2026-01-28", "2026-03-18", "2026-04-29", "2026-06-17", "2026-07-29", "2026-09-16", "2026-10-28", "2026-12-09",
    "2027-01-27", "2027-03-17", "2027-04-28", "2027-06-09", "2027-07-28", "2027-09-15", "2027-10-27", "2027-11-17",
]
# Meetings with a new dot plot / Summary of Economic Projections (bigger moves, on average).
FOMC_SEP = {"2024-03-20", "2024-06-12", "2024-09-18", "2024-12-18", "2025-03-19", "2025-06-18", "2025-09-17",
            "2025-12-10", "2026-03-18", "2026-06-17", "2026-09-16", "2026-12-09"}

# Consumer Price Index releases (8:30am ET).
CPI = [
    "2025-02-12", "2025-03-12", "2025-04-10", "2025-05-13", "2025-06-11", "2025-07-15", "2025-08-12", "2025-09-11",
    "2025-10-24", "2025-12-18", "2026-01-13", "2026-02-13", "2026-03-11", "2026-04-10", "2026-05-12", "2026-06-10",
    "2026-07-14", "2026-08-12", "2026-09-11", "2026-10-14", "2026-11-10", "2026-12-10",
    "2027-01-13", "2027-02-11", "2027-03-10", "2027-04-13", "2027-05-12", "2027-06-10", "2027-07-14", "2027-08-11",
    "2027-09-14", "2027-10-14", "2027-11-10", "2027-12-10",
]

# Employment Situation ("jobs report", 8:30am ET).
JOBS = [
    "2025-02-07", "2025-03-07", "2025-04-04", "2025-05-02", "2025-06-06", "2025-07-03", "2025-08-01", "2025-09-05",
    "2025-11-20", "2025-12-16", "2026-01-09", "2026-02-11", "2026-03-06", "2026-04-03", "2026-05-08", "2026-06-05",
    "2026-07-02", "2026-08-07", "2026-09-04", "2026-10-02", "2026-11-06", "2026-12-04",
    "2027-01-08", "2027-02-05", "2027-03-05", "2027-04-02", "2027-05-07", "2027-06-04", "2027-07-02", "2027-08-06",
    "2027-09-03", "2027-10-08", "2027-11-05", "2027-12-03",
]

# Producer Price Index (8:30am ET). Forward-looking only.
PPI = [
    "2026-12-15", "2027-01-14", "2027-02-12", "2027-03-12", "2027-04-14", "2027-05-13", "2027-06-11", "2027-07-15",
    "2027-08-10", "2027-09-10", "2027-10-15", "2027-11-12", "2027-12-15",
]

# PCE inflation (Personal Income and Outlays) and GDP from the BEA. Only dates the BEA has published.
PCE = ["2026-12-23"]
GDP = ["2026-12-23"]

# NYSE full-day closures.
HOLIDAYS = {
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07",
    "2026-11-26", "2026-12-25", "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18",
    "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
}

KIND_INFO = {
    # kind: (title, why it matters, impact)
    "fomc": ("Fed rate decision", "Statement at 2:00pm ET, press conference at 2:30pm. Rate path drives valuations, "
             "especially for high-multiple growth stocks.", "high"),
    "cpi": ("CPI inflation report", "8:30am ET. A hot print pushes yields up and hits growth stocks; a cool print helps.", "high"),
    "jobs": ("Jobs report", "8:30am ET. Payrolls and unemployment shape rate-cut expectations.", "high"),
    "ppi": ("PPI producer prices", "8:30am ET. Early read on inflation in the pipeline.", "medium"),
    "pce": ("PCE inflation", "8:30am ET. The Fed's preferred inflation gauge.", "medium"),
    "gdp": ("GDP estimate", "8:30am ET. Growth backdrop for earnings.", "medium"),
    "opex": ("Monthly options expiry", "Large option positions expire; prices can pin to big strikes, then move freely after.", "low"),
    "quad": ("Quarterly 'quad witching' expiry", "Stock, index options and futures all expire; volume spikes and index "
             "rebalances happen at the close.", "medium"),
    "holiday": ("Market closed", "NYSE and Nasdaq closed.", "low"),
}


def _d(s: str) -> date:
    return date.fromisoformat(s)


def third_friday(year: int, month: int) -> date:
    d = date(year, month, 15)
    return d + timedelta(days=(4 - d.weekday()) % 7)


def opex_dates(start: date, end: date) -> list[tuple[date, str]]:
    out, y, m = [], start.year, start.month
    while date(y, m, 1) <= end:
        f = third_friday(y, m)
        if f.isoformat() in HOLIDAYS:
            f -= timedelta(days=1)
        if start <= f <= end:
            out.append((f, "quad" if m in (3, 6, 9, 12) else "opex"))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def macro_events(start: date, end: date) -> list[dict]:
    """All scheduled macro events between start and end (inclusive), sorted by date."""
    ev: list[dict] = []
    for kind, dates in (("fomc", FOMC), ("cpi", CPI), ("jobs", JOBS), ("ppi", PPI), ("pce", PCE), ("gdp", GDP)):
        for s in dates:
            d = _d(s)
            if start <= d <= end:
                title, why, impact = KIND_INFO[kind]
                if kind == "fomc" and s in FOMC_SEP:
                    title += " + projections"
                ev.append({"date": s, "kind": kind, "title": title, "detail": why, "impact": impact})
    for d, kind in opex_dates(start, end):
        title, why, impact = KIND_INFO[kind]
        ev.append({"date": d.isoformat(), "kind": kind, "title": title, "detail": why, "impact": impact})
    for s in HOLIDAYS:
        d = _d(s)
        if start <= d <= end:
            title, why, impact = KIND_INFO["holiday"]
            ev.append({"date": s, "kind": "holiday", "title": title, "detail": why, "impact": impact})
    return sorted(ev, key=lambda e: e["date"])


def past_dates(kind: str) -> list[str]:
    return {"fomc": FOMC, "cpi": CPI, "jobs": JOBS}.get(kind, [])


def trading_days_between(a: date, b: date) -> int:
    """Trading sessions after `a` up to and including `b` (weekends and NYSE holidays skipped)."""
    n, d = 0, a
    while d < b:
        d += timedelta(days=1)
        if d.weekday() < 5 and d.isoformat() not in HOLIDAYS:
            n += 1
    return n
