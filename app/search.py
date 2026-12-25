from __future__ import annotations

import re
import time
from typing import Dict, List, Tuple
from urllib.parse import urlparse

import httpx

from app.config import get_settings

TAVILY_SEARCH_URL = "https://api.tavily.com/search"

_TRIVIAL_MESSAGES = {
    "hi", "hii", "hlo", "hello", "hey", "yo", "sup", "ok", "okay",
    "thanks", "thank you", "ty", "bye", "good morning", "good evening",
    "good night", "good afternoon", "who are you", "what can you do",
}


# Only search the internet when the question genuinely needs live, recent, or external web facts!
_NEEDS_WEB_RE = re.compile(
    r"\b("
    r"search|google|online|web|internet|website|source|link|citation|"
    r"news|latest|recent|breaking|update|updates|headline|headlines|trending|viral|"
    r"today|tonight|yesterday|tomorrow|right now|currently|current|"
    r"2025|2026|2027|"
    r"weather|mausam|forecast|temperature|rain|"
    r"price|cost|rate|rates|stock|share|sensex|nifty|gold|silver|petrol|diesel|bitcoin|btc|crypto|usd|inr|exchange rate|"
    r"score|match|cricket|ipl|football|fifa|world cup|live score|winner|won|result|results|rank|cutoff|exam date|admit card|"
    r"release date|released|box office|election|minister|president|ceo of|founder of|"
    r"rumor|rumour|fact check|verify|true or false|did you hear|heard that|suna hai|"
    r"aaj ka|aaj ki|taaza|khabar|samachar|bhav|kya rate|kaun jeeta|kab release"
    r")\b",
    flags=re.IGNORECASE,
)


def should_skip_web_search(message: str, has_files: bool = False) -> bool:
    raw = (message or "").strip()
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", raw.lower()).strip()
    if len(cleaned) <= 3:
        return True
    if cleaned in _TRIVIAL_MESSAGES:
        return True
    # Always skip web search unless the user actually asks for live/current/external web info
    if not _NEEDS_WEB_RE.search(cleaned):
        return True
    # If files are attached, still only search when explicitly asked for online/news/verify info
    if has_files and not re.search(
        r"\b(search|google|online|web|internet|latest|news|today|current|price|rumor|rumour|verify|fact check)\b",
        cleaned,
    ):
        return True
    return False


def _domain_label(url: str) -> str:
    try:
        host = urlparse(url).netloc.lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return "web"


def tavily_search(query: str, max_results: int = 5) -> Tuple[str, List[Dict[str, str]]]:
    """Run a fast Tavily web search and return (prompt_context, clickable_sources)."""
    api_key = get_settings().get("TAVILY_API_KEY", "").strip()
    if not api_key:
        return "", []

    t0 = time.perf_counter()
    try:
        with httpx.Client(timeout=7.0) as client:
            r = client.post(
                TAVILY_SEARCH_URL,
                json={
                    "api_key": api_key,
                    "query": query.strip()[:380],
                    "search_depth": "basic",
                    "include_answer": True,
                    "max_results": max_results,
                },
            )
            r.raise_for_status()
            data = r.json()
    except Exception as e:
        print(f"[NEURON] tavily search failed in {time.perf_counter()-t0:.2f}s: {str(e)[:200]}", flush=True)
        return "", []

    lines: List[str] = []
    answer = (data.get("answer") or "").strip()
    if answer:
        lines.append(f"Quick web summary: {answer}")

    sources: List[Dict[str, str]] = []
    results = data.get("results") or []
    for idx, item in enumerate(results, start=1):
        title = (item.get("title") or "").strip()
        url = (item.get("url") or "").strip()
        content = (item.get("content") or "").strip()
        domain = _domain_label(url)
        published = (item.get("published_date") or "").strip()
        date_tag = f" · {published}" if published else ""
        lines.append(f"[Web {idx}] {title} ({domain}{date_tag})\nURL: {url}\n{content[:700]}")
        if url:
            sources.append({"title": domain or title or "Source", "url": url})

    elapsed = time.perf_counter() - t0
    print(f"[NEURON] tavily returned {len(sources)} results in {elapsed:.2f}s", flush=True)
    return "\n\n".join(lines), sources
