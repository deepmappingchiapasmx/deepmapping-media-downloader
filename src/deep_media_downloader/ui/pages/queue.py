from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

from PySide6.QtCore import QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from deep_media_downloader.core.database import Job
from deep_media_downloader.core.format_selection import quality_label
from deep_media_downloader.core.i18n import tr
from deep_media_downloader.core.models import human_duration, human_size
from deep_media_downloader.ui import theme
from deep_media_downloader.ui.context import AppContext
from deep_media_downloader.ui.widgets import (
    Badge,
    Caption,
    EmptyState,
    MutedLabel,
    NoticeBox,
    StatTile,
    make_button,
    icon_button,
)


def _speed_label(value: float | None) -> str:
    if not value or value <= 0:
        return "—"
    return f"{human_size(value)}/s"


def _status_kind(status: str) -> str:
    return {
        "downloading": "cyan",
        "queued": "muted",
        "paused": "warning",
        "failed": "error",
        "cancelled": "warning",
        "completed": "success",
    }.get(status, "muted")


class QueueRow(QFrame):
    cancel_requested = Signal(str)
    pause_requested = Signal(str)
    retry_requested = Signal(str)
    resume_requested = Signal(str)
    open_requested = Signal(str)
    folder_requested = Signal(str)
    remove_requested = Signal(str)

    def __init__(self, job: Job, parent: QWidget | None = None):
        super().__init__(parent)
        self.job = job
        self.setProperty("card", "dark")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(18)

        left = QVBoxLayout()
        left.setSpacing(5)
        title = QLabel(job.title or "Sin título")
        title.setProperty("role", "cardTitle")
        title.setWordWrap(True)
        title.setToolTip(job.title)
        left.addWidget(title)
        chips = QHBoxLayout()
        chips.setSpacing(7)
        chips.addWidget(Badge(job.mode_label, "magenta" if job.mode == "audio" else "cyan"))
        chips.addWidget(Badge(job.platform or "—", "muted"))
        chips.addWidget(Badge(job.container.upper() if job.container != "auto" else "AUTO", "muted"))
        chips.addStretch(1)
        left.addLayout(chips)
        self.error_label = QLabel("")
        self.error_label.setProperty("role", "error")
        self.error_label.setWordWrap(True)
        self.error_label.setMaximumHeight(34)
        self.error_label.setVisible(False)
        left.addWidget(self.error_label)
        layout.addLayout(left, 4)

        middle = QVBoxLayout()
        middle.setSpacing(6)
        self.status_row = QHBoxLayout()
        self.status_badge = Badge(job.status_label, _status_kind(job.status))
        self.phase_label = Caption("")
        self.status_row.addWidget(self.status_badge)
        self.status_row.addWidget(self.phase_label, 1)
        middle.addLayout(self.status_row)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 100)
        self.progress.setValue(int(job.progress or 0))
        middle.addWidget(self.progress)
        self.size_label = Caption(job.size_label)
        middle.addWidget(self.size_label)
        layout.addLayout(middle, 4)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.primary_button = make_button("", variant="ghost")
        self.primary_button.setVisible(False)
        self.pause_button = make_button("Pausar", icon_name="pause", variant="ghost")
        self.pause_button.setToolTip("Detener conservando lo descargado para reanudar después")
        self.pause_button.clicked.connect(lambda: self.pause_requested.emit(self.job.id))
        self.cancel_button = make_button(tr("queue.cancel"), icon_name="close", variant="danger")
        self.cancel_button.clicked.connect(lambda: self.cancel_requested.emit(self.job.id))
        self.open_button = make_button(tr("queue.open"), icon_name="play", variant="ghost")
        self.open_button.clicked.connect(lambda: self.open_requested.emit(self.job.id))
        self.folder_button = make_button(tr("queue.folder"), icon_name="folder", variant="ghost")
        self.folder_button.clicked.connect(lambda: self.folder_requested.emit(self.job.id))
        self.remove_button = icon_button("trash", tr("queue.remove"), color=theme.MUTED)
        self.remove_button.clicked.connect(lambda: self.remove_requested.emit(self.job.id))
        actions.addWidget(self.primary_button)
        actions.addWidget(self.pause_button)
        actions.addWidget(self.cancel_button)
        actions.addWidget(self.open_button)
        actions.addWidget(self.folder_button)
        actions.addWidget(self.remove_button)
        layout.addLayout(actions)
        self._configure_actions()

    def _configure_actions(self) -> None:
        status = self.job.status
        self.primary_button.setVisible(False)
        self.cancel_button.setVisible(status in {"queued", "downloading"})
        self.pause_button.setVisible(status in {"queued", "downloading"})
        self.open_button.setVisible(status == "completed" and bool(self.job.file_path))
        self.folder_button.setVisible(status == "completed" and bool(self.job.file_path))
        self.remove_button.setVisible(status in {"paused", "cancelled", "failed"})
        if status == "paused":
            self.primary_button.setVisible(True)
            self.primary_button.setText("Reanudar")
            self.primary_button.setIcon(_icon("play"))
            self.primary_button.clicked.connect(lambda: self.resume_requested.emit(self.job.id))
        elif status in {"failed", "cancelled"}:
            self.primary_button.setVisible(True)
            self.primary_button.setText(tr("queue.retry"))
            self.primary_button.setIcon(_icon("refresh"))
            self.primary_button.clicked.connect(lambda: self.retry_requested.emit(self.job.id))
        self.error_label.setText(self.job.error or "")
        self.error_label.setToolTip(self.job.error or "")
        self.error_label.setVisible(bool(self.job.error) and status in {"failed", "cancelled", "paused"})
        if status == "downloading":
            self.phase_label.setText("Descargando…")
        elif status == "queued":
            self.phase_label.setText(
                "Esperando turno · se analizará al empezar" if self.job.needs_analysis else "Esperando turno"
            )
        elif status == "paused":
            self.phase_label.setText("Puedes reanudar la descarga")

    def update_progress(self, data: dict[str, Any]) -> None:
        fraction = data.get("fraction")
        if fraction is None:
            self.progress.setRange(0, 0)
        else:
            self.progress.setRange(0, 100)
            self.progress.setValue(max(0, min(100, int(float(fraction) * 100))))
        message = str(data.get("message") or "")
        if message:
            self.phase_label.setText(message)
        downloaded = int(data.get("downloaded_bytes") or 0)
        total = data.get("total_bytes")
        speed = data.get("speed")
        eta = data.get("eta")
        parts = []
        if total:
            parts.append(f"{human_size(downloaded)} / {human_size(total)}")
        elif downloaded:
            parts.append(human_size(downloaded))
        if speed:
            parts.append(_speed_label(float(speed)))
        if eta is not None:
            parts.append(f"quedan {human_duration(eta)}")
        if parts:
            self.size_label.setText(" · ".join(parts))
        if data.get("phase") == "completed":
            self.status_badge.set_kind("success", "Completado")
        elif data.get("phase") == "processing":
            self.status_badge.set_kind("cyan", "Procesando")
        elif data.get("phase") == "analyzing":
            self.status_badge.set_kind("cyan", "Analizando")


def _icon(name: str) -> QIcon:
    from deep_media_downloader.ui import icons

    return icons.icon(name, 18, theme.TEXT)


class QueuePage(QWidget):
    def __init__(self, context: AppContext, parent: QWidget | None = None):
        super().__init__(parent)
        self.context = context
        self.rows: dict[str, QueueRow] = {}
        self._notice_timer = QTimer(self)
        self._notice_timer.setSingleShot(True)
        self._notice_timer.timeout.connect(lambda: self.notice.setVisible(False))
        self.setObjectName("Page")
        self._build()
        self.context.queue.job_started.connect(self._on_job_started)
        self.context.queue.job_progress.connect(self._on_job_progress)
        self.context.queue.job_finished.connect(self._on_job_finished)
        self.context.queue.queue_changed.connect(self.refresh)
        self.context.queue.global_progress.connect(self._on_global_progress)
        self.refresh()

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(16)

        summary = QHBoxLayout()
        summary.setSpacing(12)
        self.active_tile = StatTile("Descargas activas", "0", theme.CYAN)
        self.pending_tile = StatTile("Pendientes", "0", theme.WARNING)
        self.completed_tile = StatTile("Completadas", "0", theme.SUCCESS)
        self.total_tile = StatTile("Trabajos en cola", "0", theme.TEXT)
        for tile in (self.active_tile, self.pending_tile, self.completed_tile, self.total_tile):
            summary.addWidget(tile, 1)
        outer.addLayout(summary)

        global_card = QFrame()
        global_card.setProperty("card", "true")
        global_layout = QVBoxLayout(global_card)
        global_layout.setContentsMargins(18, 14, 18, 14)
        global_layout.setSpacing(8)
        global_header = QHBoxLayout()
        global_title = QLabel(tr("queue.global"))
        global_title.setProperty("role", "cardTitle")
        self.global_label = Caption("Sin descargas activas")
        global_header.addWidget(global_title)
        global_header.addStretch(1)
        global_header.addWidget(self.global_label)
        global_layout.addLayout(global_header)
        self.global_progress = QProgressBar()
        self.global_progress.setRange(0, 100)
        self.global_progress.setValue(0)
        global_layout.addWidget(self.global_progress)
        outer.addWidget(global_card)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.pause_all_button = make_button("Pausar todo", icon_name="pause", variant="ghost")
        self.pause_all_button.clicked.connect(self._pause_all)
        self.resume_button = make_button("Reanudar todo", icon_name="play", variant="ghost")
        self.resume_button.clicked.connect(self.context.queue.resume_all)
        self.refresh_button = make_button("Actualizar", icon_name="refresh", variant="ghost")
        self.refresh_button.clicked.connect(self.refresh)
        self.folder_button = make_button("Abrir carpeta de descargas", icon_name="folder", variant="ghost")
        self.folder_button.clicked.connect(self._open_output_folder)
        toolbar.addWidget(self.pause_all_button)
        toolbar.addWidget(self.resume_button)
        toolbar.addWidget(self.refresh_button)
        toolbar.addWidget(self.folder_button)
        toolbar.addStretch(1)
        self.queue_count_label = Caption("")
        toolbar.addWidget(self.queue_count_label)
        outer.addLayout(toolbar)

        self.notice = NoticeBox("info", "")
        self.notice.setVisible(False)
        outer.addWidget(self.notice)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.container = QWidget()
        self.container.setObjectName("Page")
        self.rows_layout = QVBoxLayout(self.container)
        self.rows_layout.setContentsMargins(0, 0, 4, 0)
        self.rows_layout.setSpacing(10)
        self.empty = EmptyState(
            "queue",
            tr("queue.empty.title"),
            tr("queue.empty.body"),
        )
        self.rows_layout.addWidget(self.empty)
        self.rows_layout.addStretch(1)
        self.scroll_area.setWidget(self.container)
        outer.addWidget(self.scroll_area, 1)

    def _pause_all(self) -> None:
        self.context.queue.pause_all()
        self.refresh()

    def _open_output_folder(self) -> None:
        directory = self.context.settings_store.settings.output_dir
        if directory:
            Path(directory).mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(directory))

    def refresh(self) -> None:
        jobs = self.context.database.list_queue()
        counts = self.context.database.counts()
        self.active_tile.set_value(str(counts.get("downloading", 0)))
        self.pending_tile.set_value(str(counts.get("queued", 0) + counts.get("paused", 0)))
        self.completed_tile.set_value(str(counts.get("completed", 0)))
        self.total_tile.set_value(str(len(jobs)))
        self.queue_count_label.setText(f"{len(jobs)} trabajo(s) en la cola")
        self.resume_button.setEnabled(any(job.status == "paused" for job in jobs))
        self.pause_all_button.setEnabled(any(job.status in {"queued", "downloading"} for job in jobs))

        for row in self.rows.values():
            row.setParent(None)
            row.deleteLater()
        self.rows.clear()
        while self.rows_layout.count():
            item = self.rows_layout.takeAt(0)
            widget = item.widget() if item else None
            if widget is not None and widget is not self.empty:
                widget.deleteLater()
        self.empty.setParent(self.container)
        self.rows_layout.addWidget(self.empty)
        self.rows_layout.addStretch(1)
        self.empty.setVisible(not jobs)
        for job in jobs:
            row = QueueRow(job)
            row.cancel_requested.connect(self.context.queue.cancel_job)
            row.pause_requested.connect(self.context.queue.pause_job)
            row.retry_requested.connect(self.context.queue.retry_job)
            row.resume_requested.connect(self.context.queue.resume_job)
            row.open_requested.connect(self._open_job)
            row.folder_requested.connect(self._open_job_folder)
            row.remove_requested.connect(self._remove_job)
            self.rows[job.id] = row
            self.rows_layout.insertWidget(self.rows_layout.count() - 1, row)

    def _open_job(self, job_id: str) -> None:
        job = self.context.database.get_job(job_id)
        if job and job.file_path and Path(job.file_path).is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(job.file_path))
        else:
            self._show_notice("El archivo terminado ya no está en la ruta registrada.", "error")

    def _open_job_folder(self, job_id: str) -> None:
        job = self.context.database.get_job(job_id)
        if not job:
            return
        folder = Path(job.file_path).parent if job.file_path else Path(job.output_dir)
        if folder.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _remove_job(self, job_id: str) -> None:
        job = self.context.database.get_job(job_id)
        if not job:
            return
        answer = QMessageBox.question(
            self,
            "Quitar de la cola",
            f"¿Quitar «{job.title}» de la cola?\n\nSe eliminarán también los archivos temporales "
            "de esta descarga. Los archivos ya terminados no se tocan.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.context.queue.remove_job(job_id)
        self.refresh()

    def _show_notice(self, text: str, kind: str = "info") -> None:
        self.notice._kind = kind
        if kind == "error":
            self.notice.setProperty("errorBox", True)
            self.notice.setProperty("accent", False)
        else:
            self.notice.setProperty("errorBox", False)
            self.notice.setProperty("accent", True)
        self.notice.style().unpolish(self.notice)
        self.notice.style().polish(self.notice)
        self.notice.set_text(text)
        self.notice.setVisible(bool(text))
        self._notice_timer.start(8000)

    def _on_job_started(self, job_id: str) -> None:
        self.refresh()

    def _on_job_progress(self, job_id: str, payload: object) -> None:
        row = self.rows.get(job_id)
        if row and isinstance(payload, dict):
            row.update_progress(payload)

    def _on_job_finished(self, job_id: str, status: str, error: str, file_path: str) -> None:
        self.refresh()
        job = self.context.database.get_job(job_id)
        title = job.title if job else "Trabajo"
        if status == "completed":
            self._show_notice(f"Completado y verificado: «{title}».", "info")
        elif status == "failed":
            self._show_notice(f"Error en «{title}»: {error}", "error")
        elif status == "cancelled":
            self._show_notice(f"Descarga cancelada: «{title}». Los datos parciales se conservaron.", "info")
        elif status == "paused":
            self._show_notice(f"En pausa: «{title}». Puedes reanudarla desde la cola.", "info")

    def _on_global_progress(self, progress: float, active: int, pending: int) -> None:
        self.global_progress.setValue(max(0, min(100, int(progress * 100))))
        if active:
            self.global_label.setText(f"{active} activas · {pending} pendientes · {progress * 100:.0f}%")
        else:
            self.global_label.setText("Sin descargas activas")
