"""Detector de medios en páginas web (plan B cuando yt-dlp no reconoce el sitio).

Descarga el HTML como lo haría un navegador y busca:

* flujos adaptativos (``.m3u8`` HLS, ``.mpd`` DASH),
* archivos de vídeo/audio (``.mp4``, ``.webm``, ``.mp3``…),
* etiquetas ``<video>``/``<source>``, metadatos ``og:video`` y JSON-LD,
* URLs escapadas dentro de JSON o scripts (``https:\\/\\/…``),
* reproductores incrustados (``<iframe>``) para analizarlos aparte.

No ejecuta JavaScript ni elude DRM: solo encuentra lo que la página ya expone.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit

from deep_media_downloader.core.engine import BROWSER_USER_AGENT, impersonation_available
from deep_media_downloader.core.logging_setup import get_logger
from deep_media_downloader.core.security import redact_url

logger = get_logger("sniffer")

MAX_PAGE_BYTES = 6 * 1024 * 1024
STREAM_EXTENSIONS = ("m3u8", "mpd")
FILE_EXTENSIONS = ("mp4", "m4v", "webm", "mov", "mkv", "mp3", "m4a", "aac", "ogg", "opus", "flac", "wav", "ts")
_MEDIA_URL = re.compile(
    r"""(?P<url>(?:https?:)?//[^\s"'<>()\\]+?\.(?P<ext>m3u8|mpd|mp4|m4v|webm|mov|mkv|mp3|m4a|aac|ogg|opus|flac|wav)"""
    r"""(?:\?[^\s"'<>\\]*)?)(?=["'\s<>\\]|$)""",
    re.IGNORECASE,
)
_ATTR_URL = re.compile(
    r"""<(?:video|source|audio)\b[^>]*?\s(?:src|data-src)\s*=\s*["']([^"']+)["']""",
    re.IGNORECASE,
)
_META_URL = re.compile(
    r"""<meta\b[^>]*?(?:property|name)\s*=\s*["'](?:og:video(?::url|:secure_url)?|twitter:player:stream)["'][^>]*?content\s*=\s*["']([^"']+)["']""",
    re.IGNORECASE,
)
_META_URL_REVERSED = re.compile(
    r"""<meta\b[^>]*?content\s*=\s*["']([^"']+)["'][^>]*?(?:property|name)\s*=\s*["'](?:og:video(?::url|:secure_url)?|twitter:player:stream)["']""",
    re.IGNORECASE,
)
_JSONLD_URL = re.compile(r'"(?:contentUrl|embedUrl)"\s*:\s*"([^"]+)"', re.IGNORECASE)
_IFRAME = re.compile(r"""<iframe\b[^>]*?\s(?:src|data-src)\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_OG_TITLE = re.compile(
    r"""<meta\b[^>]*?property\s*=\s*["']og:title["'][^>]*?content\s*=\s*["']([^"']+)["']""", re.IGNORECASE
)
_IGNORED_HINTS = ("doubleclick", "googlesyndication", "/ads/", "advert", "vast", "preroll", "analytics")
_QUALITY = re.compile(r"(?<!\d)(2160|1440|1080|720|540|480|360|240)p?(?!\d)")


@dataclass(slots=True)
class SniffedMedia:
    url: str
    kind: str  # "stream" | "file" | "embed"
    ext: str = ""
    quality: int = 0

    @property
    def label(self) -> str:
        parts = []
        if self.kind == "stream":
            parts.append("HLS" if self.ext == "m3u8" else "DASH")
        elif self.kind == "embed":
            parts.append("Reproductor incrustado")
        else:
            parts.append(self.ext.upper() or "Archivo")
        if self.quality:
            parts.append(f"{self.quality}p")
        return " · ".join(parts)


@dataclass(slots=True)
class SniffResult:
    page_url: str
    final_url: str = ""
    title: str = ""
    media: list[SniffedMedia] = field(default_factory=list)
    status: int = 0

    @property
    def headers(self) -> dict[str, str]:
        """Cabeceras que la mayoría de CDN exigen para servir el medio."""
        origin_parts = urlsplit(self.final_url or self.page_url)
        origin = f"{origin_parts.scheme}://{origin_parts.netloc}"
        return {"Referer": self.final_url or self.page_url, "Origin": origin}


def _unescape(text: str) -> str:
    text = text.replace("\\/", "/").replace("\\u002F", "/").replace("\\u002f", "/")
    text = text.replace("\\u0026", "&").replace("&amp;", "&")
    return html.unescape(text)


def _absolute(url: str, base: str) -> str:
    url = _unescape(url.strip())
    if url.startswith("//"):
        url = f"{urlsplit(base).scheme or 'https'}:{url}"
    return urljoin(base, url)


def _classify(url: str) -> SniffedMedia | None:
    path = urlsplit(url).path.lower()
    ext = path.rsplit(".", 1)[-1] if "." in path.rsplit("/", 1)[-1] else ""
    lowered = url.lower()
    if any(hint in lowered for hint in _IGNORED_HINTS):
        return None
    quality_match = _QUALITY.search(url)
    quality = int(quality_match.group(1)) if quality_match else 0
    if ext in STREAM_EXTENSIONS:
        return SniffedMedia(url=url, kind="stream", ext=ext, quality=quality)
    if ext in FILE_EXTENSIONS:
        return SniffedMedia(url=url, kind="file", ext=ext, quality=quality)
    return None


def extract_media(page: str, base_url: str, *, limit: int = 12) -> tuple[list[SniffedMedia], str]:
    """Analiza el HTML y devuelve ``(candidatos ordenados, título)``."""
    text = _unescape(page)
    found: dict[str, SniffedMedia] = {}

    def add(raw: str, *, embed: bool = False) -> None:
        if not raw or raw.startswith(("data:", "blob:", "javascript:", "about:")):
            return
        url = _absolute(raw, base_url)
        if not url.lower().startswith(("http://", "https://")) or url in found:
            return
        item = _classify(url)
        if item is None and embed:
            item = SniffedMedia(url=url, kind="embed")
        if item is not None:
            found[url] = item

    for match in _MEDIA_URL.finditer(text):
        add(match.group("url"))
    for pattern in (_ATTR_URL, _META_URL, _META_URL_REVERSED, _JSONLD_URL):
        for match in pattern.finditer(text):
            add(match.group(1), embed=pattern is _JSONLD_URL)
    for match in _IFRAME.finditer(text):
        add(match.group(1), embed=True)

    def rank(item: SniffedMedia) -> tuple[int, int]:
        order = {"stream": 0, "file": 1, "embed": 2}[item.kind]
        return (order, -item.quality)

    items = sorted(found.values(), key=rank)[:limit]
    title_match = _OG_TITLE.search(page) or _TITLE.search(page)
    title = html.unescape(re.sub(r"\s+", " ", title_match.group(1))).strip() if title_match else ""
    return items, title[:200]


def fetch_page(url: str, *, headers: dict[str, str] | None = None, timeout: float = 20) -> tuple[str, str, int]:
    """Descarga el HTML imitando a un navegador. Devuelve ``(html, url_final, estado)``."""
    request_headers = {
        "User-Agent": BROWSER_USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "es-MX,es;q=0.9,en;q=0.8",
    }
    request_headers.update(headers or {})
    if impersonation_available():
        try:
            from curl_cffi import requests as curl_requests

            response = curl_requests.get(
                url, impersonate="chrome", timeout=timeout, allow_redirects=True, headers=request_headers
            )
            body = response.content[:MAX_PAGE_BYTES].decode(response.encoding or "utf-8", errors="replace")
            return body, str(response.url), int(response.status_code)
        except Exception as exc:  # se reintenta con requests
            logger.info("curl_cffi no pudo abrir %s: %s", redact_url(url), exc)
    import requests

    with requests.get(url, headers=request_headers, timeout=(10, timeout), stream=True, allow_redirects=True) as plain_response:
        chunks: list[bytes] = []
        total = 0
        for chunk in plain_response.iter_content(65536):
            chunks.append(chunk)
            total += len(chunk)
            if total >= MAX_PAGE_BYTES:
                break
        encoding = plain_response.encoding or "utf-8"
        return b"".join(chunks).decode(encoding, errors="replace"), str(plain_response.url), int(plain_response.status_code)


def sniff(url: str, *, headers: dict[str, str] | None = None) -> SniffResult:
    page, final_url, status = fetch_page(url, headers=headers)
    items, title = extract_media(page, final_url or url)
    logger.info("Detector: %s candidato(s) en %s (HTTP %s)", len(items), redact_url(url), status)
    return SniffResult(page_url=url, final_url=final_url or url, title=title, media=items, status=status)
