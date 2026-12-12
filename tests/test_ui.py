from __future__ import annotations

from pathlib import Path

from deep_media_downloader.core.config import SettingsStore
from deep_media_downloader.core.database import Database
from deep_media_downloader.core.paths import AppPaths
from deep_media_downloader.ui import icons, theme
from deep_media_downloader.ui.context import AppContext
from deep_media_downloader.ui.main_window import MainWindow


def _paths(tmp_path: Path, tools) -> AppPaths:
    paths = AppPaths(
        data_dir=tmp_path / "data",
        config_file=tmp_path / "data" / "config.json",
        database_file=tmp_path / "data" / "history.sqlite3",
        logs_dir=tmp_path / "data" / "logs",
        cache_dir=tmp_path / "data" / "cache",
        thumbnails_dir=tmp_path / "data" / "cache" / "thumbnails",
        temp_dir=tmp_path / "data" / "temp",
        default_output_dir=tmp_path / "salida",
        ffmpeg=tools.ffmpeg,
        ffprobe=tools.ffprobe,
    )
    paths.ensure_dirs()
    return paths


def test_theme_and_icons_load() -> None:
    stylesheet = theme.build_stylesheet()
    assert theme.BG in stylesheet
    assert theme.CYAN in stylesheet
    assert theme.MAGENTA in stylesheet
    assert not icons.app_icon().isNull()
    assert not icons.brand_pixmap(64).isNull()
    assert not icons.svg_pixmap("download", 24, theme.CYAN).isNull()


def test_main_window_navigation_and_settings_validation(qtbot, qapp, tools, tmp_path: Path) -> None:
    theme.apply_theme(qapp)
    paths = _paths(tmp_path, tools)
    context = AppContext(paths, SettingsStore(paths), Database(paths.database_file))
    window = MainWindow(context)
    qtbot.addWidget(window)
    window.show()
    qapp.processEvents()
    assert window.stack.count() == 6
    for index, key in enumerate(window.PAGE_ORDER):
        window.show_page(index)
        qapp.processEvents()
        assert window.stack.currentWidget() is window.pages[key]
        assert window.header_title.text()
    window.show_page("system")
    assert "Sistema" in window.header_title.text()
    window.show_page("settings")
    window.settings_page.template_edit.setText("carpeta/archivo")
    window.settings_page.save()
    assert window.settings_page.notice.isVisible()
    window.notify("Mensaje de prueba", "success")
    assert window.toast.isVisible()
    window.close()
    qapp.processEvents()
