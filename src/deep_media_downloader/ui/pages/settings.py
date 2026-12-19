from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from deep_media_downloader.core.config import Settings
from deep_media_downloader.core.i18n import tr
from deep_media_downloader.core.naming import FilenameError, validate_template
from deep_media_downloader.ui.context import AppContext
from deep_media_downloader.ui.widgets import (
    Caption,
    Card,
    CardTitle,
    NoticeBox,
    make_button,
)


class SettingsPage(QWidget):
    settings_saved = Signal()

    def __init__(self, context: AppContext, parent: QWidget | None = None):
        super().__init__(parent)
        self.context = context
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

        self.notice = NoticeBox("info", "")
        self.notice.setVisible(False)
        layout.addWidget(self.notice)

        downloads = Card()
        downloads.body.addWidget(CardTitle("Descargas y organización"))
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.setHorizontalSpacing(24)
        form.setVerticalSpacing(12)
        self.output_edit = QLineEdit()
        self.output_edit.setReadOnly(True)
        output_row = QHBoxLayout()
        output_row.addWidget(self.output_edit, 1)
        output_button = make_button("Cambiar…", icon_name="folder", variant="ghost")
        output_button.clicked.connect(self._choose_output)
        output_row.addWidget(output_button)
        form.addRow("Carpeta de descargas", self._row_widget(output_row))
        self.library_edit = QLineEdit()
        self.library_edit.setReadOnly(True)
        library_row = QHBoxLayout()
        library_row.addWidget(self.library_edit, 1)
        library_button = make_button("Cambiar…", icon_name="folder", variant="ghost")
        library_button.clicked.connect(self._choose_library)
        library_row.addWidget(library_button)
        form.addRow("Carpeta de biblioteca", self._row_widget(library_row))
        self.concurrent_spin = QSpinBox()
        self.concurrent_spin.setRange(1, 6)
        self.concurrent_spin.setSuffix(" descargas")
        form.addRow(tr("settings.concurrent"), self.concurrent_spin)
        self.retries_spin = QSpinBox()
        self.retries_spin.setRange(0, 10)
        self.retries_spin.setSuffix(" reintentos")
        form.addRow(tr("settings.retries"), self.retries_spin)
        self.rate_spin = QSpinBox()
        self.rate_spin.setRange(0, 1_000_000)
        self.rate_spin.setSingleStep(256)
        self.rate_spin.setSuffix(" KB/s")
        self.rate_spin.setSpecialValueText("Sin límite")
        self.rate_spin.setToolTip("Velocidad máxima por descarga. 0 = sin límite.")
        form.addRow("Límite de velocidad", self.rate_spin)
        self.fragments_spin = QSpinBox()
        self.fragments_spin.setRange(1, 16)
        self.fragments_spin.setSuffix(" fragmentos en paralelo")
        self.fragments_spin.setToolTip(
            "Acelera las emisiones segmentadas (HLS/DASH) descargando varios fragmentos a la vez."
        )
        form.addRow("Fragmentos simultáneos", self.fragments_spin)
        self.playlist_spin = QSpinBox()
        self.playlist_spin.setRange(1, 5000)
        self.playlist_spin.setSuffix(" elementos")
        self.playlist_spin.setToolTip("Máximo de elementos que se leen de una lista o canal.")
        form.addRow("Límite de listas", self.playlist_spin)
        self.template_edit = QLineEdit()
        self.template_edit.setPlaceholderText("{title}")
        form.addRow(tr("settings.template"), self.template_edit)
        downloads.body.addLayout(form)
        downloads.body.addWidget(Caption(tr("settings.template.hint")))
        layout.addWidget(downloads)

        metadata = Card()
        metadata.body.addWidget(CardTitle("Metadatos y archivos"))
        metadata.body.addWidget(Caption("Estas opciones se aplican como valores iniciales a cada nueva descarga."))
        self.subtitles_check = QCheckBox(tr("settings.subtitles"))
        self.metadata_json_check = QCheckBox(tr("settings.metadata_json"))
        self.embed_metadata_check = QCheckBox(tr("settings.embed_metadata"))
        self.embed_thumbnail_check = QCheckBox(tr("settings.embed_thumbnail"))
        self.conversion_check = QCheckBox(tr("settings.allow_conversion"))
        for checkbox in (
            self.subtitles_check,
            self.metadata_json_check,
            self.embed_metadata_check,
            self.embed_thumbnail_check,
            self.conversion_check,
        ):
            metadata.body.addWidget(checkbox)
        metadata.body.addWidget(Caption(tr("settings.verify_note")))
        layout.addWidget(metadata)

        access = Card()
        access.body.addWidget(CardTitle("Acceso a sitios"))
        access.body.addWidget(
            Caption(
                "Para sitios que exigen iniciar sesión o verificar la edad (redes sociales, contenido para "
                "adultos, suscripciones), la aplicación puede usar tu propia sesión del navegador. Las cookies "
                "se leen localmente en cada descarga: no se guardan ni se envían a ningún otro servicio."
            )
        )
        access_form = QFormLayout()
        access_form.setVerticalSpacing(12)
        self.cookies_combo = QComboBox()
        for value, label in (
            ("", "No usar sesión"),
            ("firefox", "Firefox (recomendado)"),
            ("chrome", "Google Chrome"),
            ("edge", "Microsoft Edge"),
            ("brave", "Brave"),
            ("opera", "Opera"),
            ("vivaldi", "Vivaldi"),
            ("chromium", "Chromium"),
        ):
            self.cookies_combo.addItem(label, value)
        access_form.addRow("Usar sesión del navegador", self.cookies_combo)
        cookies_row = QHBoxLayout()
        self.cookies_file_edit = QLineEdit()
        self.cookies_file_edit.setPlaceholderText("Opcional: archivo cookies.txt exportado (tiene prioridad)")
        cookies_row.addWidget(self.cookies_file_edit, 1)
        cookies_button = make_button("Elegir…", icon_name="file", variant="ghost")
        cookies_button.clicked.connect(self._choose_cookies_file)
        cookies_row.addWidget(cookies_button)
        access_form.addRow("Archivo de cookies", self._row_widget(cookies_row))
        self.fallbacks_check = QCheckBox(
            "Si un sitio falla, probar automáticamente el modo navegador y buscar el vídeo dentro de la página"
        )
        access_form.addRow("", self.fallbacks_check)
        access.body.addLayout(access_form)
        access.body.addWidget(
            Caption(
                "Chrome, Edge y Brave cifran sus cookies en Windows y a veces no pueden leerse mientras el "
                "navegador está abierto; Firefox o un cookies.txt funcionan de forma más fiable. "
                "El contenido con DRM (Netflix, Disney+, Prime Video…) no se puede descargar."
            )
        )
        layout.addWidget(access)

        behavior = Card()
        behavior.body.addWidget(CardTitle("Comportamiento"))
        behavior_form = QFormLayout()
        behavior_form.setVerticalSpacing(12)
        self.language_combo = QComboBox()
        self.language_combo.addItem("Español", "es")
        self.language_combo.addItem("English", "en")
        behavior_form.addRow(tr("settings.language"), self.language_combo)
        self.auto_resume_check = QCheckBox("Reanudar automáticamente la cola pendiente al iniciar")
        behavior_form.addRow("", self.auto_resume_check)
        self.check_updates_check = QCheckBox("Comprobar actualizaciones al iniciar")
        behavior_form.addRow("", self.check_updates_check)
        self.clipboard_check = QCheckBox("Detectar enlaces copiados al portapapeles y analizarlos")
        behavior_form.addRow("", self.clipboard_check)
        self.tray_check = QCheckBox("Mostrar notificaciones de Windows al terminar descargas")
        behavior_form.addRow("", self.tray_check)
        behavior.body.addLayout(behavior_form)
        behavior.body.addWidget(Caption("El cambio de idioma se aplica completamente al reiniciar la aplicación."))
        layout.addWidget(behavior)

        data_card = Card()
        data_card.body.addWidget(CardTitle(tr("settings.data")))
        self.data_label = Caption("")
        self.data_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        data_card.body.addWidget(self.data_label)
        data_buttons = QHBoxLayout()
        open_data = make_button("Abrir carpeta de datos", icon_name="folder", variant="ghost")
        open_data.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.context.paths.data_dir))))
        logs_button = make_button("Abrir registro", icon_name="file", variant="ghost")
        logs_button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.context.paths.logs_dir))))
        data_buttons.addWidget(open_data)
        data_buttons.addWidget(logs_button)
        data_buttons.addStretch(1)
        data_card.body.addLayout(data_buttons)
        layout.addWidget(data_card)

        footer = QHBoxLayout()
        footer.addStretch(1)
        self.save_button = make_button(tr("settings.save"), icon_name="check", variant="primary")
        self.save_button.setMinimumWidth(210)
        self.save_button.clicked.connect(self.save)
        footer.addWidget(self.save_button)
        layout.addLayout(footer)
        layout.addStretch(1)

    @staticmethod
    def _row_widget(layout: QHBoxLayout) -> QWidget:
        widget = QWidget()
        widget.setLayout(layout)
        layout.setContentsMargins(0, 0, 0, 0)
        return widget

    def refresh(self) -> None:
        settings = self.context.settings_store.settings
        self.output_edit.setText(settings.output_dir)
        self.library_edit.setText(settings.library_dir)
        self.concurrent_spin.setValue(settings.max_concurrent)
        self.retries_spin.setValue(settings.retries)
        self.template_edit.setText(settings.filename_template)
        self.subtitles_check.setChecked(settings.download_subtitles)
        self.metadata_json_check.setChecked(settings.write_metadata_json)
        self.embed_metadata_check.setChecked(settings.embed_metadata)
        self.embed_thumbnail_check.setChecked(settings.embed_thumbnail)
        self.conversion_check.setChecked(settings.allow_conversion)
        index = self.language_combo.findData(settings.language)
        self.language_combo.setCurrentIndex(max(0, index))
        self.auto_resume_check.setChecked(settings.auto_resume)
        self.clipboard_check.setChecked(settings.clipboard_monitor)
        index = self.cookies_combo.findData(settings.cookies_browser)
        self.cookies_combo.setCurrentIndex(index if index >= 0 else 0)
        self.cookies_file_edit.setText(settings.cookies_file)
        self.fallbacks_check.setChecked(settings.smart_fallbacks)
        self.tray_check.setChecked(settings.tray_notifications)
        self.rate_spin.setValue(settings.rate_limit_kbps)
        self.fragments_spin.setValue(settings.concurrent_fragments)
        self.playlist_spin.setValue(settings.playlist_limit)
        self.check_updates_check.setChecked(settings.check_updates_on_start)
        self.data_label.setText(
            f"Datos: {self.context.paths.data_dir}\n"
            f"Base de datos: {self.context.paths.database_file}\n"
            f"Registro: {self.context.paths.logs_dir}"
        )

    def _choose_output(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Carpeta de descargas", self.output_edit.text())
        if selected:
            self.output_edit.setText(selected)

    def _choose_library(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Carpeta de biblioteca", self.library_edit.text())
        if selected:
            self.library_edit.setText(selected)

    def _choose_cookies_file(self) -> None:
        selected, _ = QFileDialog.getOpenFileName(
            self, "Archivo de cookies", self.cookies_file_edit.text(), "Cookies (*.txt);;Todos (*.*)"
        )
        if selected:
            self.cookies_file_edit.setText(selected)

    def save(self) -> None:
        cookies_file = self.cookies_file_edit.text().strip()
        if cookies_file and not Path(cookies_file).is_file():
            self._notice("El archivo de cookies no existe.", "error")
            return
        template = self.template_edit.text().strip()
        try:
            validate_template(template)
        except FilenameError as exc:
            self._notice(str(exc), "error")
            return
        output = Path(self.output_edit.text()).expanduser()
        library = Path(self.library_edit.text()).expanduser()
        try:
            output.mkdir(parents=True, exist_ok=True)
            library.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self._notice(f"No se pudieron crear las carpetas: {exc}", "error")
            return
        if not output.is_dir() or not library.is_dir():
            self._notice("Las rutas de descarga y biblioteca deben ser carpetas válidas.", "error")
            return
        current = self.context.settings_store.settings.to_dict()
        current.update(
            {
                "output_dir": str(output),
                "library_dir": str(library),
                "max_concurrent": self.concurrent_spin.value(),
                "retries": self.retries_spin.value(),
                "filename_template": template,
                "download_subtitles": self.subtitles_check.isChecked(),
                "write_metadata_json": self.metadata_json_check.isChecked(),
                "embed_metadata": self.embed_metadata_check.isChecked(),
                "embed_thumbnail": self.embed_thumbnail_check.isChecked(),
                "allow_conversion": self.conversion_check.isChecked(),
                "language": str(self.language_combo.currentData() or "es"),
                "auto_resume": self.auto_resume_check.isChecked(),
                "check_updates_on_start": self.check_updates_check.isChecked(),
                "clipboard_monitor": self.clipboard_check.isChecked(),
                "tray_notifications": self.tray_check.isChecked(),
                "rate_limit_kbps": self.rate_spin.value(),
                "concurrent_fragments": self.fragments_spin.value(),
                "playlist_limit": self.playlist_spin.value(),
                "cookies_browser": str(self.cookies_combo.currentData() or ""),
                "cookies_file": self.cookies_file_edit.text().strip(),
                "smart_fallbacks": self.fallbacks_check.isChecked(),
            }
        )
        settings = Settings.from_dict(current).normalized(self.context.paths)
        self.context.apply_settings(settings)
        self.refresh()
        self._notice(tr("settings.saved"), "info")
        self.settings_saved.emit()

    def _notice(self, text: str, kind: str) -> None:
        self.notice.setProperty("errorBox", kind == "error")
        self.notice.setProperty("accent", kind != "error")
        self.notice.style().unpolish(self.notice)
        self.notice.style().polish(self.notice)
        self.notice.set_text(text)
        self.notice.setVisible(True)
