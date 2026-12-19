from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QThread, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QProgressBar,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from deep_media_downloader.core.library import LibraryItem, LibraryService
from deep_media_downloader.core.models import codec_label, human_size
from deep_media_downloader.ui import icons, theme
from deep_media_downloader.ui.context import AppContext
from deep_media_downloader.ui.widgets import (
    Badge,
    Caption,
    EmptyState,
    NoticeBox,
    StatTile,
    make_button,
)


class LibraryScanThread(QThread):
    progress = Signal(int, int, str)
    finished_scan = Signal(object, object)
    failed = Signal(str)

    def __init__(self, service: LibraryService, directory: Path, parent: QWidget | None = None):
        super().__init__(parent)
        self.service = service
        self.directory = directory
        self.cancel_event = threading.Event()

    def run(self) -> None:
        try:
            items, errors = self.service.scan(
                self.directory,
                cancel_event=self.cancel_event,
                progress_cb=lambda current, total, name: self.progress.emit(current, total, name),
            )
            self.finished_scan.emit(items, errors)
        except Exception as exc:
            self.failed.emit(str(exc))


class LibraryPage(QWidget):
    def __init__(self, context: AppContext, parent: QWidget | None = None):
        super().__init__(parent)
        self.context = context
        self.items: list[LibraryItem] = []
        self.visible_items: list[LibraryItem] = []
        self._scan_thread: LibraryScanThread | None = None
        self.setObjectName("Page")
        self._build()
        self.folder_edit.setText(self.context.settings_store.settings.library_dir or self.context.settings_store.settings.output_dir)

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(14)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.folder_edit = QLineEdit()
        self.folder_edit.setReadOnly(True)
        toolbar.addWidget(self.folder_edit, 1)
        browse_button = make_button("Cambiar carpeta", icon_name="folder", variant="ghost")
        browse_button.clicked.connect(self._choose_folder)
        toolbar.addWidget(browse_button)
        self.scan_button = make_button("Escanear carpeta", icon_name="refresh", variant="primary")
        self.scan_button.clicked.connect(self.scan)
        toolbar.addWidget(self.scan_button)
        open_folder_button = make_button("Abrir carpeta", icon_name="external", variant="ghost")
        open_folder_button.clicked.connect(self._open_folder)
        toolbar.addWidget(open_folder_button)
        outer.addLayout(toolbar)

        filters = QHBoxLayout()
        filters.setSpacing(8)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Filtrar por nombre…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._apply_filter)
        filters.addWidget(self.search_edit, 1)
        self.type_combo = QComboBox()
        self.type_combo.addItem("Todos los tipos", "all")
        self.type_combo.addItem("Vídeo", "video")
        self.type_combo.addItem("Audio", "audio")
        self.type_combo.currentIndexChanged.connect(self._apply_filter)
        filters.addWidget(self.type_combo)
        self.open_button = make_button("Abrir archivo", icon_name="play", variant="ghost")
        self.open_button.clicked.connect(self._open_selected)
        filters.addWidget(self.open_button)
        outer.addLayout(filters)

        summary = QHBoxLayout()
        summary.setSpacing(12)
        self.count_tile = StatTile("Archivos", "0", theme.CYAN)
        self.size_tile = StatTile("Tamaño total", "0", theme.TEXT)
        self.video_tile = StatTile("Vídeos", "0", theme.MAGENTA)
        self.audio_tile = StatTile("Audios", "0", theme.SUCCESS)
        for tile in (self.count_tile, self.size_tile, self.video_tile, self.audio_tile):
            summary.addWidget(tile, 1)
        outer.addLayout(summary)

        self.scan_progress = QProgressBar()
        self.scan_progress.setVisible(False)
        outer.addWidget(self.scan_progress)
        self.notice = NoticeBox("info", "")
        self.notice.setVisible(False)
        outer.addWidget(self.notice)

        self.stack = QStackedWidget()
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["Archivo", "Tipo", "Duración", "Resolución", "Vídeo", "Audio", "Tamaño", "Modificado"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSortingEnabled(True)
        self.table.doubleClicked.connect(self._open_selected)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in range(1, 8):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setDefaultSectionSize(42)
        self.stack.addWidget(self.table)
        self.empty = EmptyState(
            "library",
            "Biblioteca vacía",
            "Escanear la carpeta de descargas para indexar los archivos multimedia locales.",
        )
        scan_empty_button = make_button("Escanear ahora", icon_name="refresh", variant="primary")
        scan_empty_button.clicked.connect(self.scan)
        self.empty.actions_layout.addWidget(scan_empty_button)
        self.stack.addWidget(self.empty)
        outer.addWidget(self.stack, 1)
        self.footer = Caption("")
        outer.addWidget(self.footer)

    def _choose_folder(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Carpeta de biblioteca", self.folder_edit.text())
        if selected:
            self.folder_edit.setText(selected)
            self.context.settings_store.update(library_dir=selected)
            self.scan()

    def scan(self) -> None:
        if self._scan_thread and self._scan_thread.isRunning():
            return
        directory = Path(self.folder_edit.text())
        if not directory.is_dir():
            self._notice("La carpeta de biblioteca no existe.", "error")
            return
        self.scan_button.setEnabled(False)
        self.scan_button.setText("Escaneando…")
        self.scan_progress.setVisible(True)
        self.scan_progress.setRange(0, 0)
        self.notice.setVisible(False)
        thread = LibraryScanThread(self.context.library, directory, self)
        thread.progress.connect(self._on_scan_progress)
        thread.finished_scan.connect(self._on_scan_finished)
        thread.failed.connect(self._on_scan_failed)
        thread.finished.connect(self._on_thread_finished)
        self._scan_thread = thread
        thread.start()

    def _on_scan_progress(self, current: int, total: int, name: str) -> None:
        if total:
            self.scan_progress.setRange(0, total)
            self.scan_progress.setValue(current)
        self.footer.setText(f"Escaneando {current}/{total}: {name}")

    def _on_scan_finished(self, items: object, errors: object) -> None:
        self.items = [item for item in items if isinstance(item, LibraryItem)] if isinstance(items, list) else []
        self.scan_progress.setVisible(False)
        self.scan_button.setEnabled(True)
        self.scan_button.setText("Escanear carpeta")
        self._apply_filter()
        total_size = sum(item.size for item in self.items)
        videos = sum(1 for item in self.items if item.has_video)
        audios = sum(1 for item in self.items if item.has_audio and not item.has_video)
        self.count_tile.set_value(str(len(self.items)))
        self.size_tile.set_value(human_size(total_size))
        self.video_tile.set_value(str(videos))
        self.audio_tile.set_value(str(audios))
        error_count = len(errors) if isinstance(errors, list) else 0
        if error_count:
            self._notice(f"Se indexaron {len(self.items)} archivos; {error_count} no se pudieron analizar.", "error")
        elif not self.items:
            self._notice("No se encontraron archivos multimedia en la carpeta.", "info")
        else:
            self._notice(f"Biblioteca actualizada: {len(self.items)} archivo(s).", "info")
        self.footer.setText(f"{len(self.items)} archivo(s) indexado(s).")

    def _on_scan_failed(self, message: str) -> None:
        self.scan_progress.setVisible(False)
        self.scan_button.setEnabled(True)
        self.scan_button.setText("Escanear carpeta")
        self._notice(message, "error")

    def _on_thread_finished(self) -> None:
        self._scan_thread = None

    def _apply_filter(self) -> None:
        text = self.search_edit.text().strip().casefold()
        kind = str(self.type_combo.currentData() or "all")
        self.visible_items = []
        for item in self.items:
            if text and text not in item.name.casefold():
                continue
            if kind == "video" and not item.has_video:
                continue
            if kind == "audio" and not (item.has_audio and not item.has_video):
                continue
            self.visible_items.append(item)
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        for row, item in enumerate(self.visible_items):
            self.table.insertRow(row)
            name_item = QTableWidgetItem(item.name)
            name_item.setIcon(icons.icon("film" if item.has_video else "file", 16, theme.CYAN if item.has_video else theme.MAGENTA))
            name_item.setToolTip(item.path)
            name_item.setData(Qt.ItemDataRole.UserRole, item.path)
            self.table.setItem(row, 0, name_item)
            self.table.setItem(row, 1, QTableWidgetItem(item.type_label))
            self.table.setItem(row, 2, QTableWidgetItem(item.duration_label))
            self.table.setItem(row, 3, QTableWidgetItem(item.resolution_label))
            self.table.setItem(row, 4, QTableWidgetItem(codec_label(item.video_codec, "video")))
            self.table.setItem(row, 5, QTableWidgetItem(codec_label(item.audio_codec, "audio")))
            self.table.setItem(row, 6, QTableWidgetItem(item.size_label))
            modified = datetime.fromtimestamp(item.mtime).strftime("%Y-%m-%d %H:%M")
            self.table.setItem(row, 7, QTableWidgetItem(modified))
        self.table.setSortingEnabled(True)
        self.stack.setCurrentWidget(self.table if self.visible_items else self.empty)
        self.open_button.setEnabled(bool(self.visible_items))
        if self.items:
            self.footer.setText(
                f"{len(self.visible_items)} de {len(self.items)} archivo(s) · Doble clic para abrir."
            )

    def _selected_item(self) -> LibraryItem | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if not item:
            return None
        path = str(item.data(Qt.ItemDataRole.UserRole) or "")
        for candidate in self.visible_items:
            if candidate.path == path:
                return candidate
        return None

    def _open_selected(self) -> None:
        item = self._selected_item()
        if item and Path(item.path).is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(item.path))

    def _open_folder(self) -> None:
        folder = self.folder_edit.text()
        if folder and Path(folder).is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _notice(self, text: str, kind: str) -> None:
        self.notice.setProperty("errorBox", kind == "error")
        self.notice.setProperty("accent", kind != "error")
        self.notice.style().unpolish(self.notice)
        self.notice.style().polish(self.notice)
        self.notice.set_text(text)
        self.notice.setVisible(True)

    def shutdown(self) -> None:
        if self._scan_thread and self._scan_thread.isRunning():
            self._scan_thread.cancel_event.set()
            self._scan_thread.wait(5000)
