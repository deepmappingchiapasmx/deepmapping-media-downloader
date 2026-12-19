from __future__ import annotations

import hashlib
import mimetypes
import re
from pathlib import Path
from typing import Any, Callable
from urllib.parse import unquote, urlsplit

import requests

from deep_media_downloader.core.errors import AnalysisError, URLValidationError, friendly_error
from deep_media_downloader.core.ffmpeg_tools import FFmpegTools, ProbeResult
from deep_media_downloader.core.logging_setup import get_logger
from deep_media_downloader.core.engine import (
    BROWSER_USER_AGENT,
    USER_AGENT,
    EngineSettings,
    has_dedicated_extractor,
    impersonation_available,
)
from deep_media_downloader.core.errors import is_cookie_error, technical_detail
from deep_media_downloader.core.models import FormatInfo, MediaInfo, PlaylistEntry, PlaylistInfo
from deep_media_downloader.core.naming import extension_from_mime, sanitize_component
from deep_media_downloader.core.security import redact_url, validate_url

logger = get_logger("analyzer")

MEDIA_EXTENSIONS = {
    "mp4",
    "m4v",
    "mkv",
    "webm",
    "mov",
    "avi",
    "ts",
    "m2ts",
    "mts",
    "mpg",
    "mpeg",
    "m4a",
    "aac",
    "opus",
    "ogg",
    "oga",
    "mp3",
    "flac",
    "wav",
}
HLS_EXTENSIONS = {"m3u8"}
DASH_EXTENSIONS = {"mpd"}
DIRECT_CONTENT_TYPES = {
    "video/mp4",
    "video/webm",
    "video/x-matroska",
    "video/quicktime",
    "video/mp2t",
    "video/x-msvideo",
    "audio/mp4",
    "audio/aac",
    "audio/mpeg",
    "audio/ogg",
    "audio/opus",
    "audio/flac",
    "audio/wav",
    "audio/x-wav",
    "application/ogg",
}


class _YTDLPLogger:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def debug(self, msg: str) -> None:
        pass

    def info(self, msg: str) -> None:
        pass

    def warning(self, msg: str) -> None:
        self.messages.append(str(msg)[:500])

    def error(self, msg: str) -> None:
        self.messages.append(str(msg)[:1000])


class ThumbnailCache:
    def __init__(self, directory: Path):
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)

    def get(self, url: str, timeout: tuple[float, float] = (10, 20)) -> str:
        if not url or not url.lower().startswith(("http://", "https://")):
            return ""
        digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
        for ext in ("jpg", "png", "webp"):
            existing = self.directory / f"{digest}.{ext}"
            if existing.is_file() and existing.stat().st_size > 0:
                return str(existing)
        try:
            with requests.get(
                url,
                stream=True,
                timeout=timeout,
                headers={"User-Agent": USER_AGENT},
                allow_redirects=True,
            ) as response:
                response.raise_for_status()
                content_type = response.headers.get("Content-Type", "").split(";")[0].lower()
                if content_type and not content_type.startswith("image/"):
                    return ""
                chunk = b""
                total = 0
                target = self.directory / f"{digest}.part"
                with target.open("wb") as handle:
                    for piece in response.iter_content(65536):
                        if not piece:
                            continue
                        chunk += piece
                        total += len(piece)
                        if total > 8 * 1024 * 1024:
                            raise ValueError("La miniatura supera el límite de 8 MB.")
                        handle.write(piece)
                if total == 0:
                    target.unlink(missing_ok=True)
                    return ""
                ext = "jpg"
                if content_type in {"image/png", "image/webp"}:
                    ext = content_type.split("/")[1]
                elif chunk.startswith(b"\x89PNG\r\n\x1a\n"):
                    ext = "png"
                elif chunk[:4] == b"RIFF" and chunk[8:12] == b"WEBP":
                    ext = "webp"
                elif chunk[:2] == b"\xff\xd8":
                    ext = "jpg"
                else:
                    target.unlink(missing_ok=True)
                    return ""
                final = self.directory / f"{digest}.{ext}"
                target.replace(final)
                return str(final)
        except (OSError, requests.RequestException, ValueError) as exc:
            logger.warning("No se pudo guardar la miniatura de %s: %s", redact_url(url), exc)
            return ""


class MediaAnalyzer:
    def __init__(
        self,
        ffmpeg: FFmpegTools,
        thumbnail_cache: ThumbnailCache | None = None,
        engine: EngineSettings | None = None,
    ):
        self.ffmpeg = ffmpeg
        self.thumbnail_cache = thumbnail_cache
        self.engine = engine or EngineSettings(ffmpeg=ffmpeg.ffmpeg)

    def analyze(
        self,
        url: str,
        *,
        allow_private: bool = True,
        download_thumbnail: bool = True,
        allow_playlist: bool = False,
        playlist_limit: int = 500,
        headers: dict[str, str] | None = None,
        progress: Callable[[str], None] | None = None,
        smart_fallbacks: bool = True,
    ) -> MediaInfo | PlaylistInfo:
        """Analiza una URL probando varios métodos en cascada.

        1. Enlace directo a un archivo (sonda HTTP + FFprobe).
        2. yt-dlp (miles de sitios con extractor propio y extractor genérico).
        3. yt-dlp imitando la huella TLS de Chrome (sitios con Cloudflare).
        4. Detector de medios en el HTML de la página (HLS/DASH/MP4/iframes).

        Devuelve :class:`MediaInfo` o, para listas/canales o páginas con varios
        vídeos, :class:`PlaylistInfo` (si ``allow_playlist``).
        """
        try:
            normalized = validate_url(url, allow_private=allow_private)
        except URLValidationError as exc:
            raise AnalysisError(str(exc), final=True) from exc
        say = progress or (lambda _message: None)
        headers = {str(k): str(v) for k, v in (headers or {}).items() if v}
        logger.info("Analizando %s", redact_url(normalized))
        dedicated = has_dedicated_extractor(normalized)
        if not dedicated:
            say("Comprobando si es un enlace directo…")
            direct = self._try_direct(normalized, headers=headers)
            if direct is not None:
                if download_thumbnail and self.thumbnail_cache:
                    direct.thumbnail_path = self.thumbnail_cache.get(direct.thumbnail_url)
                return direct
        say("Analizando con el motor de descargas…")
        try:
            return self._analyze_ytdlp(
                normalized,
                download_thumbnail=download_thumbnail,
                allow_playlist=allow_playlist,
                playlist_limit=playlist_limit,
                headers=headers,
            )
        except AnalysisError as first_error:
            if first_error.final or not smart_fallbacks:
                raise
            failure = first_error
        if impersonation_available():
            say("Reintentando en modo navegador (huella de Chrome)…")
            try:
                return self._analyze_ytdlp(
                    normalized,
                    download_thumbnail=download_thumbnail,
                    allow_playlist=allow_playlist,
                    playlist_limit=playlist_limit,
                    headers=headers,
                    impersonate=True,
                )
            except AnalysisError as exc:
                if exc.final:
                    raise
                logger.info("Modo navegador sin éxito: %s", exc.detail or exc)
        say("Buscando vídeos dentro de la página…")
        sniffed = self._analyze_page(
            normalized,
            headers=headers,
            download_thumbnail=download_thumbnail,
            allow_playlist=allow_playlist,
            progress=say,
        )
        if sniffed is not None:
            return sniffed
        message = str(failure)
        if failure.detail:
            message += f"\nDetalle técnico: {failure.detail}"
        message += "\nTambién se probó el modo navegador y la búsqueda de vídeos en la página, sin resultados."
        raise AnalysisError(message, detail=failure.detail, final=True)

    def _analyze_page(
        self,
        url: str,
        *,
        headers: dict[str, str],
        download_thumbnail: bool,
        allow_playlist: bool,
        progress: Callable[[str], None],
        max_candidates: int = 8,
    ) -> MediaInfo | PlaylistInfo | None:
        from deep_media_downloader.core.page_sniffer import sniff

        try:
            result = sniff(url, headers=headers)
        except Exception as exc:
            logger.info("El detector no pudo abrir la página %s: %s", redact_url(url), exc)
            return None
        if not result.media:
            return None
        media_headers = {**result.headers, **headers}
        resolved: list[tuple[str, MediaInfo]] = []
        for index, item in enumerate(result.media[:max_candidates], start=1):
            progress(f"Comprobando vídeo detectado {index}/{min(len(result.media), max_candidates)}…")
            try:
                if item.kind == "file":
                    media = self._try_direct(item.url, headers=media_headers, force=True)
                else:
                    candidate = self._analyze_ytdlp(
                        item.url,
                        download_thumbnail=False,
                        allow_playlist=False,
                        headers=media_headers if item.kind == "stream" else {"Referer": result.final_url},
                        impersonate=impersonation_available(),
                    )
                    media = candidate if isinstance(candidate, MediaInfo) else None
            except Exception as exc:
                logger.info("Candidato descartado %s: %s", redact_url(item.url), exc)
                continue
            if media is None or not (media.video_formats or media.audio_formats):
                continue
            if item.kind != "embed":
                media.http_headers = {**media_headers, **media.http_headers}
            media.method = "sniffer"
            if result.title and (media.is_direct or media.extractor.lower() in {"generic", "direct", ""}):
                media.title = result.title
            media.webpage_url = result.final_url
            if not media.platform or media.platform in {"Generic", "Enlace directo"}:
                media.platform = urlsplit(result.final_url).netloc or "Página web"
            resolved.append((item.label, media))
        if not resolved:
            return None
        if len(resolved) == 1 or not allow_playlist:
            media = resolved[0][1]
            if download_thumbnail and self.thumbnail_cache and media.thumbnail_url and not media.thumbnail_path:
                media.thumbnail_path = self.thumbnail_cache.get(media.thumbnail_url)
            return media
        entries = []
        for position, (label, media) in enumerate(resolved, start=1):
            summary = media.summary()
            entries.append(
                PlaylistEntry(
                    url=media.url,
                    title=f"{media.display_title} — {label}{' · ' + summary if summary else ''}",
                    duration=media.duration,
                    index=position,
                    http_headers=dict(media.http_headers),
                )
            )
        return PlaylistInfo(
            url=url,
            title=f"Vídeos detectados en la página: {result.title or urlsplit(url).netloc}",
            platform=urlsplit(result.final_url).netloc,
            entries=entries,
        )

    def analyze_media(self, url: str, **kwargs: Any) -> MediaInfo:
        """Igual que :meth:`analyze` pero exige un contenido individual."""
        result = self.analyze(url, allow_playlist=False, **kwargs)
        if not isinstance(result, MediaInfo):  # pragma: no cover - defensivo
            raise AnalysisError("La URL corresponde a una lista; selecciona un elemento individual.")
        return result

    def _head(self, url: str, extra: dict[str, str] | None = None) -> tuple[dict[str, str], str, int]:
        headers = {"User-Agent": BROWSER_USER_AGENT, "Accept": "*/*", **(extra or {})}
        try:
            response = requests.head(
                url,
                allow_redirects=True,
                timeout=(8, 15),
                headers=headers,
            )
            if response.status_code < 400:
                return dict(response.headers), response.url, response.status_code
        except requests.RequestException:
            pass
        try:
            response = requests.get(
                url,
                allow_redirects=True,
                timeout=(8, 15),
                headers={**headers, "Range": "bytes=0-0"},
                stream=True,
            )
            response.close()
            return dict(response.headers), response.url, response.status_code
        except requests.RequestException:
            return {}, url, 0

    def _try_direct(
        self, url: str, *, headers: dict[str, str] | None = None, force: bool = False
    ) -> MediaInfo | None:
        parts = urlsplit(url)
        suffix = Path(parts.path).suffix.lower().lstrip(".")
        if suffix in HLS_EXTENSIONS | DASH_EXTENSIONS:
            return None
        request_headers = dict(headers or {})
        response_headers, final_url, status = self._head(url, request_headers)
        if status >= 400 or status == 0 and not force:
            return None
        content_type = response_headers.get("Content-Type", "").split(";")[0].strip().lower()
        if "mpegurl" in content_type or "dash+xml" in content_type:
            return None
        likely = (
            content_type in DIRECT_CONTENT_TYPES
            or content_type.startswith("video/")
            or content_type.startswith("audio/")
            or (content_type in {"application/octet-stream", ""} and suffix in MEDIA_EXTENSIONS)
            or suffix in MEDIA_EXTENSIONS
            or force
        )
        if not likely or content_type.startswith("text/html"):
            return None
        try:
            probe = self.ffmpeg.probe(final_url or url, timeout=60, remote=True, headers=request_headers)
        except Exception as exc:
            logger.info("La URL directa no se pudo sondear con FFprobe: %s", exc)
            return None
        if not (probe.has_video or probe.has_audio):
            return None
        media = self._direct_info(url, final_url, response_headers, content_type, probe, suffix)
        media.http_headers = request_headers
        media.method = "direct"
        return media

    def _direct_info(
        self,
        original_url: str,
        final_url: str,
        headers: dict[str, str],
        content_type: str,
        probe: ProbeResult,
        suffix: str,
    ) -> MediaInfo:
        disposition = headers.get("Content-Disposition", "")
        filename = ""
        match = re.search(r"filename\*=(?:UTF-8|ISO-8859-1)?''([^;]+)", disposition, re.IGNORECASE)
        if not match:
            match = re.search(r"filename=[\"']?([^\"';]+)", disposition, re.IGNORECASE)
        if match:
            filename = unquote(match.group(1).strip().strip("\"'"))
        if not filename:
            filename = unquote(Path(urlsplit(final_url).path).name)
        stem = Path(filename).stem if filename else "Enlace directo"
        content_length = None
        try:
            content_length = int(headers.get("Content-Length", ""))
        except (TypeError, ValueError):
            pass
        content_range = headers.get("Content-Range", "")
        if content_range:
            match_range = re.search(r"/(\d+)\s*$", content_range)
            if match_range:
                total = int(match_range.group(1))
                if total > 0:
                    content_length = total
            elif content_length is not None and content_length <= 1:
                content_length = None
        ext = extension_from_mime(content_type)
        if not ext:
            ext = suffix or (Path(filename).suffix.lstrip(".").lower() if filename else "")
        if not ext:
            ext = Path(urlsplit(final_url).path).suffix.lstrip(".").lower() or "bin"
        bitrate = probe.bit_rate
        if not bitrate and content_length and probe.duration:
            bitrate = int(content_length * 8 / probe.duration)
        video = probe.video
        audio = probe.audio
        format_info = FormatInfo(
            format_id="direct",
            ext=ext,
            width=video.width if video else None,
            height=video.height if video else None,
            fps=video.fps if video else None,
            vcodec=video.codec_name if video else "none",
            acodec=audio.codec_name if audio else "none",
            filesize=content_length,
            tbr=bitrate,
            abr=audio.bit_rate if audio else None,
            protocol="https",
            format_note="Enlace directo",
            dynamic_range="",
            color_primaries=video.color_primaries if video else "",
            color_transfer=video.color_transfer if video else "",
            color_space=video.color_space if video else "",
            audio_channels=audio.channels if audio else None,
            asr=audio.sample_rate if audio else None,
        )
        hdr = ""
        if video:
            transfer = (video.color_transfer or "").lower()
            if transfer in {"smpte2084", "smpte-st-2084"}:
                hdr = "HDR10"
            elif transfer in {"arib-std-b67", "arib_std_b67"}:
                hdr = "HLG"
        if hdr:
            format_info.dynamic_range = hdr
        return MediaInfo(
            url=original_url,
            title=sanitize_component(stem or "Enlace directo"),
            author="",
            platform="Enlace directo",
            description="",
            duration=probe.duration,
            thumbnail_url="",
            webpage_url=final_url,
            formats=[format_info],
            is_direct=True,
            direct_url=final_url,
            content_type=content_type,
            extractor="direct",
            media_id=hashlib.sha1(original_url.encode("utf-8")).hexdigest()[:12],
            filename_hint=filename,
            extra={
                "content_length": content_length,
                "accept_ranges": headers.get("Accept-Ranges", ""),
                "final_url": final_url,
                "format_name": probe.format_name,
            },
        )

    @staticmethod
    def _playlist_info(url: str, info: dict[str, Any], limit: int = 5000) -> PlaylistInfo:
        return PlaylistInfo(
            url=url,
            title=str(info.get("title") or info.get("id") or ""),
            uploader=str(info.get("uploader") or info.get("channel") or ""),
            platform=str(info.get("extractor_key") or info.get("extractor") or ""),
            entries=_dedupe_entries(_playlist_entries(info, limit=limit)),
        )

    def _analyze_ytdlp(
        self,
        url: str,
        *,
        download_thumbnail: bool,
        allow_playlist: bool = False,
        playlist_limit: int = 500,
        headers: dict[str, str] | None = None,
        impersonate: bool = False,
        _depth: int = 0,
    ) -> MediaInfo | PlaylistInfo:
        try:
            import yt_dlp
        except ImportError as exc:
            raise AnalysisError("yt-dlp no está instalado. Ejecuta setup.ps1.") from exc
        warnings_log = _YTDLPLogger()
        options = self.engine.base_options()
        options.update(
            {
                "skip_download": True,
                # Contenido individual: extracción completa. Listas: solo el
                # índice (rápido incluso con cientos de elementos).
                "extract_flat": "in_playlist",
                "retries": 2,
                "fragment_retries": 2,
                "logger": warnings_log,
                "playlistend": max(1, int(playlist_limit)) if allow_playlist else 1,
            }
        )
        self.engine.apply_mode(options, impersonate=impersonate, headers=headers)
        cookies_dropped = False
        try:
            try:
                with yt_dlp.YoutubeDL(options) as ydl:
                    info = ydl.extract_info(url, download=False)
                    if isinstance(info, dict):
                        info = ydl.sanitize_info(info)
            except Exception as cookie_exc:
                # Si falla la lectura de la sesión del navegador, se reintenta sin ella
                # para que los sitios públicos sigan funcionando.
                if not (is_cookie_error(str(cookie_exc)) and ("cookiesfrombrowser" in options or "cookiefile" in options)):
                    raise
                logger.warning("No se pudo leer la sesión del navegador: %s", str(cookie_exc)[:300])
                options.pop("cookiesfrombrowser", None)
                options.pop("cookiefile", None)
                cookies_dropped = True
                with yt_dlp.YoutubeDL(options) as ydl:
                    info = ydl.extract_info(url, download=False)
                    if isinstance(info, dict):
                        info = ydl.sanitize_info(info)
        except Exception as exc:
            friendly = friendly_error(exc)
            message = f"{friendly.title}. {friendly.message}"
            if friendly.hint:
                message += " " + friendly.hint
            lowered = str(exc).lower()
            final = any(word in lowered for word in ("drm", "widevine", "playready", "fairplay"))
            logger.warning(
                "Fallo al analizar %s%s: %s",
                redact_url(url),
                " (modo navegador)" if impersonate else "",
                str(exc)[:800],
            )
            raise AnalysisError(message, detail=technical_detail(exc), final=final) from exc
        if not isinstance(info, dict):
            raise AnalysisError("El analizador no devolvió información del contenido.")
        if info.get("_type") in {"playlist", "multi_video"} or info.get("entries") is not None:
            playlist = self._playlist_info(url, info, limit=max(1, int(playlist_limit)))
            if not allow_playlist:
                raise AnalysisError(
                    "La URL corresponde a una lista o colección. Pega la URL de un contenido individual.",
                    final=True,
                )
            if not playlist.entries:
                raise AnalysisError("La lista no contiene elementos descargables.")
            return playlist
        if info.get("_type") == "url" and info.get("url") and info.get("url") != url and _depth < 3:
            # Redirección a otra página (p. ej. enlaces acortados): se analiza el destino.
            return self._analyze_ytdlp(
                str(info["url"]),
                download_thumbnail=download_thumbnail,
                allow_playlist=allow_playlist,
                playlist_limit=playlist_limit,
                headers=headers,
                impersonate=impersonate,
                _depth=_depth + 1,
            )
        formats_raw = info.get("formats") or []
        formats = [FormatInfo.from_ytdlp(item) for item in formats_raw if isinstance(item, dict)]
        has_drm = bool(
            info.get("_has_drm")
            or info.get("drm")
            or any(item.has_drm for item in formats)
        )
        if not formats and not has_drm:
            raise AnalysisError("No se encontraron formatos multimedia descargables en esta URL.")
        thumbnails = info.get("thumbnails") or []
        thumbnail_url = info.get("thumbnail") or ""
        if not thumbnail_url and thumbnails:
            valid = [item for item in thumbnails if isinstance(item, dict) and item.get("url")]
            if valid:
                thumbnail_url = str(valid[-1].get("url", ""))
        subtitles: dict[str, list[dict[str, str]]] = {}
        for language, entries in (info.get("subtitles") or {}).items():
            if not isinstance(entries, list):
                continue
            clean_entries: list[dict[str, str]] = []
            for item in entries:
                if not isinstance(item, dict):
                    continue
                clean_entries.append(
                    {
                        "ext": str(item.get("ext", "")),
                        "name": str(item.get("name", "")),
                    }
                )
            if clean_entries:
                subtitles[str(language)] = clean_entries
        chapters: list[dict[str, object]] = []
        for item in info.get("chapters") or []:
            if not isinstance(item, dict):
                continue
            try:
                start = float(item.get("start_time", 0))
                end = float(item.get("end_time", start))
            except (TypeError, ValueError):
                continue
            chapters.append(
                {
                    "start_time": start,
                    "end_time": end,
                    "title": str(item.get("title", "")),
                }
            )
        media = MediaInfo(
            url=url,
            title=str(info.get("title") or info.get("fulltitle") or info.get("id") or "Sin título"),
            author=str(info.get("uploader") or info.get("creator") or info.get("channel") or ""),
            platform=str(info.get("extractor_key") or info.get("extractor") or ""),
            description=str(info.get("description") or ""),
            duration=float(info["duration"]) if info.get("duration") is not None else None,
            thumbnail_url=str(thumbnail_url or ""),
            webpage_url=str(info.get("webpage_url") or info.get("original_url") or url),
            upload_date=str(info.get("upload_date") or ""),
            timestamp=info.get("timestamp"),
            formats=formats,
            subtitles=subtitles,
            chapters=chapters,
            is_direct=False,
            extractor=str(info.get("extractor") or ""),
            media_id=str(info.get("id") or ""),
            live_status=str(info.get("live_status") or ""),
            age_limit=info.get("age_limit"),
            availability=str(info.get("availability") or ""),
            has_drm=has_drm,
            filename_hint=str(info.get("id") or ""),
            extra={
                "format_count": len(formats),
                "automatic_caption_languages": len(info.get("automatic_captions") or {}),
                "extractor_key": str(info.get("extractor_key") or ""),
                "requested_formats": len(info.get("requested_formats") or []),
                "was_live": bool(info.get("was_live")),
                "live_status": str(info.get("live_status") or ""),
            },
        )
        media.method = "impersonate" if impersonate else "ytdlp"
        media.http_headers = dict(headers or {})
        if impersonate:
            media.extra["impersonate"] = True
        if cookies_dropped:
            media.extra["no_cookies"] = True
        if download_thumbnail and self.thumbnail_cache and thumbnail_url:
            media.thumbnail_path = self.thumbnail_cache.get(str(thumbnail_url))
        return media


def _entry_url(entry: dict[str, Any]) -> str:
    for key in ("webpage_url", "original_url", "url"):
        value = entry.get(key)
        if isinstance(value, str) and value.lower().startswith(("http://", "https://")):
            return value
    return ""


def _playlist_entries(info: dict[str, Any], *, limit: int = 5000) -> list[PlaylistEntry]:
    entries: list[PlaylistEntry] = []
    for raw in info.get("entries") or []:
        if not isinstance(raw, dict):
            continue
        if raw.get("_type") == "playlist" or raw.get("entries") is not None:
            # Listas anidadas (p. ej. pestañas de un canal): se aplanan.
            entries.extend(_playlist_entries(raw, limit=limit - len(entries)))
        else:
            url = _entry_url(raw)
            if not url:
                continue
            try:
                duration = float(raw["duration"]) if raw.get("duration") is not None else None
            except (TypeError, ValueError):
                duration = None
            entries.append(
                PlaylistEntry(
                    url=url,
                    title=str(raw.get("title") or ""),
                    media_id=str(raw.get("id") or ""),
                    duration=duration,
                    uploader=str(raw.get("uploader") or raw.get("channel") or ""),
                    live_status=str(raw.get("live_status") or ""),
                )
            )
        if len(entries) >= limit:
            break
    return entries


def _dedupe_entries(entries: list[PlaylistEntry]) -> list[PlaylistEntry]:
    seen: set[str] = set()
    unique: list[PlaylistEntry] = []
    for entry in entries:
        key = entry.url
        if key in seen:
            continue
        seen.add(key)
        entry.index = len(unique) + 1
        unique.append(entry)
    return unique


def direct_filename_hint(media: MediaInfo) -> str:
    if media.filename_hint:
        return media.filename_hint
    guessed = mimetypes.guess_extension(media.content_type or "")
    return f"{media.display_title}{guessed or ''}"
