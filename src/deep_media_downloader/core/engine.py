"""Configuración común de yt-dlp para análisis y descarga.

Centraliza las opciones que deben coincidir en ambos pasos: motor JavaScript
(Deno) para YouTube, ubicación de FFmpeg, cabeceras, límites de velocidad y
fragmentos concurrentes. Así el formato elegido al analizar es el mismo que
después se descarga.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from deep_media_downloader import __version__
from deep_media_downloader.core.logging_setup import get_logger

logger = get_logger("engine")

USER_AGENT = f"DeepMediaDownloader/{__version__} (+desktop; authorized downloads)"
# Para peticiones HTTP propias (enlaces directos, detector de páginas): muchos
# CDN rechazan agentes desconocidos, así que se usa el de un navegador común.
BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
)
COOKIE_BROWSERS = ("firefox", "chrome", "edge", "brave", "opera", "vivaldi", "chromium")


def impersonation_available() -> bool:
    """``True`` si curl_cffi está instalado y yt-dlp puede imitar a Chrome."""
    try:
        import curl_cffi  # noqa: F401

        return True
    except Exception:
        return False


@dataclass(slots=True)
class EngineSettings:
    """Ajustes del motor que dependen de la configuración del usuario."""

    deno: Path | None = None
    ffmpeg: Path | None = None
    rate_limit_kbps: int = 0
    concurrent_fragments: int = 4
    retries: int = 3
    cookies_browser: str = ""
    cookies_file: str = ""

    def with_cookies(self, options: dict[str, Any]) -> dict[str, Any]:
        """Usa la sesión del propio usuario (navegador o cookies.txt) si la configuró."""
        browser = (self.cookies_browser or "").strip().lower()
        if self.cookies_file and Path(self.cookies_file).is_file():
            options["cookiefile"] = str(self.cookies_file)
        elif browser in COOKIE_BROWSERS:
            options["cookiesfrombrowser"] = (browser, None, None, None)
        return options

    @staticmethod
    def apply_mode(options: dict[str, Any], *, impersonate: bool = False, headers: dict[str, str] | None = None) -> dict[str, Any]:
        if headers:
            merged = dict(options.get("http_headers") or {})
            merged.update({str(k): str(v) for k, v in headers.items() if v})
            options["http_headers"] = merged
        if impersonate and impersonation_available():
            from yt_dlp.networking.impersonate import ImpersonateTarget

            options["impersonate"] = ImpersonateTarget.from_str("chrome")
        return options

    def base_options(self) -> dict[str, Any]:
        options: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "socket_timeout": 30,
            "nocheckcertificate": False,
            "noplaylist": True,
            # Los sitios con extractor propio exigen su propio User-Agent de
            # navegador: no se sobrescribe la cabecera globalmente.
        }
        if self.ffmpeg:
            options["ffmpeg_location"] = str(self.ffmpeg.parent)
        if self.deno and Path(self.deno).is_file():
            options["js_runtimes"] = {"deno": {"path": str(self.deno)}}
        return self.with_cookies(options)

    def download_options(self) -> dict[str, Any]:
        options = self.base_options()
        options["retries"] = max(0, int(self.retries))
        options["fragment_retries"] = max(1, int(self.retries))
        options["concurrent_fragment_downloads"] = max(1, min(16, int(self.concurrent_fragments)))
        if self.rate_limit_kbps and self.rate_limit_kbps > 0:
            options["ratelimit"] = int(self.rate_limit_kbps) * 1024
        return options


def engine_from(paths: Any, settings: Any | None = None) -> EngineSettings:
    return EngineSettings(
        deno=getattr(paths, "deno", None),
        ffmpeg=getattr(paths, "ffmpeg", None),
        rate_limit_kbps=int(getattr(settings, "rate_limit_kbps", 0) or 0) if settings else 0,
        concurrent_fragments=int(getattr(settings, "concurrent_fragments", 4) or 4) if settings else 4,
        retries=int(getattr(settings, "retries", 3)) if settings else 3,
        cookies_browser=str(getattr(settings, "cookies_browser", "") or "") if settings else "",
        cookies_file=str(getattr(settings, "cookies_file", "") or "") if settings else "",
    )


@lru_cache(maxsize=1)
def _dedicated_extractors() -> tuple[Any, ...]:
    try:
        from yt_dlp.extractor import gen_extractor_classes
    except Exception:  # pragma: no cover - yt-dlp ausente
        return ()
    classes = []
    for item in gen_extractor_classes():
        name = getattr(item, "IE_NAME", "") or item.__name__
        if name.lower() in {"generic"}:
            continue
        classes.append(item)
    return tuple(classes)


def has_dedicated_extractor(url: str) -> bool:
    """``True`` si yt-dlp tiene un extractor específico para la URL.

    Permite saltarse la sonda HTTP de enlace directo en sitios conocidos
    (YouTube, Vimeo, TikTok…), lo que acelera el análisis y evita peticiones
    HEAD que algunos servicios bloquean.
    """
    for extractor in _dedicated_extractors():
        try:
            if extractor.suitable(url):
                return True
        except Exception:
            continue
    return False


def reset_extractor_cache() -> None:
    _dedicated_extractors.cache_clear()
