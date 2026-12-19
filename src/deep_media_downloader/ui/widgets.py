from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPaintEvent, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from deep_media_downloader.ui import icons, theme


class Card(QFrame):
    def __init__(self, parent: QWidget | None = None, *, variant: str = "true", margins: tuple[int, int, int, int] = (20, 20, 20, 20)):
        super().__init__(parent)
        self.setProperty("card", variant)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*margins)
        layout.setSpacing(14)
        self.body = layout


class SectionTitle(QLabel):
    def __init__(self, text: str, parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setProperty("role", "sectionTitle")


class CardTitle(QLabel):
    def __init__(self, text: str, parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setProperty("role", "cardTitle")


class MutedLabel(QLabel):
    def __init__(self, text: str = "", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setProperty("role", "muted")
        self.setWordWrap(True)


class Caption(QLabel):
    def __init__(self, text: str = "", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setProperty("role", "caption")
        self.setWordWrap(True)


class Badge(QLabel):
    def __init__(self, text: str = "", kind: str = "muted", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setProperty("badge", kind)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

    def set_kind(self, kind: str, text: str | None = None) -> None:
        if text is not None:
            self.setText(text)
        self.setProperty("badge", kind)
        self.style().unpolish(self)
        self.style().polish(self)


def make_button(text: str, *, icon_name: str | None = None, variant: str = "", tooltip: str = "") -> QPushButton:
    button = QPushButton(text)
    if icon_name:
        button.setIcon(icons.icon(icon_name, 18, theme.TEXT if variant != "primary" else "#041016"))
        button.setIconSize(QSize(18, 18))
    if variant:
        button.setProperty("variant", variant)
    if tooltip:
        button.setToolTip(tooltip)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def icon_button(icon_name: str, tooltip: str, *, color: str = theme.MUTED, size: int = 34) -> QPushButton:
    button = QPushButton()
    button.setProperty("variant", "icon")
    button.setIcon(icons.icon(icon_name, 18, color))
    button.setIconSize(QSize(18, 18))
    button.setFixedSize(size, size)
    button.setToolTip(tooltip)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


class NavButton(QPushButton):
    def __init__(self, icon_name: str, text: str, parent: QWidget | None = None):
        super().__init__(text, parent)
        self._icon_name = icon_name
        self.setObjectName("NavButton")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(QSize(20, 20))
        self.setMinimumHeight(44)
        self.setIcon(icons.nav_icon(icon_name, False))
        self.setProperty("active", False)

    def set_active(self, active: bool) -> None:
        self.setChecked(active)
        self.setProperty("active", bool(active))
        self.setIcon(icons.nav_icon(self._icon_name, active))
        self.style().unpolish(self)
        self.style().polish(self)


class EmptyState(QWidget):
    def __init__(
        self,
        icon_name: str,
        title: str,
        body: str,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 40, 20, 40)
        layout.setSpacing(12)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label = QLabel()
        icon_label.setPixmap(icons.svg_pixmap(icon_name, 42, theme.CYAN))
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title = QLabel(title)
        self.title.setProperty("role", "sectionTitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.body = MutedLabel(body)
        self.body.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.body.setMaximumWidth(520)
        layout.addWidget(icon_label, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.title)
        layout.addWidget(self.body)
        self.actions_layout = QHBoxLayout()
        self.actions_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addLayout(self.actions_layout)


class NoticeBox(QFrame):
    def __init__(self, kind: str = "info", text: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        if kind == "error":
            self.setProperty("errorBox", True)
            color = theme.ERROR
            icon_name = "alert"
        elif kind == "warning":
            self.setProperty("warningBox", True)
            color = theme.WARNING
            icon_name = "alert"
        else:
            self.setProperty("accent", True)
            color = theme.CYAN
            icon_name = "info"
        self._kind = kind
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)
        self.icon = QLabel()
        self.icon.setPixmap(icons.svg_pixmap(icon_name, 18, color))
        self.text = QLabel(text)
        self.text.setWordWrap(True)
        self.text.setProperty("role", "muted" if kind == "info" else kind)
        layout.addWidget(self.icon, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addWidget(self.text, 1)
        self.setVisible(bool(text))

    def set_text(self, text: str) -> None:
        self.text.setText(text)
        self.setVisible(bool(text))


class ThumbnailView(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self._placeholder = "SIN MINIATURA"
        self.setMinimumHeight(180)
        self.setMaximumHeight(280)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, False)

    def set_image(self, path: str | Path | None) -> None:
        self._pixmap = None
        if path:
            candidate = QPixmap(str(path))
            if not candidate.isNull():
                self._pixmap = candidate
        self.update()

    def clear(self) -> None:
        self._pixmap = None
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.rect().adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 12, 12)
        painter.fillPath(path, QColor(theme.PANEL_DARK))
        painter.setClipPath(path)
        if self._pixmap and not self._pixmap.isNull():
            scaled = self._pixmap.scaled(
                rect.size(),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            x = rect.center().x() - scaled.width() // 2
            y = rect.center().y() - scaled.height() // 2
            painter.drawPixmap(x, y, scaled)
            overlay = QColor(5, 11, 17, 30)
            painter.fillRect(rect, overlay)
        else:
            logo = icons.brand_pixmap(64)
            painter.drawPixmap(rect.center().x() - 32, rect.center().y() - 44, logo)
            painter.setPen(QColor(theme.MUTED))
            font = QFont(theme.FONT_FAMILY, 8)
            font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
            painter.setFont(font)
            painter.drawText(
                rect.adjusted(0, 44, 0, 0),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                self._placeholder,
            )
        painter.setClipping(False)
        painter.setPen(QColor(theme.BORDER))
        painter.drawPath(path)
        painter.end()


class Separator(QFrame):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedHeight(1)
        self.setStyleSheet(f"background: {theme.BORDER_SOFT}; border: none;")


class StatTile(QFrame):
    def __init__(self, label: str, value: str = "0", accent: str = theme.TEXT, parent: QWidget | None = None):
        super().__init__(parent)
        self.setProperty("card", "dark")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(4)
        self.value_label = QLabel(value)
        self.value_label.setProperty("role", "metricSmall")
        self.value_label.setStyleSheet(f"color: {accent}; font-size: 17pt; font-weight: 600;")
        self.caption_label = Caption(label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.caption_label)

    def set_value(self, value: str) -> None:
        self.value_label.setText(value)
