from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from deep_media_downloader.core.paths import resource_path
from deep_media_downloader.ui import theme


def _render_svg(relative: str, size: int, dpr: float = 2.0) -> QPixmap:
    path = resource_path(relative)
    pixmap = QPixmap(int(size * dpr), int(size * dpr))
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(str(path))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(dpr)
    return pixmap


def svg_pixmap(name: str, size: int = 20, color: str | None = None) -> QPixmap:
    pixmap = _render_svg(f"icons/{name}.svg", size)
    if color:
        painter = QPainter(pixmap)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(pixmap.rect(), QColor(color))
        painter.end()
    return pixmap


def icon(name: str, size: int = 20, color: str | None = None) -> QIcon:
    return QIcon(svg_pixmap(name, size, color))


def brand_pixmap(size: int = 44) -> QPixmap:
    return _render_svg("brand/logo.svg", size, dpr=2.0)


def app_icon() -> QIcon:
    icon_value = QIcon()
    ico = resource_path("brand/app.ico")
    if ico.exists():
        icon_value.addFile(str(ico))
        return icon_value
    for size in (16, 24, 32, 48, 64, 128, 256):
        pixmap = _render_svg("brand/logo.svg", size, dpr=1.0)
        icon_value.addPixmap(pixmap)
    return icon_value


def colorize_pixmap(pixmap: QPixmap, color: str) -> QPixmap:
    copy = QPixmap(pixmap)
    painter = QPainter(copy)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(copy.rect(), QColor(color))
    painter.end()
    return copy


def nav_icon(name: str, active: bool = False) -> QIcon:
    return icon(name, 20, theme.CYAN if active else theme.MUTED)
