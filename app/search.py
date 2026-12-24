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


def should_skip_web_search(message: str, has_files: bool = False) -> bool:
    cleaned = re.sub(r"[^a-z0-9\s]+", "", (message or "").lower()).strip()
    if len(cleaned) <= 2:
        return True
    if cleaned in _TRIVIAL_MESSAGES:
        return True
    # When asking about an attached image/file, skip web search unless user asks for online info
    if has_files:
        wants_web = bool(
            re.search(
                r"\b(search|google|online|web|internet|latest|news|today|current|price|rumor|rumour|verify online|fact check)\b",
                cleaned,
            )
        )
        if not wants_web:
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
