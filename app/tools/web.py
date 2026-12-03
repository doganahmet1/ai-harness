"""Web araçları: arama (SearXNG veya DuckDuckGo HTML) ve sayfa okuma."""
from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import httpx

from ..config import settings
from .base import Tool

UA = "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
BLOCKED_HOSTS = ("localhost", "127.", "10.", "192.168.", "172.16.", "0.0.0.0", "169.254.", "[::1]")


def _is_public_url(url: str) -> bool:
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    host = p.hostname.lower()
    return not any(host == b.rstrip(".") or host.startswith(b) for b in BLOCKED_HOSTS)


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form", "iframe"}
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article", "pre"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip_depth = 0
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip_depth += 1
        elif tag == "title":
            self._in_title = True
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip_depth:
            self.skip_depth -= 1
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.skip_depth:
            self.parts.append(data)

    def text(self) -> str:
        raw = "".join(self.parts)
        raw = re.sub(r"[ \t\r\f\v]+", " ", raw)
        raw = re.sub(r"\n\s*\n+", "\n\n", raw)
        return raw.strip()


def html_to_text(page: str) -> tuple[str, str]:
    p = _TextExtractor()
    p.feed(page)
    return p.title.strip(), p.text()


def _parse_ddg(page: str, limit: int) -> list[dict[str, str]]:
    results = []
    for m in re.finditer(
        r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>(.*?)(?=<a[^>]+class="result__a"|$)',
        page, re.DOTALL,
    ):
        href, title_html, rest = m.groups()
        if "uddg=" in href:
            href = unquote(parse_qs(urlparse(html.unescape(href)).query).get("uddg", [href])[0])
        snip = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', rest, re.DOTALL)
        clean = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s)).strip()
        results.append({"title": clean(title_html), "url": href, "snippet": clean(snip.group(1)) if snip else ""})
        if len(results) >= limit:
            break
    return results


async def web_search(query: str, max_results: int = 5) -> str:
    max_results = max(1, min(int(max_results), 10))
    async with httpx.AsyncClient(timeout=settings.http_timeout, headers={"User-Agent": UA}, follow_redirects=True) as c:
        if settings.searxng_url:
            r = await c.get(f"{settings.searxng_url.rstrip('/')}/search", params={"q": query, "format": "json"})
            r.raise_for_status()
            items = [
                {"title": x.get("title", ""), "url": x.get("url", ""), "snippet": x.get("content", "")}
                for x in r.json().get("results", [])[:max_results]
            ]
        else:
            r = await c.post("https://html.duckduckgo.com/html/", data={"q": query})
            r.raise_for_status()
            items = _parse_ddg(r.text, max_results)
    if not items:
        return f"'{query}' için sonuç bulunamadı."
    lines = [f"[{i}] {x['title']}\n    URL: {x['url']}\n    {x['snippet']}" for i, x in enumerate(items, 1)]
    return "Arama sonuçları (özetler eksik olabilir; önemli bilgiler için web_fetch ile sayfayı aç):\n" + "\n".join(lines)


def _pdf_text(data: bytes, url: str, max_chars: int) -> str:
    try:
        import io

        from pypdf import PdfReader
    except ImportError:
        return "HATA: PDF okumak için pypdf kurulu değil"
    if len(data) > 30 * 1024 * 1024:
        return "HATA: PDF çok büyük (30 MB üstü)"
    reader = PdfReader(io.BytesIO(data))
    parts, total = [], 0
    for i, page in enumerate(reader.pages, 1):
        txt = (page.extract_text() or "").strip()
        parts.append(f"--- Sayfa {i} ---\n{txt}")
        total += len(txt)
        if total > max_chars:
            break
    body = "\n".join(parts)
    body = body[:max_chars] + ("\n...[kısaltıldı]" if len(body) > max_chars else "")
    return f"PDF ({len(reader.pages)} sayfa)\nURL: {url}\n\n{body}"


async def web_fetch(url: str, max_chars: int = 6000) -> str:
    if not _is_public_url(url):
        return "HATA: sadece herkese açık http(s) adresleri okunabilir."
    max_chars = max(500, min(int(max_chars), 20000))
    async with httpx.AsyncClient(timeout=settings.http_timeout, headers={"User-Agent": UA}, follow_redirects=True) as c:
        r = await c.get(url)
    if not _is_public_url(str(r.url)):
        return "HATA: yönlendirme iç ağa gidiyor, engellendi."
    ctype = r.headers.get("content-type", "")
    if r.status_code >= 400:
        return f"HATA: HTTP {r.status_code}"
    if "pdf" in ctype or str(r.url).lower().endswith(".pdf") or r.content[:5] == b"%PDF-":
        return _pdf_text(r.content, str(r.url), max_chars)
    if "html" in ctype or r.text.lstrip().startswith("<"):
        title, text = html_to_text(r.text)
    elif "text" in ctype or "json" in ctype:
        title, text = "", r.text
    else:
        return f"HATA: desteklenmeyen içerik türü ({ctype}). PDF desteği sonraki sürümde."
    body = text[:max_chars] + ("\n...[kısaltıldı]" if len(text) > max_chars else "")
    return f"Başlık: {title}\nURL: {r.url}\n\n{body}"


web_search_tool = Tool(
    name="web_search",
    description="İnternette arama yapar. Güncel bilgi (haber, fiyat, sürüm, kim hangi görevde, tarih vb.) veya emin olmadığın her şey için kullan.",
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Kısa ve net arama sorgusu (1-6 kelime)"},
            "max_results": {"type": "integer", "description": "1-10, varsayılan 5"},
        },
        "required": ["query"],
    },
    fn=web_search,
)

web_fetch_tool = Tool(
    name="web_fetch",
    description="Bir web sayfasını açıp okunabilir metnini döndürür. Arama sonucundaki özet yetmediğinde kullan.",
    parameters={
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "Tam URL (https://...)"},
            "max_chars": {"type": "integer", "description": "Döndürülecek en fazla karakter, varsayılan 6000"},
        },
        "required": ["url"],
    },
    fn=web_fetch,
)
