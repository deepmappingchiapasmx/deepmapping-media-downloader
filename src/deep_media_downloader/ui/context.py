from __future__ import annotations

from dataclasses import dataclass

from deep_media_downloader.core.config import Settings, SettingsStore
from deep_media_downloader.core.database import Database
from deep_media_downloader.core.dependencies import DependencyService
from deep_media_downloader.core.engine import engine_from
from deep_media_downloader.core.engine_update import EngineUpdater
from deep_media_downloader.core.ffmpeg_tools import FFmpegTools
from deep_media_downloader.core.i18n import set_language
from deep_media_downloader.core.library import LibraryService
from deep_media_downloader.core.media_analyzer import MediaAnalyzer, ThumbnailCache
from deep_media_downloader.core.paths import AppPaths
from deep_media_downloader.core.plugins import PluginManager
from deep_media_downloader.core.queue_manager import QueueManager


class AppContext:
    """Servicios compartidos por la ventana principal y sus páginas."""

    def __init__(
        self,
        paths: AppPaths,
        settings_store: SettingsStore,
        database: Database,
        engine_updater: EngineUpdater | None = None,
    ):
        self.paths = paths
        self.settings_store = settings_store
        self.database = database
        self.engine_updater = engine_updater or EngineUpdater(paths.runtime_dir)
        self.tools = FFmpegTools(paths.ffmpeg, paths.ffprobe)
        self.analyzer = MediaAnalyzer(
            self.tools,
            ThumbnailCache(paths.thumbnails_dir),
            engine=engine_from(paths, settings_store.settings),
        )
        self.library = LibraryService(database, self.tools)
        self.plugins = PluginManager()
        self.plugins.load_builtin()
        self.queue = QueueManager(
            database=database,
            paths=paths,
            settings=settings_store.settings,
            tools=self.tools,
            analyzer=self.analyzer,
            plugins=self.plugins,
        )
        self.dependencies = DependencyService(
            paths, self.tools, settings_store.settings, engine_updater=self.engine_updater
        )
        set_language(settings_store.settings.language)

    @property
    def settings(self) -> Settings:
        return self.settings_store.settings

    def apply_settings(self, settings: Settings) -> Settings:
        saved = self.settings_store.save(settings)
        self.queue.settings = saved
        self.queue.set_max_concurrent(saved.max_concurrent)
        self.dependencies.settings = saved
        # Sesión del navegador y demás ajustes del motor también para el análisis.
        self.analyzer.engine = engine_from(self.paths, saved)
        set_language(saved.language)
        return saved

    def shutdown(self) -> None:
        self.queue.shutdown()
