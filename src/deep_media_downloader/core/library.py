from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from deep_media_downloader.core.database import Database
from deep_media_downloader.core.ffmpeg_tools import FFmpegTools, ProbeResult
from deep_media_downloader.core.logging_setup import get_logger
from deep_media_downloader.core.models import human_duration, human_size

logger = get_logger("library")

LIBRARY_EXTENSIONS = {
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
SKIP_DIRS = {".dmd_staging", "__pycache__", ".git", ".venv", "build", "dist"}


@dataclass(slots=True)
class LibraryItem:
    path: str
    name: str
    size: int
    mtime: float
    duration: float | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    video_codec: str = ""
    audio_codec: str = ""
    container: str = ""
    has_video: bool = False
    has_audio: bool = False
    error: str = ""

    @property
    def size_label(self) -> str:
        return human_size(self.size)

    @property
    def duration_label(self) -> str:
        return human_duration(self.duration)

    @property
    def resolution_label(self) -> str:
        if self.width and self.height:
            return f"{self.width}×{self.height}"
        return "—"

    @property
    def type_label(self) -> str:
        if self.has_video and self.has_audio:
            return "Vídeo + audio"
        if self.has_video:
            return "Vídeo"
        if self.has_audio:
            return "Audio"
        return "Desconocido"

    @property
    def summary(self) -> str:
        parts = [self.type_label, self.resolution_label, self.duration_label]
        if self.video_codec:
            parts.append(self.video_codec.upper())
        if self.audio_codec:
            parts.append(self.audio_codec.upper())
        return " · ".join(part for part in parts if part and part != "—")


ScanProgress = Callable[[int, int, str], None]


class LibraryService:
    def __init__(self, database: Database, tools: FFmpegTools):
        self.database = database
        self.tools = tools

    def scan(
        self,
        directory: Path,
        *,
        cancel_event: threading.Event | None = None,
        progress_cb: ScanProgress | None = None,
    ) -> tuple[list[LibraryItem], list[str]]:
        directory = Path(directory)
        if not directory.is_dir():
            raise FileNotFoundError(f"La carpeta de biblioteca no existe: {directory}")
        files: list[Path] = []
        for root, dirs, filenames in os.walk(directory):
            if cancel_event is not None and cancel_event.is_set():
                break
            dirs[:] = [name for name in dirs if name.lower() not in SKIP_DIRS and not name.startswith(".")]
            for filename in filenames:
                path = Path(root) / filename
                if path.suffix.lower().lstrip(".") in LIBRARY_EXTENSIONS:
                    files.append(path)
        items: list[LibraryItem] = []
        errors: list[str] = []
        total = len(files)
        existing: set[str] = set()
        for index, path in enumerate(files, start=1):
            if cancel_event is not None and cancel_event.is_set():
                break
            if progress_cb:
                progress_cb(index, total, path.name)
            try:
                stat = path.stat()
            except OSError:
                continue
            existing.add(str(path))
            cached = self.database.library_get(str(path), stat.st_size, stat.st_mtime)
            if cached:
                item = LibraryItem(
                    path=str(path),
                    name=path.name,
                    size=stat.st_size,
                    mtime=stat.st_mtime,
                    duration=cached.get("duration"),
                    width=cached.get("width"),
                    height=cached.get("height"),
                    fps=cached.get("fps"),
                    video_codec=cached.get("video_codec", ""),
                    audio_codec=cached.get("audio_codec", ""),
                    container=cached.get("container", ""),
                    has_video=bool(cached.get("has_video")),
                    has_audio=bool(cached.get("has_audio")),
                    error=cached.get("error", ""),
                )
                items.append(item)
                continue
            try:
                probe = self.tools.probe(path, timeout=60)
                item = self._item_from_probe(path, stat.st_size, stat.st_mtime, probe)
                self.database.library_put(
                    str(path),
                    stat.st_size,
                    stat.st_mtime,
                    {
                        "duration": item.duration,
                        "width": item.width,
                        "height": item.height,
                        "fps": item.fps,
                        "video_codec": item.video_codec,
                        "audio_codec": item.audio_codec,
                        "container": item.container,
                        "has_video": item.has_video,
                        "has_audio": item.has_audio,
                        "error": item.error,
                    },
                )
            except Exception as exc:
                message = f"{path.name}: {exc}"
                errors.append(message)
                item = LibraryItem(
                    path=str(path),
                    name=path.name,
                    size=stat.st_size,
                    mtime=stat.st_mtime,
                    error=str(exc),
                )
            items.append(item)
        if cancel_event is None or not cancel_event.is_set():
            try:
                self.database.library_prune(existing)
            except Exception:
                logger.exception("No se pudo podar la caché de la biblioteca")
        return items, errors

    @staticmethod
    def _item_from_probe(path: Path, size: int, mtime: float, probe: ProbeResult) -> LibraryItem:
        video = probe.video
        audio = probe.audio
        return LibraryItem(
            path=str(path),
            name=path.name,
            size=size,
            mtime=mtime,
            duration=probe.duration,
            width=video.width if video else None,
            height=video.height if video else None,
            fps=video.fps if video else None,
            video_codec=video.codec_name if video else "",
            audio_codec=audio.codec_name if audio else "",
            container=probe.format_name,
            has_video=probe.has_video,
            has_audio=probe.has_audio,
        )
