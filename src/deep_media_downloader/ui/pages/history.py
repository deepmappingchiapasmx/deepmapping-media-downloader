from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from deep_media_downloader.core.database import Job
from deep_media_downloader.core.format_selection import quality_label
from deep_media_downloader.core.i18n import tr
from deep_media_downloader.core.models import human_size
from deep_media_downloader.ui import theme
from deep_media_downloader.ui.context import AppContext
from deep_media_downloader.ui.widgets import (
    Badge,
    Caption,
    EmptyState,
    NoticeBox,
    icon_button,
    make_button,
)


def _date_label(value: str) -> str:
    if not value:
        return "—"
    try:
        parsed = datetime.fromisoformat(value)
        return parsed.astimezone().strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return value.replace("T", " ")[:16]


class HistoryPage(QWidget):
    def __init__(self, context: AppContext, parent: QWidget | None = None):
        super().__init__(parent)
        self.context = context
        self.jobs: list[Job] = []
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(260)
        self._search_timer.timeout.connect(self.refresh)
        self.setObjectName("Page")
        self._build()
        self.context.queue.job_finished.connect(lambda *_: self.refresh())
        self.refresh()

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(14)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(tr("history.search"))
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(lambda: self._search_timer.start())
        self.search_edit.setMinimumWidth(280)
        toolbar.addWidget(self.search_edit, 1)
        self.filter_combo = QComboBox()
        self.filter_combo.addItem(tr("history.all"), "")
        self.filter_combo.addItem(tr("history.completed"), "completed")
        self.filter_combo.addItem(tr("history.failed"), "failed")
        self.filter_combo.addItem(tr("history.cancelled"), "cancelled")
        self.filter_combo.currentIndexChanged.connect(self.refresh)
        toolbar.addWidget(self.filter_combo)
        refresh_button = make_button("Actualizar", icon_name="refresh", variant="ghost")
        refresh_button.clicked.connect(self.refresh)
        toolbar.addWidget(refresh_button)
        self.clear_button = make_button("Limpiar historial", icon_name="trash", variant="danger")
        self.clear_button.clicked.connect(self._clear_history)
        toolbar.addWidget(self.clear_button)
        folder_button = make_button("Abrir carpeta", icon_name="folder", variant="ghost")
        folder_button.clicked.connect(self._open_output_folder)
        toolbar.addWidget(folder_button)
        outer.addLayout(toolbar)

        self.notice = NoticeBox("info", "")
        self.notice.setVisible(False)
        outer.addWidget(self.notice)

        self.stack = QStackedWidget()
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["Título", "Fecha", "Modo", "Calidad / formato", "Tamaño", "Estado", "Acciones"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(self._open_selected)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setColumnWidth(6, 150)
        self.table.verticalHeader().setDefaultSectionSize(48)
        self.stack.addWidget(self.table)
        self.empty = EmptyState("history", "Sin historial", tr("history.empty"))
        self.stack.addWidget(self.empty)
        outer.addWidget(self.stack, 1)
        self.footer = Caption("")
        outer.addWidget(self.footer)

    def refresh(self) -> None:
        status = str(self.filter_combo.currentData() or "")
        self.jobs = self.context.database.list_history(search=self.search_edit.text(), status=status)
        self.table.setRowCount(0)
        for row, job in enumerate(self.jobs):
            self.table.insertRow(row)
            title_item = QTableWidgetItem(job.title or "Sin título")
            title_item.setData(Qt.ItemDataRole.UserRole, job.id)
            title_item.setToolTip(f"{job.title}\n{job.file_path or job.url}\n{job.error}")
            self.table.setItem(row, 0, title_item)
            self.table.setItem(row, 1, QTableWidgetItem(_date_label(job.finished_at or job.updated_at)))
            self.table.setItem(row, 2, QTableWidgetItem(job.mode_label))
            quality = "AUTO" if job.quality == "auto" else quality_label(job.quality)
            container = job.container.upper() if job.container != "auto" else "AUTO"
            self.table.setItem(row, 3, QTableWidgetItem(f"{quality} · {container}"))
            size = job.total_bytes or 0
            if not size and job.file_path and Path(job.file_path).is_file():
                size = Path(job.file_path).stat().st_size
            self.table.setItem(row, 4, QTableWidgetItem(human_size(size)))
            status_widget = QWidget()
            status_layout = QHBoxLayout(status_widget)
            status_layout.setContentsMargins(4, 2, 4, 2)
            kind = "success" if job.status == "completed" else "error" if job.status == "failed" else "warning"
            badge = Badge(job.status_label, kind)
            badge.setToolTip(job.error)
            status_layout.addWidget(badge)
            status_layout.addStretch(1)
            self.table.setCellWidget(row, 5, status_widget)
            self.table.setCellWidget(row, 6, self._actions_widget(job))
        self.stack.setCurrentWidget(self.table if self.jobs else self.empty)
        self.footer.setText(f"{len(self.jobs)} registro(s) · Los archivos no se eliminan al borrar el historial.")
        self.clear_button.setEnabled(bool(self.jobs))

    def _actions_widget(self, job: Job) -> QWidget:
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(2)
        open_button = icon_button("play", tr("history.open"), color=theme.CYAN)
        open_button.setEnabled(bool(job.file_path and Path(job.file_path).is_file()))
        open_button.clicked.connect(lambda: self._open_job(job))
        layout.addWidget(open_button)
        folder_button = icon_button("folder", tr("history.folder"), color=theme.MUTED)
        folder_button.clicked.connect(lambda: self._open_folder(job))
        layout.addWidget(folder_button)
        json_path = self._json_path(job)
        json_button = icon_button("file", "Abrir JSON de metadatos", color=theme.MUTED)
        json_button.setEnabled(bool(json_path and json_path.is_file()))
        json_button.clicked.connect(lambda: self._open_json(job))
        layout.addWidget(json_button)
        delete_button = icon_button("trash", "Eliminar del historial", color=theme.ERROR)
        delete_button.clicked.connect(lambda: self._delete_job(job))
        layout.addWidget(delete_button)
        return widget

    @staticmethod
    def _json_path(job: Job) -> Path | None:
        if not job.file_path:
            return None
        path = Path(job.file_path)
        return path.with_name(path.stem + ".info.json")

    def _open_job(self, job: Job) -> None:
        if job.file_path and Path(job.file_path).is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(job.file_path))
        else:
            self._notice("El archivo ya no está en la ruta registrada.", "error")

    def _open_folder(self, job: Job) -> None:
        folder = Path(job.file_path).parent if job.file_path else Path(job.output_dir)
        if folder.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
        else:
            self._notice("La carpeta de destino ya no existe.", "error")

    def _open_json(self, job: Job) -> None:
        path = self._json_path(job)
        if path and path.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _open_selected(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self.jobs):
            self._open_job(self.jobs[row])

    def _delete_job(self, job: Job) -> None:
        answer = QMessageBox.question(
            self,
            "Eliminar del historial",
            f"¿Eliminar «{job.title}» del historial?\n\nEl archivo descargado NO se eliminará.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.context.database.delete_job(job.id)
        self.refresh()
        self._notice("Registro eliminado. El archivo se conserva en disco.", "info")

    def _clear_history(self) -> None:
        if not self.jobs:
            return
        answer = QMessageBox.question(
            self,
            "Limpiar historial",
            "¿Eliminar todos los registros del historial?\n\nLos archivos descargados NO se eliminarán.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.context.database.clear_history()
        self.refresh()
        self._notice("Historial limpiado. Los archivos se conservan en disco.", "info")

    def _open_output_folder(self) -> None:
        folder = self.context.settings_store.settings.output_dir
        if folder:
            Path(folder).mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _notice(self, text: str, kind: str) -> None:
        self.notice.setProperty("errorBox", kind == "error")
        self.notice.setProperty("accent", kind != "error")
        self.notice.style().unpolish(self.notice)
        self.notice.style().polish(self.notice)
        self.notice.set_text(text)
        self.notice.setVisible(True)
