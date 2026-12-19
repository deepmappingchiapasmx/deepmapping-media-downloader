from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from deep_media_downloader.core.database import Job, pending_job
from deep_media_downloader.core.errors import AnalysisError, DuplicateDownloadError, friendly_error
from deep_media_downloader.core.format_selection import (
    available_qualities,
    default_profile_options,
    select_tracks,
    valid_formats_for_mode,
)
from deep_media_downloader.core.i18n import tr
from deep_media_downloader.core.models import (
    AUDIO_FORMATS,
    DownloadOptions,
    MediaInfo,
    PlaylistInfo,
    VIDEO_CONTAINERS,
    codec_label,
    human_bitrate,
    human_duration,
    human_size,
)
from deep_media_downloader.core.media_analyzer import MediaAnalyzer
from deep_media_downloader.core.security import extract_urls
from deep_media_downloader.ui import icons, theme
from deep_media_downloader.ui.context import AppContext
from deep_media_downloader.ui.dialogs import BatchUrlDialog, PlaylistDialog
from deep_media_downloader.ui.widgets import (
    Badge,
    Card,
    CardTitle,
    Caption,
    EmptyState,
    MutedLabel,
    NoticeBox,
    ThumbnailView,
    make_button,
)


class AnalyzeThread(QThread):
    succeeded = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, analyzer: MediaAnalyzer, url: str, parent: QWidget | None = None, *, playlist_limit: int = 500):
        super().__init__(parent)
        self.analyzer = analyzer
        self.url = url
        self.playlist_limit = playlist_limit
        self.smart_fallbacks = True

    def run(self) -> None:
        try:
            media = self.analyzer.analyze(
                self.url,
                allow_playlist=True,
                playlist_limit=self.playlist_limit,
                progress=self.progress.emit,
                smart_fallbacks=self.smart_fallbacks,
            )
            self.succeeded.emit(media)
        except AnalysisError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            info = friendly_error(exc)
            message = info.message
            if info.hint:
                message += f" {info.hint}"
            self.failed.emit(message)


MODE_LABELS = {
    "video_audio": "Vídeo + audio",
    "video": "Solo vídeo",
    "audio": "Solo audio",
}
MODE_DESCRIPTIONS = {
    "video_audio": "Mejor vídeo + mejor audio, unidos sin pérdida cuando sea posible.",
    "video": "Pista de vídeo sin audio; extracción sin recodificar cuando sea posible.",
    "audio": "Audio original de mayor calidad; conversión solo si la eliges.",
}
PROFILE_LABELS = {
    "original": "ORIGINAL MASTER",
    "vj": "VIDEOMAPPING / VJ",
    "audio": "AUDIO PRODUCTION",
    "universal": "UNIVERSAL MP4",
    "archive": "ARCHIVO DIGITAL",
}
PROFILE_DESCRIPTIONS = {
    "original": "Máxima calidad disponible, sin recodificación cuando sea posible.",
    "vj": "Vídeo sin audio, pensado para producción visual y VJ.",
    "audio": "Extracción de audio original o conversión opcional para producción.",
    "universal": "MP4 compatible con reproductores y editores habituales.",
    "archive": "Conservación de recursos, metadatos y subtítulos.",
}
FORMAT_LABELS = {
    "auto": "AUTO / original",
    "mp4": "MP4",
    "mkv": "MKV",
    "webm": "WEBM",
    "mov": "MOV",
    "avi": "AVI",
    "ts": "TS",
    "m4a": "M4A",
    "aac": "AAC",
    "opus": "OPUS",
    "wav": "WAV",
    "flac": "FLAC",
    "mp3": "MP3",
    "ogg": "OGG",
}


class NewDownloadPage(QWidget):
    open_queue = Signal()
    notify = Signal(str, str)

    def __init__(self, context: AppContext, parent: QWidget | None = None):
        super().__init__(parent)
        self.context = context
        self.current_media: MediaInfo | None = None
        self._analyze_thread: AnalyzeThread | None = None
        self._updating = False
        self._tech_labels: dict[str, QLabel] = {}
        self._auto_enqueue = False
        self.setObjectName("Page")
        self.setAcceptDrops(True)
        self._build()

    # ------------------------------------------------------------------ UI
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
        layout.setContentsMargins(0, 0, 0, 8)
        layout.setSpacing(18)
        scroll.setWidget(container)
        outer.addWidget(scroll)

        layout.addWidget(self._build_url_card())

        split = QHBoxLayout()
        split.setSpacing(18)
        split.addWidget(self._build_media_card(), 5)
        split.addWidget(self._build_options_card(), 4)
        layout.addLayout(split)
        layout.addStretch(1)

    def _build_url_card(self) -> Card:
        card = Card(margins=(20, 18, 20, 16))
        header = QHBoxLayout()
        title = CardTitle(tr("url.label"))
        header.addWidget(title)
        header.addStretch(1)
        hint_icon = QLabel()
        hint_icon.setPixmap(icons.svg_pixmap("shield", 14, theme.CYAN))
        hint = QLabel(tr("url.hint"))
        hint.setProperty("role", "caption")
        header.addWidget(hint_icon)
        header.addWidget(hint)
        card.body.addLayout(header)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText(tr("url.placeholder"))
        self.url_edit.setClearButtonEnabled(True)
        self.url_edit.setMinimumHeight(42)
        self.url_edit.returnPressed.connect(self.analyze)
        row.addWidget(self.url_edit, 1)

        self.analyze_button = make_button(tr("url.analyze"), icon_name="analyze", variant="primary")
        self.analyze_button.setMinimumWidth(190)
        self.analyze_button.clicked.connect(self.analyze)
        row.addWidget(self.analyze_button)
        card.body.addLayout(row)

        shortcuts = QHBoxLayout()
        shortcuts.setSpacing(8)
        self.quick_button = make_button("Pegar y descargar", icon_name="download", variant="primary")
        self.quick_button.setToolTip(
            "Pega el enlace copiado, lo analiza y lo añade a la cola con la mejor calidad, sin más pasos (Ctrl+Shift+V)"
        )
        self.quick_button.clicked.connect(self.quick_download)
        shortcuts.addWidget(self.quick_button)
        self.paste_button = make_button(tr("url.paste"), icon_name="paste", variant="ghost")
        self.paste_button.setToolTip("Pegar desde el portapapeles y analizar")
        self.paste_button.clicked.connect(self.paste)
        shortcuts.addWidget(self.paste_button)
        self.batch_button = make_button("Varias URLs", icon_name="queue", variant="ghost")
        self.batch_button.setToolTip("Pega una lista de enlaces y añádelos todos a la cola")
        self.batch_button.clicked.connect(lambda: self.open_batch_dialog(""))
        shortcuts.addWidget(self.batch_button)
        shortcuts.addStretch(1)
        card.body.addLayout(shortcuts)

        self.url_status = QLabel("")
        self.url_status.setProperty("role", "caption")
        self.url_status.setVisible(False)
        card.body.addWidget(self.url_status)
        drop_hint = QLabel(
            "Consejo: arrastra enlaces a esta ventana, pega varios a la vez o usa listas y canales completos."
        )
        drop_hint.setProperty("role", "caption")
        card.body.addWidget(drop_hint)
        self.url_error = NoticeBox("error", "")
        card.body.addWidget(self.url_error)
        return card

    def _build_media_card(self) -> Card:
        card = Card()
        header = QHBoxLayout()
        title = CardTitle(tr("media.title"))
        header.addWidget(title)
        header.addStretch(1)
        self.media_badge = Badge("SIN ANALIZAR", "muted")
        header.addWidget(self.media_badge)
        card.body.addLayout(header)

        self.media_empty = EmptyState(
            "film",
            tr("empty.title"),
            tr("empty.body"),
        )
        card.body.addWidget(self.media_empty)

        self.media_result = QWidget()
        result = QVBoxLayout(self.media_result)
        result.setContentsMargins(0, 0, 0, 0)
        result.setSpacing(14)
        self.thumbnail = ThumbnailView()
        result.addWidget(self.thumbnail)

        self.media_title = QLabel(tr("media.no_title"))
        self.media_title.setProperty("role", "sectionTitle")
        self.media_title.setWordWrap(True)
        self.media_title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        result.addWidget(self.media_title)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(8)
        self.platform_badge = Badge("—", "cyan")
        self.media_author = MutedLabel("—")
        self.media_date = Caption("—")
        meta_row.addWidget(self.platform_badge)
        meta_row.addWidget(self.media_author, 1)
        meta_row.addWidget(self.media_date)
        result.addLayout(meta_row)

        self.media_description = MutedLabel("")
        self.media_description.setMaximumHeight(62)
        self.media_description.setToolTip("")
        result.addWidget(self.media_description)

        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(10)
        tech_items = [
            ("resolution", tr("media.resolution")),
            ("fps", tr("media.fps")),
            ("vcodec", tr("media.vcodec")),
            ("acodec", tr("media.acodec")),
            ("bitrate", tr("media.bitrate")),
            ("container", tr("media.container")),
            ("size", tr("media.size")),
            ("hdr", tr("media.hdr")),
            ("formats", tr("media.formats")),
            ("subtitles", tr("media.subtitles")),
        ]
        for index, (key, label_text) in enumerate(tech_items):
            column = (index % 2) * 2
            row = index // 2
            label = Caption(label_text)
            value = QLabel("—")
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            value.setWordWrap(True)
            value.setProperty("role", "muted")
            self._tech_labels[key] = value
            grid.addWidget(label, row, column)
            grid.addWidget(value, row, column + 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        result.addLayout(grid)

        self.media_warning = NoticeBox("warning", "")
        result.addWidget(self.media_warning)
        self.media_result.setVisible(False)
        card.body.addWidget(self.media_result)
        return card

    def _build_options_card(self) -> Card:
        card = Card()
        card.body.setSpacing(10)
        header = QHBoxLayout()
        header.addWidget(CardTitle(tr("settings.title")))
        header.addStretch(1)
        self.conversion_badge = Badge("—", "muted")
        header.addWidget(self.conversion_badge)
        card.body.addLayout(header)

        profile_label = Caption(tr("settings.profile"))
        card.body.addWidget(profile_label)
        self.profile_combo = QComboBox()
        for key in ("original", "vj", "audio", "universal", "archive"):
            self.profile_combo.addItem(PROFILE_LABELS[key], key)
        self.profile_combo.currentIndexChanged.connect(self._profile_changed)
        card.body.addWidget(self.profile_combo)
        self.profile_description = Caption(PROFILE_DESCRIPTIONS["original"])
        card.body.addWidget(self.profile_description)

        card.body.addWidget(Caption(tr("settings.mode")))
        mode_row = QHBoxLayout()
        mode_row.setSpacing(6)
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.mode_buttons: dict[str, QPushButton] = {}
        for key in ("video_audio", "video", "audio"):
            button = QPushButton(MODE_LABELS[key])
            button.setCheckable(True)
            button.setProperty("modeButton", True)
            button.setProperty("mode", key)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(self._mode_changed)
            self.mode_group.addButton(button)
            self.mode_buttons[key] = button
            mode_row.addWidget(button)
        self.mode_buttons["video_audio"].setChecked(True)
        card.body.addLayout(mode_row)
        self.mode_description = Caption(MODE_DESCRIPTIONS["video_audio"])
        card.body.addWidget(self.mode_description)

        row = QHBoxLayout()
        row.setSpacing(12)
        quality_col = QVBoxLayout()
        quality_col.setSpacing(6)
        quality_col.addWidget(Caption(tr("settings.quality")))
        self.quality_combo = QComboBox()
        self.quality_combo.addItem("AUTO / original", "auto")
        self.quality_combo.currentIndexChanged.connect(self._refresh_selection)
        quality_col.addWidget(self.quality_combo)
        row.addLayout(quality_col, 1)

        format_col = QVBoxLayout()
        format_col.setSpacing(6)
        format_col.addWidget(Caption(tr("settings.format")))
        self.format_combo = QComboBox()
        self.format_combo.currentIndexChanged.connect(self._refresh_selection)
        format_col.addWidget(self.format_combo)
        row.addLayout(format_col, 1)
        card.body.addLayout(row)

        card.body.addWidget(Caption(tr("settings.folder")))
        folder_row = QHBoxLayout()
        folder_row.setSpacing(8)
        self.folder_edit = QLineEdit(self.context.settings_store.settings.output_dir)
        self.folder_edit.setReadOnly(True)
        folder_row.addWidget(self.folder_edit, 1)
        folder_button = make_button(tr("settings.choose_folder"), icon_name="folder", variant="ghost")
        folder_button.clicked.connect(self.choose_folder)
        folder_row.addWidget(folder_button)
        card.body.addLayout(folder_row)

        card.body.addWidget(Caption(tr("settings.metadata")))
        self.subtitles_check = QCheckBox(tr("settings.subtitles"))
        self.metadata_json_check = QCheckBox(tr("settings.metadata_json"))
        self.embed_metadata_check = QCheckBox(tr("settings.embed_metadata"))
        self.embed_thumbnail_check = QCheckBox(tr("settings.embed_thumbnail"))
        self.conversion_check = QCheckBox(tr("settings.allow_conversion"))
        metadata_grid = QGridLayout()
        metadata_grid.setHorizontalSpacing(16)
        metadata_grid.setVerticalSpacing(8)
        for index, checkbox in enumerate(
            (
                self.subtitles_check,
                self.metadata_json_check,
                self.embed_metadata_check,
                self.embed_thumbnail_check,
            )
        ):
            checkbox.toggled.connect(self._refresh_selection)
            metadata_grid.addWidget(checkbox, index // 2, index % 2)
        card.body.addLayout(metadata_grid)
        self.conversion_check.toggled.connect(self._refresh_selection)
        card.body.addWidget(self.conversion_check)
        settings = self.context.settings_store.settings
        self.subtitles_check.setChecked(settings.download_subtitles)
        self.metadata_json_check.setChecked(settings.write_metadata_json)
        self.embed_metadata_check.setChecked(settings.embed_metadata)
        self.embed_thumbnail_check.setChecked(settings.embed_thumbnail)
        self.conversion_check.setChecked(settings.allow_conversion)

        self.selection_summary = MutedLabel("")
        card.body.addWidget(self.selection_summary)
        self.download_button = make_button(tr("settings.download"), icon_name="download", variant="primary")
        self.download_button.setMinimumHeight(48)
        self.download_button.setEnabled(False)
        self.download_button.clicked.connect(self.add_download)
        card.body.addWidget(self.download_button)

        self._refresh_formats()
        return card

    # -------------------------------------------------------------- actions
    def paste(self) -> None:
        clipboard = QGuiApplication.clipboard()
        text = clipboard.text().strip()
        if not text:
            self.url_status.setText("El portapapeles está vacío.")
            self.url_status.setVisible(True)
            return
        if not self.receive_text(text):
            self.url_edit.setText(text)
            self.url_edit.setFocus()

    def quick_download(self) -> None:
        """Un clic: pegar, analizar y encolar con la mejor calidad sin pérdida."""
        text = QGuiApplication.clipboard().text().strip()
        urls = extract_urls(text)
        if not urls:
            self.url_error.set_text("El portapapeles no contiene un enlace. Copia la URL del vídeo y vuelve a pulsar.")
            return
        if len(urls) > 1:
            mode, container = self._current_mode_and_container()
            self.enqueue_urls([(url, url, {}) for url in urls], mode=mode, quality="auto", container="auto")
            return
        self.url_edit.setText(urls[0])
        self._auto_enqueue = True
        self.analyze()

    def receive_text(self, text: str, *, auto_analyze: bool = True) -> bool:
        """Recibe texto (pegado, arrastrado, portapapeles o segunda instancia).

        Una URL se coloca en el campo y se analiza; varias abren el diálogo de
        lote. Devuelve ``False`` si el texto no contiene URLs.
        """
        urls = extract_urls(text)
        if not urls:
            return False
        if len(urls) == 1:
            self.url_edit.setText(urls[0])
            if auto_analyze:
                self.analyze()
            return True
        self.open_batch_dialog("\n".join(urls))
        return True

    # ---------------------------------------------------------- drag & drop
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802 - API Qt
        mime = event.mimeData()
        if mime.hasUrls() or mime.hasText():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802 - API Qt
        mime = event.mimeData()
        parts = [url.toString() for url in mime.urls() if url.scheme() in {"http", "https"}]
        if mime.hasText():
            parts.append(mime.text())
        if self.receive_text("\n".join(parts)):
            event.acceptProposedAction()
        else:
            self.url_error.set_text("Lo que soltaste no contiene enlaces HTTP/HTTPS.")

    def choose_folder(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, tr("settings.folder"), self.folder_edit.text())
        if selected:
            self.folder_edit.setText(selected)
            self.context.settings_store.update(output_dir=selected)

    def analyze(self) -> None:
        if self._analyze_thread and self._analyze_thread.isRunning():
            return
        url = self.url_edit.text().strip()
        if not url:
            self.url_error.set_text("Introduce una URL para analizar.")
            return
        found = extract_urls(url)
        if len(found) > 1:
            self.open_batch_dialog("\n".join(found))
            return
        if len(found) == 1 and found[0] != url:
            url = found[0]
            self.url_edit.setText(url)
        self.url_error.set_text("")
        self.url_status.setText(tr("url.analyzing"))
        self.url_status.setVisible(True)
        self.analyze_button.setEnabled(False)
        self.analyze_button.setText(tr("url.analyzing"))
        self.download_button.setEnabled(False)
        self.media_badge.set_kind("muted", "ANALIZANDO")
        thread = AnalyzeThread(
            self.context.analyzer,
            url,
            self,
            playlist_limit=self.context.settings_store.settings.playlist_limit,
        )
        thread.smart_fallbacks = self.context.settings_store.settings.smart_fallbacks
        thread.progress.connect(self._analysis_progress)
        thread.succeeded.connect(self._analysis_succeeded)
        thread.failed.connect(self._analysis_failed)
        # Se suelta la referencia antes de destruir el hilo: antes se consultaba
        # isRunning() sobre un objeto C++ ya eliminado y el botón Analizar
        # dejaba de responder tras el primer análisis.
        thread.finished.connect(self._analyze_thread_done)
        thread.finished.connect(thread.deleteLater)
        self._analyze_thread = thread
        thread.start()

    def _analyze_thread_done(self) -> None:
        self._analyze_thread = None

    def is_analyzing(self) -> bool:
        return self._analyze_thread is not None

    def _analysis_progress(self, text: str) -> None:
        self.url_status.setText(text)
        self.url_status.setVisible(True)

    def _analysis_finished(self) -> None:
        self.analyze_button.setEnabled(True)
        self.analyze_button.setText(tr("url.analyze"))
        self.url_status.setVisible(False)

    def _analysis_succeeded(self, media: object) -> None:
        if isinstance(media, PlaylistInfo):
            self._auto_enqueue = False
            self._analysis_finished()
            self.media_badge.set_kind("cyan", "LISTA")
            self.open_playlist_dialog(media)
            return
        if not isinstance(media, MediaInfo):
            self._analysis_failed("El analizador devolvió datos no válidos.")
            return
        self.current_media = media
        self._analysis_finished()
        self.media_empty.setVisible(False)
        self.media_result.setVisible(True)
        self.media_badge.set_kind("success" if not media.has_drm else "error", "DRM" if media.has_drm else "ANALIZADO")
        self.media_title.setText(media.display_title)
        self.platform_badge.set_kind("cyan", media.platform or "—")
        self.media_author.setText(media.author or "Autor no disponible")
        self.media_date.setText(media.date_label or "")
        self.thumbnail.set_image(media.thumbnail_path or None)
        self.media_description.setText(media.description or "")
        self.media_description.setToolTip(media.description or "")
        self.media_description.setVisible(bool(media.description))
        video = media.best_video
        audio = media.best_audio
        size_label, size_kind = media.display_size
        bitrate = max((item.tbr or item.vbr or item.abr or 0) for item in media.formats) if media.formats else 0
        self._tech_labels["resolution"].setText(video.resolution if video else "—")
        self._tech_labels["fps"].setText(video.fps_label if video else "—")
        self._tech_labels["vcodec"].setText(codec_label(video.vcodec, "video") if video else "—")
        self._tech_labels["acodec"].setText(codec_label(audio.acodec, "audio") if audio else "—")
        self._tech_labels["bitrate"].setText(human_bitrate(bitrate))
        self._tech_labels["container"].setText((video.ext if video else (media.formats[0].ext if media.formats else "—")).upper() or "—")
        self._tech_labels["size"].setText(f"{size_label} · {size_kind}" if size_label != "—" else "desconocido")
        self._tech_labels["hdr"].setText(media.hdr_label)
        self._tech_labels["formats"].setText(str(len(media.formats)))
        self._tech_labels["subtitles"].setText(str(media.subtitle_count))
        warnings = []
        if media.has_drm:
            warnings.append("Contenido protegido con DRM: la descarga no está permitida.")
        if media.is_live:
            warnings.append(
                "Emisión en directo o programada: podrás descargarla cuando termine y se publique la grabación."
            )
        if not media.best_audio and media.best_video:
            warnings.append("No se detectó una pista de audio independiente.")
        self.media_warning.set_text(" ".join(warnings))
        self._refresh_quality_options()
        self._refresh_formats()
        self._refresh_selection()
        if media.method == "sniffer":
            self.notify.emit("Vídeo encontrado dentro de la página (método alternativo).", "info")
        if self._auto_enqueue:
            self._auto_enqueue = False
            if self.download_button.isEnabled():
                self.add_download()
            else:
                self.url_error.set_text(
                    "Analizado, pero la combinación elegida necesita revisión: ajusta las opciones y pulsa Descargar."
                )

    def _analysis_failed(self, message: str) -> None:
        self._auto_enqueue = False
        self._analysis_finished()
        self.media_badge.set_kind("error", "ERROR")
        self.url_error.set_text(message)
        self.media_warning.set_text("")
        self.download_button.setEnabled(False)

    def _selected_mode(self) -> str:
        for mode, button in self.mode_buttons.items():
            if button.isChecked():
                return mode
        return "video_audio"

    def _profile_changed(self) -> None:
        if self._updating:
            return
        profile = self.profile_combo.currentData()
        if not isinstance(profile, str):
            return
        self.profile_description.setText(PROFILE_DESCRIPTIONS.get(profile, ""))
        defaults = default_profile_options(profile)
        self._updating = True
        try:
            mode = str(defaults.get("mode", "video_audio"))
            if mode in self.mode_buttons:
                self.mode_buttons[mode].setChecked(True)
                self.mode_description.setText(MODE_DESCRIPTIONS.get(mode, ""))
            container = str(defaults.get("container", "auto"))
            self._refresh_formats(container)
            if "download_subtitles" in defaults:
                self.subtitles_check.setChecked(bool(defaults["download_subtitles"]))
            if "write_metadata_json" in defaults:
                self.metadata_json_check.setChecked(bool(defaults["write_metadata_json"]))
            if "embed_metadata" in defaults:
                self.embed_metadata_check.setChecked(bool(defaults["embed_metadata"]))
            if "embed_thumbnail" in defaults:
                self.embed_thumbnail_check.setChecked(bool(defaults["embed_thumbnail"]))
            if "allow_conversion" in defaults:
                self.conversion_check.setChecked(bool(defaults["allow_conversion"]))
        finally:
            self._updating = False
        self._refresh_quality_options()
        self._refresh_formats()
        self._refresh_selection()

    def _mode_changed(self) -> None:
        if self._updating:
            return
        mode = self._selected_mode()
        self.mode_description.setText(MODE_DESCRIPTIONS.get(mode, ""))
        self._refresh_quality_options()
        self._refresh_formats()
        self._refresh_selection()

    def _refresh_quality_options(self) -> None:
        current = self.quality_combo.currentData()
        self._updating = True
        try:
            self.quality_combo.clear()
            if self.current_media is None:
                self.quality_combo.addItem("AUTO / original", "auto")
            else:
                for value, label in available_qualities(self.current_media, self._selected_mode()):
                    self.quality_combo.addItem(label, value)
            index = self.quality_combo.findData(current)
            self.quality_combo.setCurrentIndex(index if index >= 0 else 0)
        finally:
            self._updating = False

    def _refresh_formats(self, preferred: str | None = None) -> None:
        mode = self._selected_mode()
        choices = valid_formats_for_mode(mode)
        current = preferred if preferred is not None else self.format_combo.currentData()
        self._updating = True
        try:
            self.format_combo.clear()
            for value in choices:
                label = FORMAT_LABELS.get(value, value.upper())
                if value == "auto":
                    label = "AUTO — recomendado" if mode != "audio" else "AUTO — códec original"
                self.format_combo.addItem(label, value)
            index = self.format_combo.findData(current)
            self.format_combo.setCurrentIndex(index if index >= 0 else 0)
        finally:
            self._updating = False

    def _build_options(self) -> DownloadOptions:
        return DownloadOptions(
            mode=self._selected_mode(),
            profile=str(self.profile_combo.currentData() or "original"),
            quality=str(self.quality_combo.currentData() or "auto"),
            container=str(self.format_combo.currentData() or "auto"),
            output_dir=self.folder_edit.text().strip(),
            download_subtitles=self.subtitles_check.isChecked(),
            write_metadata_json=self.metadata_json_check.isChecked(),
            embed_metadata=self.embed_metadata_check.isChecked(),
            embed_thumbnail=self.embed_thumbnail_check.isChecked(),
            allow_conversion=self.conversion_check.isChecked(),
            filename_template=self.context.settings_store.settings.filename_template,
        )

    def _refresh_selection(self) -> None:
        if self._updating or not hasattr(self, "selection_summary"):
            return
        self.selection_summary.setText("")
        self.conversion_badge.set_kind("muted", "—")
        self.download_button.setEnabled(False)
        if self.current_media is None:
            return
        if self.current_media.has_drm:
            self.conversion_badge.set_kind("error", "DRM")
            self.selection_summary.setText("El contenido está protegido y no se puede descargar.")
            return
        try:
            options = self._build_options()
            selection = select_tracks(self.current_media, options)
        except AnalysisError as exc:
            self.conversion_badge.set_kind("error", "NO DISPONIBLE")
            self.selection_summary.setText(str(exc))
            return
        except Exception as exc:
            self.conversion_badge.set_kind("error", "ERROR")
            self.selection_summary.setText(str(exc))
            return
        details = [
            selection.summary(),
            f"Salida: {selection.output_ext.upper()}",
        ]
        if selection.total_size:
            details.append(f"{human_size(selection.total_size)} ({'exacto' if selection.size_kind == 'exact' else 'estimado'})")
        self.selection_summary.setText(" · ".join(details))
        if selection.requires_conversion:
            self.conversion_badge.set_kind("warning", "RECODIFICACIÓN")
            if not self.conversion_check.isChecked():
                self.selection_summary.setText(
                    self.selection_summary.text()
                    + "  ·  Activa «Permitir recodificación» para usar este contenedor."
                )
            else:
                self.selection_summary.setText(
                    self.selection_summary.text() + "  ·  Se recodificarán las pistas incompatibles."
                )
        else:
            self.conversion_badge.set_kind("success", "SIN PÉRDIDA")
        enabled = not selection.requires_conversion or self.conversion_check.isChecked()
        self.download_button.setEnabled(enabled)
        if not enabled:
            self.download_button.setToolTip("El contenedor requiere recodificación. Actívala o elige MKV/AUTO.")

    def add_download(self) -> None:
        if self.current_media is None:
            self.url_error.set_text("Analiza una URL antes de descargar.")
            return
        options = self._build_options()
        if not options.output_dir:
            self.url_error.set_text("Selecciona una carpeta de destino.")
            return
        try:
            Path(options.output_dir).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.url_error.set_text(f"No se puede escribir en la carpeta de destino: {exc}")
            return
        job = Job.new(url=self.current_media.url, media=self.current_media, options=options)
        try:
            self.context.queue.enqueue(job)
        except DuplicateDownloadError as exc:
            self.url_error.set_text(str(exc))
            return
        except Exception as exc:
            info = friendly_error(exc)
            self.url_error.set_text(info.message)
            return
        self.url_error.set_text("")
        self.context.settings_store.update(output_dir=options.output_dir)
        self.notify.emit(f"«{job.title}» se añadió a la cola.", "success")
        self.open_queue.emit()

    # ------------------------------------------------------------ lotes
    def _batch_options(self, mode: str, quality: str, container: str) -> DownloadOptions | None:
        output_dir = self.folder_edit.text().strip()
        if not output_dir:
            self.url_error.set_text("Selecciona una carpeta de destino.")
            return None
        try:
            Path(output_dir).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.url_error.set_text(f"No se puede escribir en la carpeta de destino: {exc}")
            return None
        return DownloadOptions(
            mode=mode,
            profile=str(self.profile_combo.currentData() or "original"),
            quality=quality,
            container=container,
            output_dir=output_dir,
            download_subtitles=self.subtitles_check.isChecked(),
            write_metadata_json=self.metadata_json_check.isChecked(),
            embed_metadata=self.embed_metadata_check.isChecked(),
            embed_thumbnail=self.embed_thumbnail_check.isChecked(),
            # En lote no se puede revisar cada códec: se permite recodificar
            # solo si el usuario eligió un contenedor concreto.
            allow_conversion=self.conversion_check.isChecked() or container != "auto",
            filename_template=self.context.settings_store.settings.filename_template,
        )

    def enqueue_urls(
        self, items: list[tuple[str, str, dict[str, str]]], *, mode: str, quality: str, container: str, platform: str = ""
    ) -> int:
        """Encola ``(url, título, cabeceras)`` sin analizarlos aún. Devuelve cuántos se añadieron."""
        options = self._batch_options(mode, quality, container)
        if options is None:
            return 0
        jobs = []
        for item in items:
            url, title = item[0], item[1]
            headers = item[2] if len(item) > 2 and item[2] else {}
            item_options = DownloadOptions.from_dict({**options.to_dict(), "http_headers": dict(headers)})
            jobs.append(pending_job(url=url, options=item_options, title=title, platform=platform))
        try:
            added, duplicates = self.context.queue.enqueue_many(jobs)
        except Exception as exc:
            self.url_error.set_text(friendly_error(exc).message)
            return 0
        self.context.settings_store.update(output_dir=options.output_dir)
        message = f"Se añadieron {len(added)} descarga(s) a la cola."
        if duplicates:
            message += f" {len(duplicates)} ya estaban en la cola o descargadas."
        self.notify.emit(message, "success" if added else "info")
        if added:
            self.open_queue.emit()
        return len(added)

    def _current_mode_and_container(self) -> tuple[str, str]:
        return self._selected_mode(), str(self.format_combo.currentData() or "auto")

    def open_batch_dialog(self, text: str = "") -> None:
        mode, container = self._current_mode_and_container()
        dialog = BatchUrlDialog(text, mode=mode, container=container, parent=self)
        if dialog.exec() != BatchUrlDialog.DialogCode.Accepted:
            return
        urls = dialog.urls()
        if urls:
            self.enqueue_urls(
                [(url, url, {}) for url in urls],
                mode=dialog.options.mode,
                quality=dialog.options.quality,
                container=dialog.options.container,
            )

    def open_playlist_dialog(self, playlist: PlaylistInfo) -> None:
        mode, container = self._current_mode_and_container()
        dialog = PlaylistDialog(playlist, mode=mode, container=container, parent=self)
        if dialog.exec() != PlaylistDialog.DialogCode.Accepted:
            self.media_badge.set_kind("muted", "SIN ANALIZAR")
            return
        entries = dialog.selected_entries()
        self.enqueue_urls(
            [(entry.url, entry.display_title, entry.http_headers) for entry in entries],
            mode=dialog.options.mode,
            quality=dialog.options.quality,
            container=dialog.options.container,
            platform=playlist.platform,
        )
