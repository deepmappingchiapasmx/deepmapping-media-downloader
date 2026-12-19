from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from deep_media_downloader.core.dependencies import DependencyService, UpdateInfo
from deep_media_downloader.core.engine_update import EngineUpdater
from deep_media_downloader.ui import icons, theme
from deep_media_downloader.ui.context import AppContext
from deep_media_downloader.ui.widgets import (
    Badge,
    Caption,
    Card,
    CardTitle,
    NoticeBox,
    make_button,
)


class EngineUpdateThread(QThread):
    message = Signal(str)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, updater: EngineUpdater, parent: QWidget | None = None):
        super().__init__(parent)
        self.updater = updater

    def run(self) -> None:
        try:
            version = self.updater.install(progress=self.message.emit)
            self.done.emit(version)
        except Exception as exc:
            self.failed.emit(str(exc) or exc.__class__.__name__)


class UpdateCheckThread(QThread):
    finished_check = Signal(object)
    failed = Signal(str)

    def __init__(self, service: DependencyService, parent: QWidget | None = None):
        super().__init__(parent)
        self.service = service

    def run(self) -> None:
        try:
            self.finished_check.emit(self.service.check_updates())
        except Exception as exc:
            self.failed.emit(str(exc))


class InfoTile(QFrame):
    def __init__(self, title: str, value: str = "—", detail: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setProperty("card", "dark")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(4)
        title_label = Caption(title)
        self.value_label = QLabel(value)
        self.value_label.setProperty("role", "metricSmall")
        self.value_label.setWordWrap(True)
        self.value_label.setMinimumWidth(0)
        self.value_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.value_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.detail_label = Caption(detail)
        self.detail_label.setMinimumWidth(0)
        self.detail_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.detail_label.setVisible(bool(detail))
        layout.addWidget(title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.detail_label)

    def set_value(self, value: str, detail: str = "") -> None:
        self.value_label.setText(value)
        self.value_label.setToolTip(value)
        self.detail_label.setText(detail)
        self.detail_label.setToolTip(detail)
        self.detail_label.setVisible(bool(detail))


class SystemPage(QWidget):
    def __init__(self, context: AppContext, parent: QWidget | None = None):
        super().__init__(parent)
        self.context = context
        self._update_thread: UpdateCheckThread | None = None
        self._engine_thread: EngineUpdateThread | None = None
        self.setObjectName("Page")
        self._build()
        self.refresh()

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        container = QWidget()
        container.setObjectName("Page")
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 4, 8)
        layout.setSpacing(16)
        scroll.setWidget(container)
        outer.addWidget(scroll)

        top = Card()
        top_header = QHBoxLayout()
        top_header.addWidget(CardTitle("Estado del sistema"))
        top_header.addStretch(1)
        self.status_badge = Badge("COMPROBANDO", "muted")
        top_header.addWidget(self.status_badge)
        top.body.addLayout(top_header)
        self.status_label = QLabel("—")
        self.status_label.setProperty("role", "muted")
        self.status_label.setWordWrap(True)
        top.body.addWidget(self.status_label)
        actions = QHBoxLayout()
        self.check_button = make_button("Comprobar actualizaciones", icon_name="refresh", variant="primary")
        self.check_button.clicked.connect(self.check_updates)
        copy_button = make_button("Copiar diagnóstico", icon_name="copy", variant="ghost")
        copy_button.clicked.connect(self._copy_diagnostics)
        logs_button = make_button("Abrir registro", icon_name="file", variant="ghost")
        logs_button.clicked.connect(self._open_logs)
        self.engine_button = make_button("Actualizar motor", icon_name="bolt", variant="ghost")
        self.engine_button.setToolTip(
            "Descarga la última versión oficial de yt-dlp desde PyPI (verificada con SHA-256). "
            "Los sitios cambian a menudo: actualiza si una descarga empieza a fallar."
        )
        self.engine_button.clicked.connect(self.update_engine)
        actions.addWidget(self.check_button)
        actions.addWidget(self.engine_button)
        actions.addWidget(copy_button)
        actions.addWidget(logs_button)
        actions.addStretch(1)
        top.body.addLayout(actions)
        self.notice = NoticeBox("info", "")
        self.notice.setVisible(False)
        top.body.addWidget(self.notice)
        layout.addWidget(top)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        self.app_tile = InfoTile("Aplicación")
        self.python_tile = InfoTile("Python")
        self.qt_tile = InfoTile("Qt / PySide6")
        self.ytdlp_tile = InfoTile("yt-dlp")
        self.ffmpeg_tile = InfoTile("FFmpeg")
        self.ffprobe_tile = InfoTile("FFprobe")
        self.os_tile = InfoTile("Sistema operativo")
        self.data_tile = InfoTile("Carpeta de datos")
        self.deno_tile = InfoTile("Deno (JavaScript)")
        self.ejs_tile = InfoTile("yt-dlp-ejs")
        tiles = [
            self.app_tile,
            self.python_tile,
            self.qt_tile,
            self.ytdlp_tile,
            self.ffmpeg_tile,
            self.ffprobe_tile,
            self.deno_tile,
            self.ejs_tile,
            self.os_tile,
            self.data_tile,
        ]
        for index, tile in enumerate(tiles):
            grid.addWidget(tile, index // 5, index % 5)
        for column in range(5):
            grid.setColumnStretch(column, 1)
        layout.addLayout(grid)

        paths_card = Card()
        paths_card.body.addWidget(CardTitle("Rutas y dependencias"))
        self.paths_label = QLabel("")
        self.paths_label.setWordWrap(True)
        self.paths_label.setMinimumWidth(0)
        self.paths_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.paths_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.paths_label.setProperty("role", "muted")
        paths_card.body.addWidget(self.paths_label)
        path_actions = QHBoxLayout()
        open_data = make_button("Abrir datos", icon_name="folder", variant="ghost")
        open_data.clicked.connect(self._open_data)
        open_logs = make_button("Abrir registros", icon_name="file", variant="ghost")
        open_logs.clicked.connect(self._open_logs)
        open_ffmpeg = make_button("Abrir carpeta de FFmpeg", icon_name="external", variant="ghost")
        open_ffmpeg.clicked.connect(self._open_ffmpeg)
        path_actions.addWidget(open_data)
        path_actions.addWidget(open_logs)
        path_actions.addWidget(open_ffmpeg)
        path_actions.addStretch(1)
        paths_card.body.addLayout(path_actions)
        layout.addWidget(paths_card)

        updates_card = Card()
        updates_card.body.addWidget(CardTitle("Actualizaciones"))
        updates_card.body.addWidget(
            Caption(
                "La comprobación consulta fuentes oficiales y no instala nada automáticamente. "
                "El motor de descargas se actualiza con «Actualizar motor» (paquete oficial verificado con SHA-256); "
                "FFmpeg se actualiza reinstalando la aplicación."
            )
        )
        self.update_table = QTableWidget(0, 5)
        self.update_table.setHorizontalHeaderLabels(["Componente", "Actual", "Disponible", "Fuente", "Acción"])
        self.update_table.verticalHeader().setVisible(False)
        self.update_table.setShowGrid(False)
        self.update_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.update_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        header = self.update_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.update_table.setMinimumHeight(190)
        updates_card.body.addWidget(self.update_table)
        layout.addWidget(updates_card)
        layout.addStretch(1)

    def refresh(self) -> None:
        status = self.context.dependencies.status()
        self.app_tile.set_value(status.app_version, "Versión instalada")
        self.python_tile.set_value(status.python_version, "CPython")
        self.qt_tile.set_value(f"Qt {status.qt_version}", f"PySide6 {status.pyside_version}")
        engine_state = self.context.engine_updater.state()
        engine_detail = "Actualizado desde la app" if status.engine_source == "actualizado" else "Incluido en la app"
        if engine_state.installed and engine_state.installed != status.ytdlp_version:
            engine_detail = f"{engine_state.installed} listo: reinicia para usarlo"
        self.ytdlp_tile.set_value(status.ytdlp_version, engine_detail)
        deno_short = status.deno_version.replace("deno ", "").split(" (")[0]
        self.deno_tile.set_value(deno_short, "Necesario para YouTube" if status.deno_path else "No encontrado")
        self.ejs_tile.set_value(status.ejs_version, "Resolución de retos de YouTube")
        self.ffmpeg_tile.set_value(self._short_tool_version(status.ffmpeg_version), status.ffmpeg_path or "No encontrado")
        self.ffprobe_tile.set_value(self._short_tool_version(status.ffprobe_version), status.ffprobe_path or "No encontrado")
        self.os_tile.set_value(status.os_name, status.architecture)
        self.data_tile.set_value(str(self.context.paths.data_dir), "Configuración, historial y caché")
        self.paths_label.setText(
            f"FFmpeg: {status.ffmpeg_path or 'No encontrado'}\n"
            f"FFprobe: {status.ffprobe_path or 'No encontrado'}\n"
            f"Deno: {status.deno_path or 'No encontrado'}\n"
            f"Base de datos: {self.context.paths.database_file}\n"
            f"Registro: {self.context.paths.logs_dir / 'deep-media-downloader.log'}\n"
            f"Salida: {status.output_dir}"
        )
        if status.dependencies_ok and status.deno_path:
            self.status_badge.set_kind("success", "OPERATIVO")
            self.status_label.setText(
                "FFmpeg, FFprobe, yt-dlp y Deno están disponibles. "
                "La verificación FFprobe es obligatoria para completar una descarga."
            )
        elif status.dependencies_ok:
            self.status_badge.set_kind("warning", "PARCIAL")
            self.status_label.setText(
                "FFmpeg y FFprobe están listos, pero no se encontró Deno: YouTube puede mostrar menos formatos "
                "o fallar. Instálalo con «winget install DenoLand.Deno» o reinstala la aplicación."
            )
        else:
            self.status_badge.set_kind("error", "INCOMPLETO")
            self.status_label.setText(
                "Faltan dependencias multimedia. Ejecuta setup.ps1 o coloca FFmpeg y FFprobe en tools/ffmpeg/bin."
            )

    @staticmethod
    def _short_tool_version(value: str) -> str:
        if not value or value == "No disponible":
            return "No disponible"
        parts = value.split()
        if len(parts) >= 3 and parts[0].lower() in {"ffmpeg", "ffprobe"}:
            return parts[2]
        return value[:60]

    def check_updates(self) -> None:
        if self._update_thread and self._update_thread.isRunning():
            return
        self.check_button.setEnabled(False)
        self.check_button.setText("Consultando…")
        self.notice.setVisible(False)
        thread = UpdateCheckThread(self.context.dependencies, self)
        thread.finished_check.connect(self._on_updates)
        thread.failed.connect(self._on_update_error)
        thread.finished.connect(self._on_update_thread_done)
        self._update_thread = thread
        thread.start()

    def _on_updates(self, results: object) -> None:
        updates = [item for item in results if isinstance(item, UpdateInfo)] if isinstance(results, list) else []
        self.update_table.setRowCount(0)
        for row, item in enumerate(updates):
            self.update_table.insertRow(row)
            self.update_table.setItem(row, 0, QTableWidgetItem(item.name))
            self.update_table.setItem(row, 1, QTableWidgetItem(item.current))
            self.update_table.setItem(row, 2, QTableWidgetItem(item.latest))
            source = QTableWidgetItem(item.source)
            source.setToolTip(item.detail)
            self.update_table.setItem(row, 3, source)
            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(4, 2, 4, 2)
            if item.url:
                button = make_button("Abrir fuente", icon_name="external", variant="ghost")
                button.clicked.connect(lambda _=False, url=item.url: QDesktopServices.openUrl(QUrl(url)))
                action_layout.addWidget(button)
            else:
                action_layout.addWidget(Caption(item.detail))
            self.update_table.setCellWidget(row, 4, action_widget)
        self.update_table.resizeRowsToContents()
        self.notice.set_text("Comprobación completada. No se ha descargado ni instalado ningún componente.")
        self.notice.setVisible(True)

    def _on_update_error(self, message: str) -> None:
        self.notice.setProperty("errorBox", True)
        self.notice.setProperty("accent", False)
        self.notice.style().unpolish(self.notice)
        self.notice.style().polish(self.notice)
        self.notice.set_text(f"No se pudo comprobar actualizaciones: {message}")
        self.notice.setVisible(True)

    def _on_update_thread_done(self) -> None:
        self._update_thread = None
        self.check_button.setEnabled(True)
        self.check_button.setText("Comprobar actualizaciones")

    def update_engine(self) -> None:
        if self._engine_thread is not None:
            return
        self.engine_button.setEnabled(False)
        self.engine_button.setText("Actualizando…")
        self._set_notice("Consultando PyPI…", "info")
        thread = EngineUpdateThread(self.context.engine_updater, self)
        thread.message.connect(lambda text: self._set_notice(text, "info"))
        thread.done.connect(self._on_engine_done)
        thread.failed.connect(lambda text: self._set_notice(f"No se pudo actualizar el motor: {text}", "error"))
        thread.finished.connect(self._on_engine_thread_finished)
        thread.finished.connect(thread.deleteLater)
        self._engine_thread = thread
        thread.start()

    def _on_engine_done(self, version: str) -> None:
        current = self.context.dependencies.status().ytdlp_version
        if version == current:
            self._set_notice(f"El motor ya está en la última versión ({version}).", "info")
        else:
            self._set_notice(
                f"yt-dlp {version} instalado y verificado. Cierra y vuelve a abrir la aplicación para usarlo.",
                "info",
            )
        self.refresh()

    def _on_engine_thread_finished(self) -> None:
        self._engine_thread = None
        self.engine_button.setEnabled(True)
        self.engine_button.setText("Actualizar motor")

    def _set_notice(self, text: str, kind: str) -> None:
        self.notice.setProperty("errorBox", kind == "error")
        self.notice.setProperty("accent", kind != "error")
        self.notice.style().unpolish(self.notice)
        self.notice.style().polish(self.notice)
        self.notice.set_text(text)
        self.notice.setVisible(bool(text))

    def _copy_diagnostics(self) -> None:
        QGuiApplication.clipboard().setText(self.context.dependencies.diagnostics())
        self.notice.set_text("Diagnóstico copiado al portapapeles.")
        self.notice.setVisible(True)

    def _open_logs(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.context.paths.logs_dir)))

    def _open_data(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.context.paths.data_dir)))

    def _open_ffmpeg(self) -> None:
        path = self.context.paths.ffmpeg
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
        else:
            self.notice.set_text("FFmpeg no está disponible.")
            self.notice.setVisible(True)

    def shutdown(self) -> None:
        if self._update_thread and self._update_thread.isRunning():
            self._update_thread.wait(3000)
        if self._engine_thread is not None and self._engine_thread.isRunning():
            self._engine_thread.wait(10000)
