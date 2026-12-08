"""Optional AI layer (Perplexity, web-connected): one-line explanations of big moves and a daily brief.

Needs PERPLEXITY_API_KEY. Without it the pages still have rule-based reasons for every move.
Cost control: an explanation of a past day never changes, so each one is generated once and then copied
forward from the previous build (the live site, or the last local build). The brief is regenerated once a day.
"""
from __future__ import annotations

import json
import re
import threading
from datetime import date, datetime, timedelta, timezone

import requests

from .config import AI_MAX_NEW_EXPLANATIONS, OUTPUT_DIR, PERPLEXITY_API_KEY, SITE_URL

API = "https://api.perplexity.ai/chat/completions"
MOVE_MODEL = "sonar"
BRIEF_MODEL = "sonar-pro"
PER_STOCK = 8          # new explanations per stock per build (newest big moves first)

_lock = threading.Lock()
_budget = {"left": AI_MAX_NEW_EXPLANATIONS}


def enabled() -> bool:
    return bool(PERPLEXITY_API_KEY)


def _take() -> bool:
    with _lock:
        if _budget["left"] <= 0:
            return False
        _budget["left"] -= 1
        return True


def _parse_js(text: str) -> dict | None:
    m = re.search(r"=\s*(\{.*\})\s*;?\s*$", text.strip(), re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except ValueError:
        return None


def previous(ticker: str) -> dict:
    """The page this ticker had in the previous build: local file first, then the live site."""
    local = OUTPUT_DIR / "site" / "data" / "stocks" / f"{ticker}.js"
    if local.exists():
        doc = _parse_js(local.read_text(encoding="utf-8"))
        if doc:
            return doc
    if SITE_URL:
        try:
            r = requests.get(f"{SITE_URL}/data/stocks/{ticker}.js", timeout=15)
            if r.status_code == 200:
                return _parse_js(r.text) or {}
        except requests.RequestException:
            pass
    return {}


def _ask(model: str, system: str, user: str, after: date | None = None, before: date | None = None,
         max_tokens: int = 300) -> tuple[str | None, list[dict]]:
    body = {"model": model, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if after:
        body["search_after_date_filter"] = f"{after.month}/{after.day}/{after.year}"
    if before:
        body["search_before_date_filter"] = f"{before.month}/{before.day}/{before.year}"
    for attempt in range(2):
        try:
            r = requests.post(API, headers={"Authorization": f"Bearer {PERPLEXITY_API_KEY}", "Content-Type": "application/json"},
                              json=body, timeout=60)
            if r.status_code == 400 and attempt == 0:  # date filters not accepted -> retry without them
                body.pop("search_after_date_filter", None)
                body.pop("search_before_date_filter", None)
                continue
            r.raise_for_status()
            j = r.json()
            text = j["choices"][0]["message"]["content"].strip()
            text = re.sub(r"\[\d+\]", "", text).strip()   # drop inline citation markers
            cites = [{"title": s.get("title"), "url": s.get("url")} for s in (j.get("search_results") or [])][:3]
            if not cites:
                cites = [{"title": None, "url": u} for u in (j.get("citations") or [])][:3]
            return text, cites
        except (requests.RequestException, KeyError, IndexError, ValueError):
            if attempt:
                return None, []
    return None, []


SYSTEM_MOVE = ("You are a markets reporter. Explain a single day's stock move in one or two plain sentences, at most 45 "
               "words. Name the concrete driver (earnings and guidance, analyst action, product or deal news, regulation, "
               "lawsuit, macro data, sector rotation). No hedging boilerplate, no advice, no markdown.")


def explain_moves(doc: dict, prev: dict) -> None:
    """Adds 'ai' and 'ai_cites' to big moves in doc['moves'] (reusing the previous build where possible)."""
    old = {m["d"]: m for m in prev.get("moves") or [] if m.get("ai")}
    for m in doc.get("moves") or []:
        if m["d"] in old:
            m["ai"], m["ai_cites"] = old[m["d"]]["ai"], old[m["d"]].get("ai_cites") or []
    if not enabled():
        return
    todo = [m for m in reversed(doc.get("moves") or []) if m.get("big") and not m.get("ai")][:PER_STOCK]
    for m in todo:
        if not _take():
            return
        d = date.fromisoformat(m["d"])
        spy = f" The S&P 500 moved {m['spy'] * 100:+.1f}% that day." if m.get("spy") is not None else ""
        known = f" Known context: {m['reason']}." if m.get("reason") else ""
        q = (f"Why did {doc['name']} ({doc['t']}) stock move {m['pct'] * 100:+.1f}% on {d:%A, %B} {d.day}, {d.year}?{spy}{known}")
        text, cites = _ask(MOVE_MODEL, SYSTEM_MOVE, q, after=d - timedelta(days=2), before=d + timedelta(days=2))
        if text:
            m["ai"], m["ai_cites"] = text, cites


SYSTEM_BRIEF = ("You are an equity analyst writing for a long-term investor deciding whether to buy now or wait for a lower "
                "price. Be concrete and current, use numbers, no markdown headings, no disclaimers.")


def brief(doc: dict, prev: dict) -> None:
    """A short 'what's going on' note, refreshed once per day."""
    today = datetime.now(timezone.utc).date().isoformat()
    pb = prev.get("brief") or {}
    if pb.get("date") == today:
        doc["brief"] = pb
        return
    if not enabled() or not _take():
        if pb:
            doc["brief"] = pb
        return
    p = doc.get("plan") or {}
    cats = ", ".join(f"{c['title']} {c['when']}" for c in (doc.get("catalysts") or [])[:5])
    q = (f"Write 4 short bullet points (each under 30 words) on {doc['name']} ({doc['t']}) as of {today}: "
         f"(1) what drove the stock over the past week, (2) the latest earnings and guidance in one line, "
         f"(3) the main upcoming catalysts ({cats}), (4) the biggest risk right now. "
         f"The price is ${doc['quote']['price']}, {p.get('last_week', {}).get('text', '')}")
    text, cites = _ask(BRIEF_MODEL, SYSTEM_BRIEF, q, after=date.today() - timedelta(days=10), max_tokens=500)
    if text:
        doc["brief"] = {"date": today, "text": text, "cites": cites, "model": BRIEF_MODEL}
    elif pb:
        doc["brief"] = pb
