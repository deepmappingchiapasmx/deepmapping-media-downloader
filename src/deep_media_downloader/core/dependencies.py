from __future__ import annotations

import json
import os
import platform
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import requests

from deep_media_downloader import __version__
from deep_media_downloader.core.config import Settings
from deep_media_downloader.core.engine_update import version_key
from deep_media_downloader.core.ffmpeg_tools import FFmpegTools
from deep_media_downloader.core.logging_setup import get_logger
from deep_media_downloader.core.paths import AppPaths

logger = get_logger("dependencies")


@dataclass(slots=True)
class UpdateInfo:
    name: str
    current: str
    latest: str
    source: str
    url: str
    status: str = "unknown"
    detail: str = ""


@dataclass(slots=True)
class SystemStatus:
    app_version: str
    python_version: str
    qt_version: str
    pyside_version: str
    ytdlp_version: str
    ffmpeg_version: str
    ffprobe_version: str
    ffmpeg_path: str
    ffprobe_path: str
    data_dir: str
    output_dir: str
    os_name: str
    architecture: str
    frozen: bool
    dependencies_ok: bool
    details: dict[str, Any] = field(default_factory=dict)
    deno_version: str = "No disponible"
    deno_path: str = ""
    engine_source: str = "empaquetado"
    ejs_version: str = "No disponible"

    def to_dict(self) -> dict[str, Any]:
        return {
            "app_version": self.app_version,
            "python_version": self.python_version,
            "qt_version": self.qt_version,
            "pyside_version": self.pyside_version,
            "ytdlp_version": self.ytdlp_version,
            "ffmpeg_version": self.ffmpeg_version,
            "ffprobe_version": self.ffprobe_version,
            "ffmpeg_path": self.ffmpeg_path,
            "ffprobe_path": self.ffprobe_path,
            "data_dir": self.data_dir,
            "output_dir": self.output_dir,
            "os_name": self.os_name,
            "architecture": self.architecture,
            "frozen": self.frozen,
            "dependencies_ok": self.dependencies_ok,
            "details": self.details,
            "deno_version": self.deno_version,
            "deno_path": self.deno_path,
            "engine_source": self.engine_source,
            "ejs_version": self.ejs_version,
        }


def _first_line(value: str) -> str:
    return value.splitlines()[0].strip() if value.strip() else "No disponible"


def _ytdlp_version() -> str:
    try:
        import yt_dlp.version

        return str(yt_dlp.version.__version__)
    except Exception:
        return "No disponible"


def _pyside_version() -> str:
    try:
        import PySide6

        return str(PySide6.__version__)
    except Exception:
        return "No disponible"


def _qt_version() -> str:
    try:
        from PySide6.QtCore import qVersion

        return str(qVersion())
    except Exception:
        return "No disponible"


def _ejs_version() -> str:
    try:
        import yt_dlp_ejs  # noqa: F401

        version = getattr(yt_dlp_ejs, "version", None) or getattr(yt_dlp_ejs, "__version__", None)
        if version:
            return str(getattr(version, "version", version))
        from importlib.metadata import version as dist_version

        return dist_version("yt-dlp-ejs")
    except Exception:
        return "No disponible"


def deno_version(path: Path | None) -> str:
    if not path or not Path(path).is_file():
        return "No disponible"
    import subprocess

    try:
        completed = subprocess.run(
            [str(path), "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            creationflags=0x08000000 if os.name == "nt" else 0,
        )
        first = (completed.stdout or "").splitlines()
        return first[0].strip() if first else "No disponible"
    except (OSError, subprocess.SubprocessError):
        return "No disponible"


class DependencyService:
    def __init__(self, paths: AppPaths, tools: FFmpegTools, settings: Settings, engine_updater=None):
        self.paths = paths
        self.tools = tools
        self.settings = settings
        self.engine_updater = engine_updater
        self._deno_cache: tuple[str, str] | None = None

    def _deno(self) -> str:
        path = str(self.paths.deno or "")
        if self._deno_cache is None or self._deno_cache[0] != path:
            self._deno_cache = (path, deno_version(self.paths.deno))
        return self._deno_cache[1]

    def status(self) -> SystemStatus:
        ffmpeg_version = _first_line(self.tools.version("ffmpeg"))
        ffprobe_version = _first_line(self.tools.version("ffprobe"))
        dependencies_ok = bool(self.paths.ffmpeg and self.paths.ffprobe and self.tools.available)
        return SystemStatus(
            app_version=__version__,
            python_version=platform.python_version(),
            qt_version=_qt_version(),
            pyside_version=_pyside_version(),
            ytdlp_version=_ytdlp_version(),
            ffmpeg_version=ffmpeg_version,
            ffprobe_version=ffprobe_version,
            ffmpeg_path=str(self.paths.ffmpeg or ""),
            ffprobe_path=str(self.paths.ffprobe or ""),
            data_dir=str(self.paths.data_dir),
            output_dir=str(self.settings.output_dir),
            os_name=f"{platform.system()} {platform.release()}",
            architecture=platform.machine(),
            frozen=bool(getattr(sys, "frozen", False)),
            dependencies_ok=dependencies_ok,
            deno_version=self._deno(),
            deno_path=str(self.paths.deno or ""),
            engine_source=(
                "actualizado" if self.engine_updater is not None and self.engine_updater.active_version else "empaquetado"
            ),
            ejs_version=_ejs_version(),
            details={
                "executable": sys.executable,
                "config_file": str(self.paths.config_file),
                "database_file": str(self.paths.database_file),
                "logs_dir": str(self.paths.logs_dir),
                "cache_dir": str(self.paths.cache_dir),
                "default_output_dir": str(self.paths.default_output_dir),
            },
        )

    def diagnostics(self) -> str:
        status = self.status()
        lines = [
            "DEEP MEDIA DOWNLOADER — DIAGNÓSTICO",
            f"Aplicación: {status.app_version}",
            f"Python: {status.python_version}",
            f"Qt: {status.qt_version}",
            f"PySide6: {status.pyside_version}",
            f"yt-dlp: {status.ytdlp_version} ({status.engine_source})",
            f"yt-dlp-ejs: {status.ejs_version}",
            f"Deno (JavaScript para YouTube): {status.deno_version}",
            f"Deno ruta: {status.deno_path or 'no encontrado'}",
            f"FFmpeg: {status.ffmpeg_version}",
            f"FFprobe: {status.ffprobe_version}",
            f"FFmpeg ruta: {status.ffmpeg_path}",
            f"FFprobe ruta: {status.ffprobe_path}",
            f"Sistema: {status.os_name} ({status.architecture})",
            f"Empaquetado: {'sí' if status.frozen else 'no'}",
            f"Datos: {status.data_dir}",
            f"Salida: {status.output_dir}",
            f"Dependencias: {'OK' if status.dependencies_ok else 'INCOMPLETAS'}",
        ]
        return "\n".join(lines)

    def check_updates(self, timeout: float = 20) -> list[UpdateInfo]:
        results: list[UpdateInfo] = [
            UpdateInfo(
                name="Deep Media Downloader",
                current=__version__,
                latest=__version__,
                source="Canal de actualización no configurado",
                url="",
                status="unknown",
                detail="La versión instalada se muestra correctamente. No hay un canal remoto firmado configurado.",
            )
        ]
        current_ytdlp = _ytdlp_version()
        try:
            response = requests.get(
                "https://pypi.org/pypi/yt-dlp/json",
                timeout=timeout,
                headers={"User-Agent": f"DeepMediaDownloader/{__version__}"},
            )
            response.raise_for_status()
            latest = str(((response.json() or {}).get("info") or {}).get("version", ""))
            # Las etiquetas pueden llevar ceros (2026.09.26) y la versión no
            # (2026.9.26): se comparan numéricamente, nunca como texto.
            newer = bool(latest) and version_key(latest) > version_key(current_ytdlp)
            results.append(
                UpdateInfo(
                    name="yt-dlp (motor de descargas)",
                    current=current_ytdlp,
                    latest=latest or "No disponible",
                    source="PyPI oficial de yt-dlp",
                    url="https://github.com/yt-dlp/yt-dlp/releases/latest",
                    status="update" if newer else "current",
                    detail=(
                        "Hay una versión nueva: usa «Actualizar motor» en esta página."
                        if newer
                        else "El motor está al día."
                    ),
                )
            )
        except Exception as exc:
            results.append(
                UpdateInfo(
                    name="yt-dlp (motor de descargas)",
                    current=current_ytdlp,
                    latest="No comprobado",
                    source="PyPI oficial de yt-dlp",
                    url="https://github.com/yt-dlp/yt-dlp/releases/latest",
                    status="error",
                    detail=f"No se pudo consultar: {exc.__class__.__name__}",
                )
            )
        ffmpeg_version = _first_line(self.tools.version("ffmpeg"))
        ffprobe_version = _first_line(self.tools.version("ffprobe"))
        dependencies_ok = bool(self.paths.ffmpeg and self.paths.ffprobe and self.tools.available)
        return SystemStatus(
            app_version=__version__,
            python_version=platform.python_version(),
            qt_version=_qt_version(),
            pyside_version=_pyside_version(),
            ytdlp_version=_ytdlp_version(),
            ffmpeg_version=ffmpeg_version,
            ffprobe_version=ffprobe_version,
            ffmpeg_path=str(self.paths.ffmpeg or ""),
            ffprobe_path=str(self.paths.ffprobe or ""),
            data_dir=str(self.paths.data_dir),
            output_dir=str(self.settings.output_dir),
            os_name=f"{platform.system()} {platform.release()}",
            architecture=platform.machine(),
            frozen=bool(getattr(sys, "frozen", False)),
            dependencies_ok=dependencies_ok,
            deno_version=self._deno(),
            deno_path=str(self.paths.deno or ""),
            engine_source=(
                "actualizado" if self.engine_updater is not None and self.engine_updater.active_version else "empaquetado"
            ),
            ejs_version=_ejs_version(),
            details={
                "executable": sys.executable,
                "config_file": str(self.paths.config_file),
                "database_file": str(self.paths.database_file),
                "logs_dir": str(self.paths.logs_dir),
                "cache_dir": str(self.paths.cache_dir),
                "default_output_dir": str(self.paths.default_output_dir),
            },
        )

    def diagnostics(self) -> str:
        status = self.status()
        lines = [
            "DEEP MEDIA DOWNLOADER — DIAGNÓSTICO",
            f"Aplicación: {status.app_version}",
            f"Python: {status.python_version}",
            f"Qt: {status.qt_version}",
            f"PySide6: {status.pyside_version}",
            f"yt-dlp: {status.ytdlp_version} ({status.engine_source})",
            f"yt-dlp-ejs: {status.ejs_version}",
            f"Deno (JavaScript para YouTube): {status.deno_version}",
            f"Deno ruta: {status.deno_path or 'no encontrado'}",
            f"FFmpeg: {status.ffmpeg_version}",
            f"FFprobe: {status.ffprobe_version}",
            f"FFmpeg ruta: {status.ffmpeg_path}",
            f"FFprobe ruta: {status.ffprobe_path}",
            f"Sistema: {status.os_name} ({status.architecture})",
            f"Empaquetado: {'sí' if status.frozen else 'no'}",
            f"Datos: {status.data_dir}",
            f"Salida: {status.output_dir}",
            f"Dependencias: {'OK' if status.dependencies_ok else 'INCOMPLETAS'}",
        ]
        return "\n".join(lines)

    def check_updates(self, timeout: float = 20) -> list[UpdateInfo]:
        results: list[UpdateInfo] = [
            UpdateInfo(
                name="Deep Media Downloader",
                current=__version__,
                latest=__version__,
                source="Canal de actualización no configurado",
                url="",
                status="unknown",
                detail="La versión instalada se muestra correctamente. No hay un canal remoto firmado configurado.",
            )
        ]
        current_ytdlp = _ytdlp_version()
        try:
            response = requests.get(
                "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest",
                timeout=timeout,
                headers={
                    "User-Agent": f"DeepMediaDownloader/{__version__}",
                    "Accept": "application/vnd.github+json",
                },
            )
            response.raise_for_status()
            latest = str((response.json() or {}).get("tag_name", "")).lstrip("v")
            results.append(
                UpdateInfo(
                    name="yt-dlp",
                    current=current_ytdlp,
                    latest=latest or "No disponible",
                    source="GitHub oficial de yt-dlp",
                    url="https://github.com/yt-dlp/yt-dlp/releases/latest",
                    status="update" if latest and latest != current_ytdlp else "current",
                    detail="La actualización es manual y verificable desde la release oficial.",
                )
            )
        except Exception as exc:
            results.append(
                UpdateInfo(
                    name="yt-dlp",
                    current=current_ytdlp,
                    latest="No comprobado",
                    source="GitHub oficial de yt-dlp",
                    url="https://github.com/yt-dlp/yt-dlp/releases/latest",
                    status="error",
                    detail=f"No se pudo consultar: {exc.__class__.__name__}",
                )
            )
        ffmpeg_version = _first_line(self.tools.version("ffmpeg"))
        try:
            response = requests.get(
                "https://www.gyan.dev/ffmpeg/builds/release-version",
                timeout=timeout,
                headers={"User-Agent": f"DeepMediaDownloader/{__version__}"},
            )
            response.raise_for_status()
            latest_ffmpeg = response.text.strip().splitlines()[0]
            current_match = re.search(r"ffmpeg version ([^\s-]+)", ffmpeg_version)
            current_number = current_match.group(1) if current_match else ffmpeg_version
            ffmpeg_newer = version_key(latest_ffmpeg) > version_key(current_number)
            results.append(
                UpdateInfo(
                    name="FFmpeg / FFprobe",
                    current=current_number,
                    latest=latest_ffmpeg,
                    source="gyan.dev (builds oficiales para Windows)",
                    url="https://www.gyan.dev/ffmpeg/builds/",
                    status="update" if ffmpeg_newer else "current",
                    detail="La aplicación no sustituye binarios automáticamente; la actualización requiere verificación explícita.",
                )
            )
        except Exception as exc:
            results.append(
                UpdateInfo(
                    name="FFmpeg / FFprobe",
                    current=ffmpeg_version,
                    latest="No comprobado",
                    source="gyan.dev (builds oficiales para Windows)",
                    url="https://www.gyan.dev/ffmpeg/builds/",
                    status="error",
                    detail=f"No se pudo consultar: {exc.__class__.__name__}",
                )
            )
        return results
