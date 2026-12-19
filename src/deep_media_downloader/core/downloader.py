from __future__ import annotations

import os
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import requests

from deep_media_downloader.core.errors import (
    DownloadCancelled,
    DownloadError,
    IntegrityError,
    friendly_error,
)
from deep_media_downloader.core.ffmpeg_tools import FFmpegTools
from deep_media_downloader.core.format_selection import TrackSelection
from deep_media_downloader.core.logging_setup import get_logger
from deep_media_downloader.core.engine import BROWSER_USER_AGENT, EngineSettings
from deep_media_downloader.core.models import DownloadOptions, MediaInfo, human_size
from deep_media_downloader.core.security import redact_url, validate_url

logger = get_logger("downloader")

VIDEO_EXTENSIONS = {"mp4", "mkv", "webm", "mov", "avi", "ts", "m4v", "m2ts", "mpg", "mpeg"}
AUDIO_EXTENSIONS = {"m4a", "aac", "opus", "ogg", "oga", "mp3", "flac", "wav"}
SUBTITLE_EXTENSIONS = {"srt", "vtt", "ass", "ssa", "lrc", "ttml"}
MEDIA_EXTENSIONS = VIDEO_EXTENSIONS | AUDIO_EXTENSIONS
ProgressCallback = Callable[["DownloadProgress"], None]
LogCallback = Callable[[str], None]


class TokenBucketRateLimiter:
    """Limitador de velocidad tipo *token bucket*.

    Permite ráfagas cortas por encima del límite promedio mientras mantiene
    un techo de bytes por segundo a largo plazo. Es más preciso que el
    limitador basado en el inicio del intento, ya que reacciona a cambios
    de velocidad y no se desajusta si la descarga se pausa y reanuda.
    """

    def __init__(self, rate_kbps: int):
        self.rate = max(0, int(rate_kbps or 0)) * 1024  # bytes/segundo
        self.tokens = 0.0
        self._last = time.monotonic()

    def wait(self, bytes_count: int, cancel_event: threading.Event) -> bool:
        """Espera si no hay suficientes tokens para ``bytes_count``.

        Devuelve ``True`` si se solicitó cancelación durante la espera.
        """
        if self.rate <= 0:
            return False
        now = time.monotonic()
        self.tokens += (now - self._last) * self.rate
        self._last = now
        if self.tokens > self.rate * 2.0:  # tope de ráfaga: 2 segundos
            self.tokens = self.rate * 2.0
        if self.tokens < bytes_count:
            needed = (bytes_count - self.tokens) / self.rate
            self.tokens = 0.0
            return cancel_event.wait(min(needed, 2.0))
        self.tokens -= bytes_count
        return False


@dataclass(slots=True)
class DownloadProgress:
    phase: str
    fraction: float | None = None
    downloaded_bytes: int = 0
    total_bytes: int | None = None
    speed: float | None = None
    eta: int | None = None
    filename: str = ""
    message: str = ""


@dataclass(slots=True)
class DownloadResult:
    filepaths: list[Path]
    sidecars: list[Path] = field(default_factory=list)
    info: dict[str, Any] = field(default_factory=dict)
    direct: bool = False
    warnings: list[str] = field(default_factory=list)

    @property
    def primary(self) -> Path:
        if not self.filepaths:
            raise DownloadError("No se generó ningún archivo multimedia.")
        return max(self.filepaths, key=lambda item: item.stat().st_size if item.exists() else 0)


def _sanitize_message(text: str, limit: int = 1200) -> str:
    def replace(match: re.Match[str]) -> str:
        return redact_url(match.group(0))
    cleaned = re.sub(r"https?://[^\s\]\)\"']+", replace, str(text))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > limit:
        cleaned = cleaned[: limit - 1] + "…"
    return cleaned


class DirectDownloader:
    def __init__(self, *, retries: int = 3, chunk_size: int = 256 * 1024, rate_limit_kbps: int = 0):
        self.retries = max(0, retries)
        self.chunk_size = chunk_size
        self.rate_limiter = TokenBucketRateLimiter(rate_limit_kbps)

    def download(
        self,
        media: MediaInfo,
        *,
        staging_dir: Path,
        staging_stem: str,
        cancel_event: threading.Event,
        progress_cb: ProgressCallback | None,
        log_cb: LogCallback | None = None,
    ) -> DownloadResult:
        url = media.direct_url or media.url
        ext = ""
        if media.formats:
            ext = media.formats[0].ext or ""
        if not ext:
            ext = Path(url.split("?")[0]).suffix.lstrip(".").lower() or "bin"
        staging_dir.mkdir(parents=True, exist_ok=True)
        target = staging_dir / f"{staging_stem}.{ext}"
        part = target.with_name(target.name + ".part")
        expected = media.size_estimate
        if target.exists():
            if expected and target.stat().st_size == expected:
                return DownloadResult(filepaths=[target], direct=True, info={"direct": True})
            if not part.exists():
                target.replace(part)

        attempts = self.retries + 1
        last_error: Exception | None = None
        for attempt in range(attempts):
            if cancel_event.is_set():
                raise DownloadCancelled()
            try:
                result = self._attempt(
                    url,
                    extra_headers=media.http_headers,
                    target=target,
                    part=part,
                    expected=expected,
                    cancel_event=cancel_event,
                    progress_cb=progress_cb,
                )
                return result
            except DownloadCancelled:
                raise
            except (requests.RequestException, OSError, IntegrityError, DownloadError) as exc:
                last_error = exc
                message = friendly_error(exc).message
                logger.warning("Intento directo %s/%s falló: %s", attempt + 1, attempts, message)
                if log_cb:
                    log_cb(f"Reintento {attempt + 1}/{attempts}: {message}")
                if attempt + 1 < attempts:
                    delay = min(15.0, 1.5 * (2**attempt))
                    if cancel_event.wait(delay):
                        raise DownloadCancelled()
        if isinstance(last_error, IntegrityError):
            raise last_error
        if last_error:
            info = friendly_error(last_error)
            raise DownloadError(info.message) from last_error
        raise DownloadError("La descarga directa no pudo completarse.")

    def _attempt(
        self,
        url: str,
        *,
        extra_headers: dict[str, str] | None = None,
        target: Path,
        part: Path,
        expected: int | None,
        cancel_event: threading.Event,
        progress_cb: ProgressCallback | None,
    ) -> DownloadResult:
        existing = part.stat().st_size if part.exists() else 0
        if expected is not None and existing > expected:
            part.unlink(missing_ok=True)
            existing = 0
        headers = {
            "User-Agent": BROWSER_USER_AGENT,
            "Accept": "*/*",
            "Accept-Encoding": "identity",
            **{str(k): str(v) for k, v in (extra_headers or {}).items() if v},
        }
        if existing > 0:
            headers["Range"] = f"bytes={existing}-"
        started = time.monotonic()
        last_update = 0.0
        speed: float | None = None
        with requests.get(
            url,
            headers=headers,
            stream=True,
            timeout=(15, 60),
            allow_redirects=True,
        ) as response:
            if not response.url.lower().startswith(("http://", "https://")):
                raise DownloadError("La redirección del servidor no usa HTTP/HTTPS.")
            if response.status_code == 416:
                total = expected
                if total is None:
                    content_range = response.headers.get("Content-Range", "")
                    match = re.search(r"/(\d+)", content_range)
                    if match:
                        total = int(match.group(1))
                if total is not None and existing == total:
                    target.unlink(missing_ok=True)
                    part.replace(target)
                    return DownloadResult(filepaths=[target], direct=True, info={"direct": True})
                raise DownloadError("El servidor rechazó la reanudación de la descarga.")
            if response.status_code in {401, 403, 404, 410}:
                raise DownloadError(
                    f"El servidor rechazó la descarga (HTTP {response.status_code}). "
                    "El enlace puede haber caducado o requerir autorización."
                )
            if response.status_code == 429:
                raise DownloadError("El servidor limita las peticiones (HTTP 429). Espera y reintenta.")
            if response.status_code >= 400:
                raise DownloadError(f"El servidor respondió HTTP {response.status_code}.")
            resumed = response.status_code == 206
            if existing and not resumed:
                existing = 0
                mode = "wb"
            else:
                mode = "ab" if existing else "wb"
            total = None
            content_range = response.headers.get("Content-Range", "")
            if content_range:
                match = re.search(r"/(\d+)\s*$", content_range)
                if match:
                    total = int(match.group(1))
            if total is None:
                try:
                    content_length = int(response.headers.get("Content-Length", ""))
                except (TypeError, ValueError):
                    content_length = 0
                total = (existing + content_length) if content_length > 0 else expected
            downloaded = existing
            if progress_cb:
                progress_cb(
                    DownloadProgress(
                        phase="download",
                        fraction=(downloaded / total) if total else None,
                        downloaded_bytes=downloaded,
                        total_bytes=total,
                        filename=target.name,
                        message="Reanudando descarga" if resumed else "Descargando archivo",
                    )
                )
            with part.open(mode) as handle:
                for chunk in response.iter_content(chunk_size=self.chunk_size):
                    if cancel_event.is_set():
                        handle.flush()
                        raise DownloadCancelled()
                    if not chunk:
                        continue
                    handle.write(chunk)
                    downloaded += len(chunk)
                    if self.rate_limiter.rate:
                        if self.rate_limiter.wait(len(chunk), cancel_event):
                            handle.flush()
                            raise DownloadCancelled()
                    now = time.monotonic()
                    if now - last_update >= 0.3:
                        elapsed = max(0.001, now - started)
                        current_speed = (downloaded - existing) / elapsed
                        speed = current_speed if speed is None else (speed * 0.7 + current_speed * 0.3)
                        eta = int((total - downloaded) / speed) if total and speed > 0 else None
                        if progress_cb:
                            progress_cb(
                                DownloadProgress(
                                    phase="download",
                                    fraction=(downloaded / total) if total else None,
                                    downloaded_bytes=downloaded,
                                    total_bytes=total,
                                    speed=speed,
                                    eta=eta,
                                    filename=target.name,
                                    message="Descargando archivo",
                                )
                            )
                        last_update = now
                handle.flush()
                os.fsync(handle.fileno())
        if not part.exists() or part.stat().st_size == 0:
            raise IntegrityError("El archivo descargado está vacío.")
        size = part.stat().st_size
        if expected is not None and size != expected:
            raise IntegrityError(
                f"El tamaño descargado ({human_size(size)}) no coincide con el informado por el servidor "
                f"({human_size(expected)})."
            )
        if total is not None and size != total:
            raise IntegrityError(
                f"La descarga quedó incompleta: {human_size(size)} de {human_size(total)}."
            )
        target.unlink(missing_ok=True)
        part.replace(target)
        if progress_cb:
            progress_cb(
                DownloadProgress(
                    phase="download",
                    fraction=1.0,
                    downloaded_bytes=size,
                    total_bytes=size,
                    speed=speed,
                    eta=0,
                    filename=target.name,
                    message="Descarga completada",
                )
            )
        return DownloadResult(filepaths=[target], direct=True, info={"direct": True})


class YtDlpDownloader:
    def __init__(self, ffmpeg: FFmpegTools, *, retries: int = 3, engine: EngineSettings | None = None):
        self.ffmpeg = ffmpeg
        self.retries = max(0, retries)
        self.engine = engine or EngineSettings(ffmpeg=ffmpeg.ffmpeg, retries=retries)

    def download(
        self,
        media: MediaInfo,
        options: DownloadOptions,
        selection: TrackSelection,
        *,
        staging_dir: Path,
        staging_stem: str,
        cancel_event: threading.Event,
        progress_cb: ProgressCallback | None,
        log_cb: LogCallback | None = None,
    ) -> DownloadResult:
        try:
            import yt_dlp
        except ImportError as exc:
            raise DownloadError("yt-dlp no está disponible en esta instalación.") from exc
        staging_dir.mkdir(parents=True, exist_ok=True)
        downloaded_paths: set[Path] = set()
        warnings: list[str] = []
        seen_messages: set[str] = set()

        class Logger:
            def debug(self, msg: str) -> None:
                pass

            def info(self, msg: str) -> None:
                pass

            def warning(self, msg: str) -> None:
                clean = _sanitize_message(msg, 400)
                if clean and clean not in seen_messages:
                    seen_messages.add(clean)
                    warnings.append(clean)
                    if log_cb:
                        log_cb(clean)

            def error(self, msg: str) -> None:
                clean = _sanitize_message(msg, 800)
                if clean and log_cb:
                    log_cb(clean)

        def capture(info: dict[str, Any]) -> None:
            for key in ("filepath", "_filename", "filename"):
                value = info.get(key)
                if value:
                    path = Path(str(value))
                    if path.suffix.lower().lstrip(".") in MEDIA_EXTENSIONS:
                        downloaded_paths.add(path)
            for item in info.get("requested_downloads") or []:
                value = item.get("filepath") if isinstance(item, dict) else None
                if value:
                    path = Path(str(value))
                    if path.suffix.lower().lstrip(".") in MEDIA_EXTENSIONS:
                        downloaded_paths.add(path)

        def progress_hook(data: dict[str, Any]) -> None:
            if cancel_event.is_set():
                raise DownloadCancelled()
            capture(data.get("info_dict") or {})
            status = data.get("status")
            if status == "downloading":
                total = data.get("total_bytes") or data.get("total_bytes_estimate")
                downloaded = int(data.get("downloaded_bytes") or 0)
                speed = data.get("speed")
                eta = data.get("eta")
                info_dict = data.get("info_dict") or {}
                label = str(info_dict.get("format_id") or info_dict.get("format_note") or "")
                if progress_cb:
                    progress_cb(
                        DownloadProgress(
                            phase="download",
                            fraction=(downloaded / total) if total else None,
                            downloaded_bytes=downloaded,
                            total_bytes=int(total) if total else None,
                            speed=float(speed) if speed else None,
                            eta=int(eta) if eta is not None else None,
                            filename=str(data.get("filename") or ""),
                            message=f"Descargando pista {label}".strip(),
                        )
                    )
            elif status == "finished":
                path = data.get("filename")
                if path:
                    path_obj = Path(str(path))
                    if path_obj.suffix.lower().lstrip(".") in MEDIA_EXTENSIONS:
                        downloaded_paths.add(path_obj)
                if progress_cb:
                    progress_cb(
                        DownloadProgress(
                            phase="download",
                            fraction=1.0,
                            downloaded_bytes=int(data.get("downloaded_bytes") or 0),
                            total_bytes=int(data.get("total_bytes") or data.get("total_bytes_estimate") or 0) or None,
                            filename=str(data.get("filename") or ""),
                            message="Pista descargada; preparando unión",
                        )
                    )
            elif status == "error":
                if log_cb:
                    log_cb("yt-dlp informó de un error en la pista.")

        def postprocessor_hook(data: dict[str, Any]) -> None:
            if cancel_event.is_set():
                raise DownloadCancelled()
            capture(data.get("info_dict") or {})
            if progress_cb and data.get("status") == "started":
                progress_cb(
                    DownloadProgress(
                        phase="processing",
                        fraction=None,
                        message="Uniendo pistas con FFmpeg" if selection.uses_separate_streams else "Procesando pistas",
                    )
                )

        merge_ext = "mkv"
        if options.mode == "video_audio" and selection.uses_separate_streams:
            candidate = selection.resolved_container
            merge_ext = candidate if candidate in {"mp4", "mkv", "webm", "mov"} else "mkv"
        base = staging_dir / staging_stem
        ydl_options: dict[str, Any] = self.engine.download_options()
        ydl_options.update(
            {
                "format": selection.selector,
                "outtmpl": {"default": str(base) + ".%(ext)s"},
                "paths": {"home": str(staging_dir), "temp": str(staging_dir)},
                "merge_output_format": merge_ext,
                "continuedl": True,
                "retries": self.retries,
                "fragment_retries": max(1, self.retries),
                "logger": Logger(),
                "progress_hooks": [progress_hook],
                "postprocessor_hooks": [postprocessor_hook],
                "overwrites": False,
                "windowsfilenames": False,
                "restrictfilenames": False,
                "writesubtitles": bool(options.download_subtitles),
                "writeautomaticsub": False,
                "subtitlesformat": "srt/vtt/best",
                "subtitleslangs": ["all", "-live_chat"] if options.download_subtitles else [],
                "writeinfojson": False,
                "writethumbnail": False,
                "ignoreerrors": False,
            }
        )
        # Mismas condiciones con las que se analizó (Referer, modo navegador).
        self.engine.apply_mode(
            ydl_options, impersonate=media.needs_impersonation, headers=media.http_headers
        )
        if media.extra.get("no_cookies"):
            ydl_options.pop("cookiesfrombrowser", None)
            ydl_options.pop("cookiefile", None)
        if options.download_subtitles:
            ydl_options["postprocessors"] = []
        try:
            with yt_dlp.YoutubeDL(ydl_options) as ydl:
                ydl.download([media.url])
        except DownloadCancelled:
            raise
        except Exception as exc:
            if cancel_event.is_set():
                raise DownloadCancelled() from exc
            info = friendly_error(exc)
            logger.warning("yt-dlp falló: %s", str(exc)[:1000])
            raise DownloadError(info.message) from exc
        if cancel_event.is_set():
            raise DownloadCancelled()
        for found_path in staging_dir.iterdir():
            if not found_path.is_file():
                continue
            suffix = found_path.suffix.lower().lstrip(".")
            if suffix in MEDIA_EXTENSIONS and not found_path.name.endswith(".part"):
                downloaded_paths.add(found_path)
        sidecars = sorted(
            [item for item in staging_dir.iterdir() if item.is_file() and item.suffix.lower().lstrip(".") in SUBTITLE_EXTENSIONS]
        )
        media_paths = sorted(
            [path for path in downloaded_paths if path.exists() and path.suffix.lower().lstrip(".") in MEDIA_EXTENSIONS],
            key=lambda item: item.stat().st_mtime,
            reverse=True,
        )
        if not media_paths:
            raise DownloadError(
                "yt-dlp no generó un archivo multimedia. Revisa el registro y vuelve a intentarlo."
            )
        return DownloadResult(
            filepaths=media_paths,
            sidecars=sidecars,
            info={"direct": False},
            direct=False,
            warnings=warnings,
        )


def choose_downloader(
    media: MediaInfo, ffmpeg: FFmpegTools, retries: int, engine: EngineSettings | None = None
) -> DirectDownloader | YtDlpDownloader:
    if media.is_direct:
        return DirectDownloader(
            retries=retries, rate_limit_kbps=engine.rate_limit_kbps if engine else 0
        )
    return YtDlpDownloader(ffmpeg, retries=retries, engine=engine)
