from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

from deep_media_downloader.core.paths import AppPaths

VALID_LANGUAGES = ("es", "en")
VALID_THEMES = ("dark",)
FILENAME_TOKENS = ("title", "author", "date", "resolution", "platform", "id")


def _clamp_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, number))


def _bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "si", "sí", "on"}
    return default


@dataclass(slots=True)
class Settings:
    output_dir: str = ""
    max_concurrent: int = 2
    retries: int = 3
    filename_template: str = "{title}"
    download_subtitles: bool = False
    write_metadata_json: bool = True
    embed_metadata: bool = True
    embed_thumbnail: bool = False
    allow_conversion: bool = False
    auto_resume: bool = False
    language: str = "es"
    theme: str = "dark"
    check_updates_on_start: bool = False
    window_width: int = 1440
    window_height: int = 900
    last_page: int = 0
    library_dir: str = ""
    confirm_remove_history: bool = True
    rate_limit_kbps: int = 0
    concurrent_fragments: int = 4
    clipboard_monitor: bool = False
    tray_notifications: bool = True
    playlist_limit: int = 500
    cookies_browser: str = ""
    cookies_file: str = ""
    smart_fallbacks: bool = True

    def __post_init__(self) -> None:
        if not self.output_dir:
            self.output_dir = ""
        self.max_concurrent = _clamp_int(self.max_concurrent, 2, 1, 6)
        self.retries = _clamp_int(self.retries, 3, 0, 10)
        self.language = self.language if self.language in VALID_LANGUAGES else "es"
        self.theme = self.theme if self.theme in VALID_THEMES else "dark"
        self.window_width = _clamp_int(self.window_width, 1440, 1100, 10000)
        self.window_height = _clamp_int(self.window_height, 900, 720, 10000)
        self.last_page = _clamp_int(self.last_page, 0, 0, 20)
        self.rate_limit_kbps = _clamp_int(self.rate_limit_kbps, 0, 0, 10_000_000)
        self.concurrent_fragments = _clamp_int(self.concurrent_fragments, 4, 1, 16)
        self.playlist_limit = _clamp_int(self.playlist_limit, 500, 1, 5000)
        browsers = ("firefox", "chrome", "edge", "brave", "opera", "vivaldi", "chromium")
        self.cookies_browser = self.cookies_browser if self.cookies_browser in browsers else ""
        self.cookies_file = str(self.cookies_file or "")
        if not self.library_dir:
            self.library_dir = self.output_dir

    def normalized(self, paths: AppPaths) -> "Settings":
        if not self.output_dir.strip():
            self.output_dir = str(paths.default_output_dir)
        else:
            self.output_dir = str(Path(self.output_dir).expanduser())
        if not self.library_dir.strip():
            self.library_dir = self.output_dir
        if not self.filename_template.strip():
            self.filename_template = "{title}"
        return self

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Settings":
        allowed = {item.name for item in fields(cls)}
        clean = {key: value for key, value in data.items() if key in allowed}
        settings = cls(**clean)
        settings.max_concurrent = _clamp_int(settings.max_concurrent, 2, 1, 6)
        settings.retries = _clamp_int(settings.retries, 3, 0, 10)
        settings.rate_limit_kbps = _clamp_int(settings.rate_limit_kbps, 0, 0, 10_000_000)
        settings.concurrent_fragments = _clamp_int(settings.concurrent_fragments, 4, 1, 16)
        settings.playlist_limit = _clamp_int(settings.playlist_limit, 500, 1, 5000)
        for name in (
            "download_subtitles",
            "write_metadata_json",
            "embed_metadata",
            "embed_thumbnail",
            "allow_conversion",
            "auto_resume",
            "check_updates_on_start",
            "confirm_remove_history",
            "clipboard_monitor",
            "tray_notifications",
            "smart_fallbacks",
        ):
            setattr(settings, name, _bool(getattr(settings, name), getattr(cls(), name)))
        return settings


class SettingsStore:
    """Persistencia JSON atómica; no guarda credenciales ni secretos."""

    def __init__(self, paths: AppPaths):
        self.paths = paths
        self._settings = self.load()

    def load(self) -> Settings:
        path = self.paths.config_file
        data: dict[str, Any] = {}
        if path.exists():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    data = raw
            except (OSError, ValueError):
                backup = path.with_suffix(".corrupt.json")
                try:
                    path.replace(backup)
                except OSError:
                    pass
        settings = Settings.from_dict(data)
        return settings.normalized(self.paths)

    def save(self, settings: Settings | None = None) -> Settings:
        if settings is not None:
            self._settings = settings
        self._settings.normalized(self.paths)
        payload = json.dumps(self._settings.to_dict(), ensure_ascii=False, indent=2)
        path = self.paths.config_file
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix="config-", suffix=".json", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            try:
                os.unlink(temporary)
            except OSError:
                pass
        return self._settings

    @property
    def settings(self) -> Settings:
        return self._settings

    def update(self, **changes: Any) -> Settings:
        current = self._settings.to_dict()
        current.update(changes)
        self._settings = Settings.from_dict(current).normalized(self.paths)
        return self.save()
