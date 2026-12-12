from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from deep_media_downloader import APP_DISPLAY_NAME

APP_FOLDER_NAME = "DeepMediaDownloader"
PACKAGE_DIR = Path(__file__).resolve().parent.parent
SOURCE_ROOT = PACKAGE_DIR.parent.parent


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def executable_dir() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return SOURCE_ROOT


def _meipass() -> Path | None:
    value = getattr(sys, "_MEIPASS", None)
    return Path(value) if value else None


def resource_path(relative: str) -> Path:
    """Devuelve un recurso empaquetado, compatible con desarrollo y PyInstaller."""
    candidates: list[Path] = []
    meipass = _meipass()
    if meipass:
        candidates.extend(
            [
                meipass / "deep_media_downloader" / "resources" / relative,
                meipass / "resources" / relative,
            ]
        )
    candidates.append(PACKAGE_DIR / "resources" / relative)
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[-1]


def find_tool(name: str) -> Path | None:
    """Localiza ffmpeg/ffprobe empaquetado o instalado en el sistema."""
    exe_name = f"{name}.exe" if os.name == "nt" else name
    bases: list[Path] = []
    if is_frozen():
        bases.append(executable_dir())
    bases.append(SOURCE_ROOT)
    meipass = _meipass()
    if meipass:
        bases.append(meipass)
    for base in bases:
        for rel in (
            Path("tools") / "ffmpeg" / "bin" / exe_name,
            Path("ffmpeg") / "bin" / exe_name,
            Path("bin") / exe_name,
        ):
            candidate = base / rel
            if candidate.is_file():
                return candidate
    import shutil

    found = shutil.which(name)
    return Path(found) if found else None


def find_deno() -> Path | None:
    """Localiza Deno (motor JavaScript que yt-dlp necesita para YouTube).

    Orden: copia empaquetada en ``tools/deno``, el directorio ``Scripts`` del
    entorno Python (``pip install deno``) y, por último, el PATH.
    """
    exe_name = "deno.exe" if os.name == "nt" else "deno"
    bases: list[Path] = []
    if is_frozen():
        bases.append(executable_dir())
    bases.append(SOURCE_ROOT)
    meipass = _meipass()
    if meipass:
        bases.append(meipass)
    for base in bases:
        for rel in (Path("tools") / "deno" / exe_name, Path("deno") / exe_name):
            candidate = base / rel
            if candidate.is_file():
                return candidate
    if not is_frozen():
        try:
            import sysconfig

            scripts = Path(sysconfig.get_path("scripts")) / exe_name
            if scripts.is_file():
                return scripts
        except (KeyError, OSError):
            pass
        sibling = Path(sys.executable).resolve().parent / exe_name
        if sibling.is_file():
            return sibling
    import shutil

    found = shutil.which("deno")
    return Path(found) if found else None


def _default_downloads_dir() -> Path:
    downloads = Path.home() / "Downloads"
    if not downloads.exists():
        downloads = Path.home() / "Descargas"
    return downloads / APP_FOLDER_NAME


def _writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _is_portable() -> bool:
    if os.environ.get("DMD_PORTABLE", "").strip() in {"1", "true", "yes"}:
        return True
    flag = executable_dir() / "portable.flag"
    return flag.is_file()


def resolve_data_dir() -> Path:
    override = os.environ.get("DMD_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    if _is_portable():
        portable = executable_dir() / "data"
        if _writable(portable):
            return portable
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / APP_FOLDER_NAME
    return Path.home() / f".{APP_FOLDER_NAME.lower()}"


@dataclass(slots=True)
class AppPaths:
    data_dir: Path
    config_file: Path
    database_file: Path
    logs_dir: Path
    cache_dir: Path
    thumbnails_dir: Path
    temp_dir: Path
    default_output_dir: Path
    ffmpeg: Path | None
    ffprobe: Path | None
    deno: Path | None = None

    @property
    def runtime_dir(self) -> Path:
        """Carpeta donde se instalan actualizaciones del motor yt-dlp."""
        return self.data_dir / "runtime"

    @classmethod
    def create(cls) -> "AppPaths":
        data = resolve_data_dir()
        paths = cls(
            data_dir=data,
            config_file=data / "config.json",
            database_file=data / "history.sqlite3",
            logs_dir=data / "logs",
            cache_dir=data / "cache",
            thumbnails_dir=data / "cache" / "thumbnails",
            temp_dir=data / "temp",
            default_output_dir=_default_downloads_dir(),
            ffmpeg=find_tool("ffmpeg"),
            ffprobe=find_tool("ffprobe"),
            deno=find_deno(),
        )
        paths.ensure_dirs()
        return paths

    def ensure_dirs(self) -> None:
        for directory in (
            self.data_dir,
            self.logs_dir,
            self.cache_dir,
            self.thumbnails_dir,
            self.temp_dir,
            self.default_output_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)

    @property
    def app_name(self) -> str:
        return APP_DISPLAY_NAME
