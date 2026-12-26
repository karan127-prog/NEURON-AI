from __future__ import annotations

import html as html_mod
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Tuple
from urllib.parse import quote, quote_plus, urlparse

import httpx

from app.config import get_settings

TAVILY_SEARCH_URL = "https://api.tavily.com/search"
GOOGLE_NEWS_RSS_URL = "https://news.google.com/rss/search"
GOOGLE_NEWS_TOP_RSS_URL = "https://news.google.com/rss"
WIKIPEDIA_API_URL = "https://en.wikipedia.org/w/api.php"

_USER_AGENT = "NEURON-AI/3.8 (https://neuron-ai-5c2w.onrender.com)"
_IST = timezone(timedelta(hours=5, minutes=30))

_TRIVIAL_MESSAGES = {
    "hi", "hii", "hlo", "hello", "hey", "yo", "sup", "ok", "okay",
    "thanks", "thank you", "ty", "bye", "good morning", "good evening",
    "good night", "good afternoon", "who are you", "what can you do",
}

# Trigger live web/news search whenever the user asks about current/recent/real-world facts!
_NEEDS_WEB_RE = re.compile(
    r"\b("
    r"search|google|online|web|internet|website|source|link|citation|"
    r"news|latest|recent|recently|breaking|update|updates|headline|headlines|trending|viral|nowadays|"
    r"today|tonight|yesterday|tomorrow|right now|currently|current|this month|this week|this year|last month|last week|"
    r"happened|happen|happening|event|events|incident|incidents|"
    r"2025|2026|2027|2028|"
    r"cyber\s*attack|cyberattack|cyber|attack|attacks|hack|hacked|hacking|data\s*breach|breach|ransomware|malware|outage|down|"
    r"war|conflict|earthquake|flood|cyclone|storm|crash|explosion|disaster|scam|fraud|arrested|banned|ban|law|bill|policy|"
    r"launch|launched|release|released|release date|announced|announcement|award|oscar|nobel|died|passed away|killed|"
    r"weather|mausam|forecast|temperature|rain|"
    r"price|cost|rate|rates|stock|share|sensex|nifty|gold|silver|petrol|diesel|bitcoin|btc|crypto|usd|inr|exchange rate|"
    r"score|match|cricket|ipl|football|fifa|world cup|live score|winner|won|result|results|rank|cutoff|exam date|admit card|"
    r"box office|election|elections|minister|prime minister|president|ceo of|founder of|who is|who won|what happened|"
    r"rumor|rumour|fact check|verify|true or false|did you hear|heard that|suna hai|"
    r"aaj|aaj ka|aaj ki|taaza|khabar|samachar|bhav|kya rate|kaun jeeta|kab release|"
    r"iss mahine|is mahine|iss hafte|is hafte|iss saal|is saal|pichle mahine|pichle hafte|haal hi|abhi|kya hua|hua hai"
    r")\b",
    flags=re.IGNORECASE,
)

_NEWS_RE = re.compile(
    r"\b("
    r"news|latest|recent|recently|breaking|headline|headlines|trending|viral|"
    r"today|yesterday|this month|this week|last month|last week|happened|happen|happening|incident|events|"
    r"attack|attacks|cyber|breach|hack|hacked|ransomware|outage|war|conflict|earthquake|flood|cyclone|crash|"
    r"scam|fraud|arrested|ban|banned|launched|announced|died|passed away|killed|election|policy|"
    r"iss mahine|is mahine|iss hafte|is hafte|pichle mahine|haal hi|kya hua|taaza|khabar|samachar"
    r")\b",
    flags=re.IGNORECASE,
)

_THIS_MONTH_RE = re.compile(r"\b(this month|iss mahine|is mahine)\b", flags=re.IGNORECASE)
_THIS_WEEK_RE = re.compile(r"\b(this week|iss hafte|is hafte|last 7 days|past week)\b", flags=re.IGNORECASE)
_TODAY_RE = re.compile(r"\b(today|tonight|aaj|aaj ka|aaj ki|right now)\b", flags=re.IGNORECASE)
_GENERIC_TOP_NEWS_RE = re.compile(
    r"^(?:(?:today(?:'s)?|latest|breaking|aaj ki|taaza|top|world|india)\s+){0,3}(?:news|headlines|khabar|samachar|updates?)$",
    flags=re.IGNORECASE,
)


def should_skip_web_search(message: str, has_files: bool = False) -> bool:
    raw = (message or "").strip()
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", raw.lower()).strip()
    if len(cleaned) <= 3:
        return True
    if cleaned in _TRIVIAL_MESSAGES:
        return True
    if not _NEEDS_WEB_RE.search(cleaned):
        return True
    if has_files and not re.search(
        r"\b(search|google|online|web|internet|latest|news|today|current|price|rumor|rumour|verify|fact check|this month|this week|recent)\b",
        cleaned,
    ):
        return True
    return False


def is_news_query(message: str) -> bool:
    return bool(_NEWS_RE.search(message or ""))


def _enrich_query_with_date(query: str) -> Tuple[str, str]:
    """Expand relative time phrases ('this month', 'today') into explicit IST date terms.
    Returns (enriched_query, google_news_when_filter).
    """
    now = datetime.now(_IST)
    q = re.sub(r"\s+", " ", (query or "").strip())
    when_filter = ""
    if _TODAY_RE.search(q):
        when_filter = "when:2d"
        date_tag = now.strftime("%d %B %Y")
        if str(now.year) not in q:
            q = f"{q} {date_tag}"
    elif _THIS_WEEK_RE.search(q):
        when_filter = "when:7d"
        date_tag = now.strftime("%B %Y")
        if str(now.year) not in q:
            q = f"{q} {date_tag}"
    elif _THIS_MONTH_RE.search(q):
        when_filter = "when:30d"
        month_tag = now.strftime("%B %Y")
        if str(now.year) not in q:
            q = f"{q} {month_tag}"
    elif is_news_query(q) and not re.search(r"\b20\d{2}\b", q):
        when_filter = "when:30d"
        q = f"{q} {now.strftime('%Y')}"
    return q[:300], when_filter


def _domain_label(url: str) -> str:
    try:
        host = urlparse(url).netloc.lower()
        return host[4:] if host.startswith("www.") else host
    except Exception:
        return "web"


def _strip_tags(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", raw or "")
    txt = html_mod.unescape(txt)
    return re.sub(r"\s+", " ", txt).strip()


def tavily_search(query: str, max_results: int = 5) -> Tuple[str, List[Dict[str, str]]]:
    """Run a fast Tavily web/news search and return (prompt_context, clickable_sources)."""
    api_key = get_settings().get("TAVILY_API_KEY", "").strip()
    if not api_key:
        return "", []

    enriched_q, when_filter = _enrich_query_with_date(query)
    news_mode = is_news_query(query)
    payload: Dict[str, object] = {
        "api_key": api_key,
        "query": enriched_q[:380],
        "search_depth": "basic",
        "include_answer": True,
        "max_results": max_results,
    }
    if news_mode:
        payload["topic"] = "news"
        if when_filter == "when:2d":
            payload["days"] = 3
        elif when_filter == "when:7d":
            payload["days"] = 7
        else:
            payload["days"] = 31

    t0 = time.perf_counter()
    try:
        with httpx.Client(timeout=7.0) as client:
            r = client.post(TAVILY_SEARCH_URL, json=payload)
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
    for idx, item in enumerate(data.get("results") or [], start=1):
        title = (item.get("title") or "").strip()
        url = (item.get("url") or "").strip()
        content = (item.get("content") or "").strip()
        domain = _domain_label(url)
        published = (item.get("published_date") or "").strip()
        date_tag = f" · {published}" if published else ""
        lines.append(f"[Web {idx}] {title} ({domain}{date_tag})\nURL: {url}\n{content[:700]}")
        if url:
            sources.append({"title": domain or title or "Source", "url": url})

    print(f"[NEURON] tavily returned {len(sources)} results in {time.perf_counter()-t0:.2f}s", flush=True)
    return "\n\n".join(lines), sources


def google_news_rss_search(query: str, max_results: int = 6) -> Tuple[str, List[Dict[str, str]]]:
    """FREE zero-key live news search via Google News RSS (real titles, dates, publishers)."""
    raw_q = re.sub(r"\s+", " ", (query or "").strip())
    is_top = bool(_GENERIC_TOP_NEWS_RE.match(raw_q))
    if is_top:
        gl = "US" if "world" in raw_q.lower() else "IN"
        ceid = "US:en" if gl == "US" else "IN:en"
        url = f"{GOOGLE_NEWS_TOP_RSS_URL}?hl=en-{gl}&gl={gl}&ceid={ceid}"
    else:
        enriched_q, when_filter = _enrich_query_with_date(raw_q)
        q_rss = f"{enriched_q} {when_filter}".strip() if when_filter else enriched_q
        url = f"{GOOGLE_NEWS_RSS_URL}?q={quote_plus(q_rss)}&hl=en-IN&gl=IN&ceid=IN:en"

    t0 = time.perf_counter()
    try:
        with httpx.Client(
            timeout=6.0,
            follow_redirects=True,
            headers={"User-Agent": _USER_AGENT},
        ) as client:
            r = client.get(url)
            r.raise_for_status()
            root = ET.fromstring(r.content)
    except Exception as e:
        print(f"[NEURON] google news rss failed in {time.perf_counter()-t0:.2f}s: {str(e)[:180]}", flush=True)
        return "", []

    lines: List[str] = []
    sources: List[Dict[str, str]] = []
    seen_titles = set()
    for item in root.findall(".//item"):
        if len(sources) >= max_results:
            break
        title = _strip_tags(item.findtext("title") or "")
        link = (item.findtext("link") or "").strip()
        pub_date = _strip_tags(item.findtext("pubDate") or "")
        desc = _strip_tags(item.findtext("description") or "")
        src_el = item.find("source")
        src_name = _strip_tags(src_el.text if src_el is not None and src_el.text else "") or _domain_label(link)
        norm_t = title.lower()
        if not title or norm_t in seen_titles:
            continue
        seen_titles.add(norm_t)
        idx = len(sources) + 1
        date_tag = f" · {pub_date}" if pub_date else ""
        snippet = desc[:380] if desc else title
        lines.append(f"[News {idx}] {title} ({src_name}{date_tag})\nURL: {link}\n{snippet}")
        if link:
            sources.append({"title": src_name[:32] or "News", "url": link})

    print(f"[NEURON] google news rss returned {len(sources)} items in {time.perf_counter()-t0:.2f}s", flush=True)
    return "\n\n".join(lines), sources


def wikipedia_search(query: str, max_results: int = 3) -> Tuple[str, List[Dict[str, str]]]:
    """FREE zero-key encyclopedic fact search via Wikipedia public API."""
    q = re.sub(r"\s+", " ", (query or "").strip())[:160]
    if not q:
        return "", []
    t0 = time.perf_counter()
    try:
        with httpx.Client(
            timeout=5.0,
            follow_redirects=True,
            headers={"User-Agent": _USER_AGENT},
        ) as client:
            r = client.get(
                WIKIPEDIA_API_URL,
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": q,
                    "format": "json",
                    "srlimit": max_results,
                },
            )
            r.raise_for_status()
            items = r.json().get("query", {}).get("search", []) or []
    except Exception as e:
        print(f"[NEURON] wikipedia api failed in {time.perf_counter()-t0:.2f}s: {str(e)[:160]}", flush=True)
        return "", []

    lines: List[str] = []
    sources: List[Dict[str, str]] = []
    for idx, item in enumerate(items[:max_results], start=1):
        title = _strip_tags(item.get("title") or "")
        snip = _strip_tags(item.get("snippet") or "")
        if not title:
            continue
        url = f"https://en.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"
        lines.append(f"[Wiki {idx}] {title} (wikipedia.org)\nURL: {url}\n{snip[:420]}")
        sources.append({"title": f"Wikipedia: {title[:22]}", "url": url})

    print(f"[NEURON] wikipedia api returned {len(sources)} results in {time.perf_counter()-t0:.2f}s", flush=True)
    return "\n\n".join(lines), sources


def _dedupe_sources(sources: List[Dict[str, str]], limit: int = 7) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    seen = set()
    for s in sources:
        u = (s.get("url") or "").strip()
        if not u or u in seen:
            continue
        seen.add(u)
        out.append(s)
        if len(out) >= limit:
            break
    return out


def smart_live_search(query: str, max_results: int = 6) -> Tuple[str, List[Dict[str, str]]]:
    """Unified real-time search: Tavily (if configured) -> FREE Google News RSS + Wikipedia API."""
    q = (query or "").strip()
    if not q:
        return "", []

    # 1. Try Tavily first when API key is configured
    if get_settings().get("TAVILY_API_KEY", "").strip():
        ctx, srcs = tavily_search(q, max_results=max_results)
        if ctx:
            return ctx, _dedupe_sources(srcs)

    # 2. Zero-key live sources: Google News RSS (fresh real-world news & prices/updates) + Wikipedia API (facts/entities)
    ctx_parts: List[str] = []
    all_sources: List[Dict[str, str]] = []

    n_ctx, n_srcs = google_news_rss_search(q, max_results=max_results)
    if n_ctx:
        ctx_parts.append("RECENT LIVE NEWS & REPORTS:\n" + n_ctx)
        all_sources.extend(n_srcs)

    if not is_news_query(q) or len(n_srcs) < 3:
        w_ctx, w_srcs = wikipedia_search(q, max_results=2)
        if w_ctx:
            ctx_parts.append("REFERENCE FACTS (Wikipedia):\n" + w_ctx)
            all_sources.extend(w_srcs)

    return "\n\n".join(ctx_parts).strip(), _dedupe_sources(all_sources)
