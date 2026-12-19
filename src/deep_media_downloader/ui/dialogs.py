"""Diálogos para añadir varias descargas: listas/canales y lotes de URLs."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from deep_media_downloader.core.models import (
    AUDIO_FORMATS,
    VIDEO_CONTAINERS,
    PlaylistEntry,
    PlaylistInfo,
    human_duration,
)
from deep_media_downloader.core.security import extract_urls
from deep_media_downloader.ui import theme
from deep_media_downloader.ui.widgets import Caption, CardTitle, make_button

MODE_CHOICES = (
    ("video_audio", "Vídeo + audio"),
    ("video", "Solo vídeo"),
    ("audio", "Solo audio"),
)
VIDEO_QUALITY_CHOICES = (
    ("auto", "Mejor disponible"),
    ("2160", "Hasta 4K"),
    ("1440", "Hasta 1440p"),
    ("1080", "Hasta 1080p"),
    ("720", "Hasta 720p"),
    ("480", "Hasta 480p"),
    ("360", "Hasta 360p"),
)
AUDIO_QUALITY_CHOICES = (("auto", "Mejor disponible"),)


class BatchOptionsWidget(QWidget):
    """Modo, calidad máxima y formato comunes a todos los elementos."""

    def __init__(self, mode: str = "video_audio", container: str = "auto", parent: QWidget | None = None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        self.mode_combo = QComboBox()
        for key, label in MODE_CHOICES:
            self.mode_combo.addItem(label, key)
        self.quality_combo = QComboBox()
        self.format_combo = QComboBox()
        for title, widget in (("Modo", self.mode_combo), ("Calidad", self.quality_combo), ("Formato", self.format_combo)):
            column = QVBoxLayout()
            column.setSpacing(4)
            column.addWidget(Caption(title))
            column.addWidget(widget)
            layout.addLayout(column, 1)
        index = self.mode_combo.findData(mode)
        self.mode_combo.setCurrentIndex(index if index >= 0 else 0)
        self.mode_combo.currentIndexChanged.connect(self._refresh)
        self.setToolTip(
            "AUTO conserva los códecs originales sin pérdida. Un formato concreto autoriza "
            "la recodificación cuando los códecs no sean compatibles."
        )
        self._refresh(preferred_container=container)

    def _refresh(self, *_args: object, preferred_container: str | None = None) -> None:
        mode = self.mode
        current = preferred_container if preferred_container is not None else self.format_combo.currentData()
        self.quality_combo.clear()
        for key, label in AUDIO_QUALITY_CHOICES if mode == "audio" else VIDEO_QUALITY_CHOICES:
            self.quality_combo.addItem(label, key)
        self.format_combo.clear()
        for value in AUDIO_FORMATS if mode == "audio" else VIDEO_CONTAINERS:
            label = "AUTO — recomendado" if value == "auto" else value.upper()
            self.format_combo.addItem(label, value)
        index = self.format_combo.findData(current)
        self.format_combo.setCurrentIndex(index if index >= 0 else 0)

    @property
    def mode(self) -> str:
        return str(self.mode_combo.currentData() or "video_audio")

    @property
    def quality(self) -> str:
        return str(self.quality_combo.currentData() or "auto")

    @property
    def container(self) -> str:
        return str(self.format_combo.currentData() or "auto")


def _style_dialog(dialog: QDialog, title: str) -> None:
    dialog.setWindowTitle(title)
    dialog.setObjectName("Root")
    dialog.setStyleSheet(f"QDialog#Root {{ background: {theme.BG}; }}")
    dialog.setMinimumWidth(720)


class PlaylistDialog(QDialog):
    """Lista los elementos de una lista/canal para elegir cuáles descargar."""

    def __init__(self, playlist: PlaylistInfo, *, mode: str = "video_audio", container: str = "auto", parent: QWidget | None = None):
        super().__init__(parent)
        self.playlist = playlist
        _style_dialog(self, "Lista de reproducción")
        self.resize(820, 640)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)

        title = CardTitle(playlist.display_title)
        title.setWordWrap(True)
        layout.addWidget(title)
        details = [f"{playlist.count} elementos"]
        if playlist.uploader:
            details.append(playlist.uploader)
        if playlist.platform:
            details.append(playlist.platform)
        if playlist.total_duration:
            details.append(f"duración total {human_duration(playlist.total_duration)}")
        layout.addWidget(Caption(" · ".join(details)))

        tools = QHBoxLayout()
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("Filtrar por título…")
        self.filter_edit.setClearButtonEnabled(True)
        self.filter_edit.textChanged.connect(self._apply_filter)
        tools.addWidget(self.filter_edit, 1)
        select_all = make_button("Todo", icon_name="check", variant="ghost")
        select_all.clicked.connect(lambda: self._set_all(True))
        select_none = make_button("Nada", icon_name="close", variant="ghost")
        select_none.clicked.connect(lambda: self._set_all(False))
        tools.addWidget(select_all)
        tools.addWidget(select_none)
        layout.addLayout(tools)

        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.setUniformItemSizes(True)
        width = len(str(playlist.count))
        for entry in playlist.entries:
            label = f"{entry.index:0{width}d}  ·  {entry.display_title}"
            if entry.duration:
                label += f"  ·  {entry.duration_label}"
            if entry.is_live:
                label += "  ·  EN DIRECTO"
            item = QListWidgetItem(label)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked if entry.is_live else Qt.CheckState.Checked)
            item.setData(Qt.ItemDataRole.UserRole, entry)
            item.setToolTip(entry.url)
            self.list.addItem(item)
        self.list.itemChanged.connect(self._update_count)
        layout.addWidget(self.list, 1)

        self.options = BatchOptionsWidget(mode, container)
        layout.addWidget(self.options)
        layout.addWidget(
            Caption(
                "Cada elemento se analiza al empezar su descarga. Las carpetas, metadatos y subtítulos "
                "usan las opciones de la página Nueva descarga."
            )
        )

        self.buttons = QDialogButtonBox()
        self.ok_button = QPushButton("Añadir a la cola")
        self.ok_button.setProperty("variant", "primary")
        self.buttons.addButton(self.ok_button, QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self._update_count()

    def _items(self) -> list[QListWidgetItem]:
        return [self.list.item(index) for index in range(self.list.count())]

    def _set_all(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self.list.blockSignals(True)
        for item in self._items():
            if not item.isHidden():
                item.setCheckState(state)
        self.list.blockSignals(False)
        self._update_count()

    def _apply_filter(self, text: str) -> None:
        needle = text.strip().casefold()
        for item in self._items():
            item.setHidden(bool(needle) and needle not in item.text().casefold())

    def _update_count(self, *_args: object) -> None:
        count = len(self.selected_entries())
        self.ok_button.setText(f"Añadir {count} a la cola")
        self.ok_button.setEnabled(count > 0)

    def selected_entries(self) -> list[PlaylistEntry]:
        entries: list[PlaylistEntry] = []
        for item in self._items():
            if item.checkState() != Qt.CheckState.Checked:
                continue
            entry = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(entry, PlaylistEntry):
                entries.append(entry)
        return entries


class BatchUrlDialog(QDialog):
    """Permite pegar muchas URLs (una por línea) y encolarlas juntas."""

    def __init__(self, text: str = "", *, mode: str = "video_audio", container: str = "auto", parent: QWidget | None = None):
        super().__init__(parent)
        _style_dialog(self, "Añadir varias URLs")
        self.resize(760, 560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)
        layout.addWidget(CardTitle("Añadir varias URLs"))
        layout.addWidget(
            Caption("Pega enlaces separados por líneas o espacios. Se ignoran duplicados y textos que no son URLs.")
        )
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("https://…\nhttps://…")
        self.editor.setPlainText(text)
        self.editor.textChanged.connect(self._update_count)
        layout.addWidget(self.editor, 1)
        self.count_label = QLabel("")
        self.count_label.setProperty("role", "caption")
        layout.addWidget(self.count_label)
        self.options = BatchOptionsWidget(mode, container)
        layout.addWidget(self.options)
        self.buttons = QDialogButtonBox()
        self.ok_button = QPushButton("Añadir a la cola")
        self.ok_button.setProperty("variant", "primary")
        self.buttons.addButton(self.ok_button, QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self._update_count()

    def urls(self) -> list[str]:
        return extract_urls(self.editor.toPlainText())

    def _update_count(self) -> None:
        count = len(self.urls())
        self.count_label.setText(f"{count} URL(s) válidas detectadas")
        self.ok_button.setText(f"Añadir {count} a la cola")
        self.ok_button.setEnabled(count > 0)
