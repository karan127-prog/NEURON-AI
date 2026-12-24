from __future__ import annotations

import ipaddress
import re
import socket
from html.parser import HTMLParser
from typing import Dict, List, Tuple
from urllib.parse import quote, urlparse

import httpx

URL_PATTERN = re.compile(r"https?://[^\s<>\"')]+", re.IGNORECASE)
MAX_FETCH_BYTES = 800_000
MAX_CONTEXT_CHARS = 7_500


class _CleanTextExtractor(HTMLParser):
    SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "aside"}

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._in_title = False
        self.title_parts: List[str] = []
        self.text_parts: List[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS:
            self._skip_depth += 1
        if t == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self.SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        if t == "title":
            self._in_title = False
        if t in {"p", "div", "br", "li", "h1", "h2", "h3", "tr"} and self._skip_depth == 0:
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        cleaned = data.strip()
        if not cleaned:
            return
        if self._in_title:
            self.title_parts.append(cleaned)
        else:
            self.text_parts.append(cleaned + " ")


def _is_safe_public_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            return False
        host = (parsed.hostname or "").strip().lower()
        if not host or host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}:
            return False
        # Resolve DNS and block private/loopback/link-local/reserved IPs (SSRF protection)
        infos = socket.getaddrinfo(host, None)
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
        return True
    except Exception:
        return False


def _is_youtube_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}


def extract_urls(text: str, limit: int = 2) -> List[str]:
    found = URL_PATTERN.findall(text or "")
    out: List[str] = []
    for u in found:
        clean = u.rstrip(".,;:!?")
        if clean not in out:
            out.append(clean)
        if len(out) >= limit:
            break
    return out


def fetch_url_context(urls: List[str]) -> Tuple[str, List[Dict[str, str]]]:
    """Safely fetch webpage text or YouTube oEmbed metadata for summarization."""
    if not urls:
        return "", []

    blocks: List[str] = []
    sources: List[Dict[str, str]] = []
    headers = {"User-Agent": "Mozilla/5.0 (compatible; NEURON-AI/2.0)"}

    with httpx.Client(timeout=8.0, follow_redirects=True, max_redirects=4, headers=headers) as client:
        for url in urls[:2]:
            if not _is_safe_public_url(url):
                continue
            try:
                if _is_youtube_url(url):
                    oembed_url = f"https://www.youtube.com/oembed?url={quote(url, safe='')}&format=json"
                    r = client.get(oembed_url)
                    if r.status_code == 200:
                        meta = r.json()
                        title = meta.get("title", "YouTube Video")
                        author = meta.get("author_name", "Unknown channel")
                        blocks.append(
                            f"[YouTube Video]\nTitle: {title}\nChannel: {author}\nURL: {url}\n"
                            "(Note: Only public title/channel metadata was fetched; no full video transcript API is attached.)"
                        )
                        sources.append({"title": f"YouTube: {title[:32]}", "url": url})
                        continue

                r = client.get(url)
                if r.status_code >= 400:
                    continue
                ctype = (r.headers.get("content-type") or "").lower()
                if "text/html" not in ctype and "text/plain" not in ctype:
                    continue

                raw_text = r.content[:MAX_FETCH_BYTES].decode("utf-8", errors="replace")
                if "text/plain" in ctype:
                    title = urlparse(url).netloc
                    body = raw_text[:MAX_CONTEXT_CHARS]
                else:
                    parser = _CleanTextExtractor()
                    parser.feed(raw_text)
                    title = " ".join(parser.title_parts).strip() or urlparse(url).netloc
                    body = re.sub(r"\n{3,}", "\n\n", "".join(parser.text_parts)).strip()[:MAX_CONTEXT_CHARS]

                if body:
                    blocks.append(f"[Web Page: {title}]\nURL: {url}\n{body}")
                    sources.append({"title": title[:34], "url": url})
                    print(f"[NEURON] fetched URL {urlparse(url).netloc} ({len(body)} chars)", flush=True)
            except Exception as e:
                print(f"[NEURON] URL fetch skipped ({url[:60]}): {str(e)[:120]}", flush=True)

    return "\n\n---\n\n".join(blocks), sources
