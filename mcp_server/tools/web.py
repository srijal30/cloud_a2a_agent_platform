"""web_search (DuckDuckGo HTML results page, no key) and web_fetch.

Swapping the search backend only touches this file.
"""

import asyncio
import ipaddress
import socket
from html.parser import HTMLParser
from urllib.parse import parse_qs, urljoin, urlparse

import httpx

USER_AGENT = "Mozilla/5.0 (compatible; agent-platform-mvp/0.1)"
TIMEOUT = httpx.Timeout(15.0)
MAX_REDIRECTS = 5
MAX_FETCH_CHARS = 3500  # the loop cuts tool results at 4000; leave room for the JSON wrapper
MAX_BYTES = 2_000_000

_SKIP_TAGS = {"script", "style", "noscript", "svg", "head", "template"}
_BLOCK_TAGS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article"}


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.title = ""
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        elif tag in _SKIP_TAGS:
            self._skip += 1
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag in _SKIP_TAGS and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> tuple[str, str]:
    """Returns (title, text) with whitespace collapsed."""
    p = _TextExtractor()
    p.feed(html)
    lines = (" ".join(line.split()) for line in "".join(p.parts).splitlines())
    return " ".join(p.title.split()), "\n".join(line for line in lines if line)


def check_public_url(url: str) -> None:
    """Reject non-http(s) URLs and hosts that resolve to private, loopback or link-local addresses
    (e.g. the cloud metadata server), so a prompt-injected agent can't reach internal services."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("only http and https URLs are allowed")
    try:
        infos = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror as e:
        raise ValueError(f"cannot resolve host {parsed.hostname}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ValueError(f"refusing to fetch non-public address {ip}")


async def web_fetch(url: str) -> dict:
    """Fetch a web page and return its title and readable text (trimmed)."""
    async with httpx.AsyncClient(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT},
                                 follow_redirects=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            await asyncio.to_thread(check_public_url, url)  # checked again on every redirect hop
            resp = await client.get(url)
            if resp.is_redirect:
                url = urljoin(url, resp.headers["location"])
                continue
            break
        else:
            raise ValueError("too many redirects")
    resp.raise_for_status()
    body = resp.text[:MAX_BYTES]
    if "html" in resp.headers.get("content-type", ""):
        title, text = html_to_text(body)
    else:
        title, text = "", body
    if len(text) > MAX_FETCH_CHARS:
        text = text[:MAX_FETCH_CHARS] + " ...[trimmed]"
    return {"url": url, "title": title, "text": text}


class _DdgParser(HTMLParser):
    """Pulls results out of html.duckduckgo.com: <a class="result__a"> and <a class="result__snippet">."""

    def __init__(self):
        super().__init__()
        self.results: list[dict] = []
        self._field: str | None = None

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if "result__a" in classes:
            self.results.append({"title": "", "url": _unwrap_ddg_url(a.get("href", "")), "snippet": ""})
            self._field = "title"
        elif "result__snippet" in classes and self.results:
            self._field = "snippet"

    def handle_endtag(self, tag):
        if tag == "a":
            self._field = None

    def handle_data(self, data):
        if self._field:
            self.results[-1][self._field] += data


def _unwrap_ddg_url(href: str) -> str:
    """DuckDuckGo links go through //duckduckgo.com/l/?uddg=<real url>."""
    parsed = urlparse(href if "//" in href else "https:" + href)
    if parsed.hostname and parsed.hostname.endswith("duckduckgo.com"):
        return parse_qs(parsed.query).get("uddg", [""])[0]
    return href


def parse_ddg_results(html: str, max_results: int) -> list[dict]:
    p = _DdgParser()
    p.feed(html)
    out = []
    for r in p.results:
        if not r["url"].startswith("http"):  # ads and internal links unwrap to nothing
            continue
        out.append({"title": " ".join(r["title"].split()), "url": r["url"],
                    "snippet": " ".join(r["snippet"].split())})
        if len(out) >= max_results:
            break
    return out


async def web_search(query: str, max_results: int = 5) -> list[dict]:
    """Search the web. Returns a list of {title, url, snippet}."""
    max_results = max(1, min(max_results, 10))
    async with httpx.AsyncClient(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT}) as client:
        resp = await client.post("https://html.duckduckgo.com/html/", data={"q": query})
    resp.raise_for_status()
    results = parse_ddg_results(resp.text, max_results)
    if not results and "anomaly" in resp.text.lower():
        raise RuntimeError("DuckDuckGo blocked the request (rate limit or bot check); try again later")
    return results
