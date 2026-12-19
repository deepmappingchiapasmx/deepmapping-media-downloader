from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCloseEvent, QDesktopServices, QDragEnterEvent, QDropEvent, QGuiApplication, QKeySequence, QResizeEvent, QShortcut
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QMenu,
    QSystemTrayIcon,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import QUrl

from deep_media_downloader import APP_DISPLAY_NAME, __version__
from deep_media_downloader.core.i18n import tr
from deep_media_downloader.core.security import extract_urls
from deep_media_downloader.ui import icons, theme
from deep_media_downloader.ui.context import AppContext
from deep_media_downloader.ui.pages.history import HistoryPage
from deep_media_downloader.ui.pages.library import LibraryPage
from deep_media_downloader.ui.pages.new_download import NewDownloadPage
from deep_media_downloader.ui.pages.queue import QueuePage
from deep_media_downloader.ui.pages.settings import SettingsPage
from deep_media_downloader.ui.pages.system import SystemPage
from deep_media_downloader.ui.widgets import Badge, Caption, NavButton, Separator


class Toast(QFrame):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setProperty("kind", "info")
        self.setVisible(False)
        self.setMaximumWidth(460)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 11, 14, 11)
        layout.setSpacing(10)
        self.icon_label = QLabel()
        layout.addWidget(self.icon_label, alignment=Qt.AlignmentFlag.AlignTop)
        self.text_label = QLabel()
        self.text_label.setWordWrap(True)
        layout.addWidget(self.text_label, 1)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self._kind = "info"

    def show_message(self, text: str, kind: str = "info", duration: int = 6500) -> None:
        self._kind = kind
        self.setProperty("kind", kind)
        name = {"success": "check", "error": "alert", "info": "info"}.get(kind, "info")
        color = {"success": theme.SUCCESS, "error": theme.ERROR, "info": theme.CYAN}.get(kind, theme.CYAN)
        self.icon_label.setPixmap(icons.svg_pixmap(name, 18, color))
        self.text_label.setText(text)
        self.style().unpolish(self)
        self.style().polish(self)
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self._timer.start(duration)

    def reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        width = min(460, max(280, parent.width() - 80))
        self.setFixedWidth(width)
        self.adjustSize()
        self.move(
            max(20, parent.width() - self.width() - 28),
            max(20, parent.height() - self.height() - 26),
        )


class MainWindow(QMainWindow):
    PAGE_ORDER = ("new", "queue", "history", "library", "settings", "system")
    NAV_ICONS = {
        "new": "download",
        "queue": "queue",
        "history": "history",
        "library": "library",
        "settings": "settings",
        "system": "system",
    }

    def __init__(self, context: AppContext):
        super().__init__()
        self.context = context
        self._closing = False
        self._instance_server: QLocalServer | None = None
        self.setWindowTitle(f"{APP_DISPLAY_NAME} {__version__}")
        self.setWindowIcon(icons.app_icon())
        self.setMinimumSize(1180, 760)
        self._restore_geometry()
        self._build()
        self._bind()
        self.setAcceptDrops(True)
        # No reaccionar a lo que ya estaba copiado antes de abrir la aplicación.
        self._last_clipboard = QGuiApplication.clipboard().text().strip()
        self._build_tray()
        self._build_shortcuts()
        QGuiApplication.clipboard().dataChanged.connect(self._on_clipboard_changed)
        self.show_page(self.context.settings.last_page, save=False)
        if self.context.settings.auto_resume:
            QTimer.singleShot(600, self.context.queue.resume_all)
        if self.context.settings.check_updates_on_start:
            QTimer.singleShot(1500, self.system_page.check_updates)

    # ------------------------------------------------------------------ UI
    def _restore_geometry(self) -> None:
        settings = self.context.settings
        width = settings.window_width
        height = settings.window_height
        screen = self.screen()
        if screen is not None:
            available = screen.availableGeometry()
            width = min(width, max(1100, available.width() - 40))
            height = min(height, max(720, available.height() - 40))
        self.resize(width, height)

    def _build(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        root_layout.addWidget(self._build_sidebar())

        content_shell = QFrame()
        content_shell.setObjectName("ContentShell")
        content_layout = QVBoxLayout(content_shell)
        content_layout.setContentsMargins(32, 26, 32, 18)
        content_layout.setSpacing(18)
        root_layout.addWidget(content_shell, 1)

        header = QHBoxLayout()
        header.setSpacing(16)
        titles = QVBoxLayout()
        titles.setSpacing(4)
        self.header_title = QLabel("")
        self.header_title.setProperty("role", "pageTitle")
        self.header_subtitle = QLabel("")
        self.header_subtitle.setProperty("role", "pageSubtitle")
        self.header_subtitle.setWordWrap(True)
        titles.addWidget(self.header_title)
        titles.addWidget(self.header_subtitle)
        header.addLayout(titles, 1)

        header_actions = QHBoxLayout()
        header_actions.setSpacing(8)
        self.system_chip = Badge("COMPROBANDO", "muted")
        header_actions.addWidget(self.system_chip)
        self.open_folder_button = QPushButton()
        self.open_folder_button.setProperty("variant", "icon")
        self.open_folder_button.setIcon(icons.icon("folder", 18, theme.MUTED))
        self.open_folder_button.setIconSize(QSize(18, 18))
        self.open_folder_button.setFixedSize(36, 36)
        self.open_folder_button.setToolTip("Abrir carpeta de descargas")
        self.open_folder_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_folder_button.clicked.connect(self._open_download_folder)
        header_actions.addWidget(self.open_folder_button)
        header.addLayout(header_actions)
        content_layout.addLayout(header)

        self.stack = QStackedWidget()
        self.new_page = NewDownloadPage(self.context)
        self.queue_page = QueuePage(self.context)
        self.history_page = HistoryPage(self.context)
        self.library_page = LibraryPage(self.context)
        self.settings_page = SettingsPage(self.context)
        self.system_page = SystemPage(self.context)
        self.pages = {
            "new": self.new_page,
            "queue": self.queue_page,
            "history": self.history_page,
            "library": self.library_page,
            "settings": self.settings_page,
            "system": self.system_page,
        }
        for key in self.PAGE_ORDER:
            self.stack.addWidget(self.pages[key])
        content_layout.addWidget(self.stack, 1)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        self.activity_label = QLabel("Sistema listo")
        self.activity_label.setObjectName("ActivityText")
        footer.addWidget(self.activity_label, 1)
        version_label = Caption(f"v{__version__} · Windows")
        footer.addWidget(version_label)
        content_layout.addLayout(footer)

        self.toast = Toast(root)
        self._refresh_system_chip()

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(258)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(18, 24, 18, 18)
        layout.setSpacing(8)

        brand = QHBoxLayout()
        brand.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(icons.brand_pixmap(46))
        logo.setFixedSize(50, 50)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(2)
        name = QLabel("DEEP MEDIA")
        name.setProperty("role", "brandName")
        tag = QLabel("DOWNLOADER")
        tag.setProperty("role", "brandTag")
        names.addWidget(name)
        names.addWidget(tag)
        brand.addLayout(names)
        brand.addStretch(1)
        layout.addLayout(brand)
        layout.addSpacing(8)
        tagline = QLabel(tr("app.tagline"))
        tagline.setProperty("role", "brandTag")
        tagline.setWordWrap(True)
        layout.addWidget(tagline)
        layout.addSpacing(18)

        self.nav_buttons: dict[str, NavButton] = {}
        for key in self.PAGE_ORDER:
            label_key = f"nav.{key}"
            button = NavButton(self.NAV_ICONS[key], tr(label_key))
            button.clicked.connect(lambda _=False, page=key: self.show_page(page))
            self.nav_buttons[key] = button
            layout.addWidget(button)

        layout.addStretch(1)
        layout.addWidget(Separator())
        layout.addSpacing(8)
        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        self.sidebar_status = QLabel("●")
        self.sidebar_status.setStyleSheet(f"color: {theme.SUCCESS}; font-size: 12pt;")
        self.sidebar_status.setFixedWidth(14)
        status_text = QVBoxLayout()
        status_text.setSpacing(1)
        self.sidebar_status_title = QLabel("Sistema operativo")
        self.sidebar_status_title.setProperty("role", "muted")
        self.sidebar_status_detail = Caption("FFmpeg y FFprobe listos")
        status_text.addWidget(self.sidebar_status_title)
        status_text.addWidget(self.sidebar_status_detail)
        status_row.addWidget(self.sidebar_status, alignment=Qt.AlignmentFlag.AlignTop)
        status_row.addLayout(status_text, 1)
        layout.addLayout(status_row)
        return sidebar

    def _bind(self) -> None:
        self.new_page.open_queue.connect(lambda: self.show_page("queue"))
        self.new_page.notify.connect(self.notify)
        self.settings_page.settings_saved.connect(self._settings_saved)
        self.queue_page.context.queue.job_finished.connect(self._on_job_finished)
        self.queue_page.context.queue.job_started.connect(self._on_job_started)
        self.queue_page.context.queue.queue_changed.connect(self._refresh_system_chip)
        self.system_page.check_button.clicked.connect(self._refresh_system_chip)

    # --------------------------------------------------------------- actions
    def show_page(self, index: int | str, *, save: bool = True) -> None:
        if isinstance(index, str):
            index = self.PAGE_ORDER.index(index) if index in self.PAGE_ORDER else 0
        index = max(0, min(len(self.PAGE_ORDER) - 1, int(index)))
        key = self.PAGE_ORDER[index]
        self.stack.setCurrentWidget(self.pages[key])
        for name, button in self.nav_buttons.items():
            button.set_active(name == key)
        self.header_title.setText(tr(f"header.{key}.title"))
        self.header_subtitle.setText(tr(f"header.{key}.subtitle"))
        if key == "queue":
            self.queue_page.refresh()
        elif key == "history":
            self.history_page.refresh()
        elif key == "settings":
            self.settings_page.refresh()
        elif key == "system":
            self.system_page.refresh()
        if save:
            self.context.settings_store.update(last_page=index)

    def notify(self, text: str, kind: str = "info") -> None:
        self.toast.show_message(text, kind)
        self.activity_label.setText(text)

    def _settings_saved(self) -> None:
        self._refresh_system_chip()
        self.show_page(self.stack.currentIndex(), save=False)
        self.notify(tr("settings.saved"), "success")

    def _on_job_started(self, job_id: str) -> None:
        self._refresh_system_chip()

    def _on_job_finished(self, job_id: str, status: str, error: str, file_path: str) -> None:
        self._refresh_system_chip()
        job = self.context.database.get_job(job_id)
        title = job.title if job else "Descarga"
        if status == "completed":
            self.notify(f"Completado y verificado: «{title}».", "success")
            self._tray_message("Descarga completada", title, QSystemTrayIcon.MessageIcon.Information)
        elif status == "failed":
            self._tray_message("La descarga falló", f"{title}\n{error[:180]}", QSystemTrayIcon.MessageIcon.Warning)
        counts = self.context.database.counts()
        if status in {"completed", "failed"} and not counts.get("downloading") and not counts.get("queued"):
            self._tray_message("Cola terminada", "No quedan descargas pendientes.", QSystemTrayIcon.MessageIcon.Information)

    # ------------------------------------------------------- bandeja/atajos
    def _build_tray(self) -> None:
        self.tray: QSystemTrayIcon | None = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(icons.app_icon(), self)
        tray.setToolTip(APP_DISPLAY_NAME)
        menu = QMenu(self)
        show_action = QAction("Mostrar", self)
        show_action.triggered.connect(self.bring_to_front)
        paste_action = QAction("Descargar enlace del portapapeles", self)
        paste_action.triggered.connect(self._download_from_clipboard)
        queue_action = QAction("Ver cola", self)
        def _show_queue() -> None:
            self.bring_to_front()
            self.show_page("queue")

        queue_action.triggered.connect(_show_queue)
        quit_action = QAction("Salir", self)
        quit_action.triggered.connect(self.close)
        for action in (show_action, paste_action, queue_action):
            menu.addAction(action)
        menu.addSeparator()
        menu.addAction(quit_action)
        tray.setContextMenu(menu)
        tray.activated.connect(
            lambda reason: self.bring_to_front()
            if reason in {QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick}
            else None
        )
        tray.messageClicked.connect(self.bring_to_front)
        tray.show()
        self.tray = tray

    def _tray_message(self, title: str, body: str, icon: QSystemTrayIcon.MessageIcon) -> None:
        if self.tray is None or not self.context.settings.tray_notifications:
            return
        if self.isActiveWindow():
            return  # el toast interno ya informa
        self.tray.showMessage(title, body, icon, 6000)

    def _build_shortcuts(self) -> None:
        focus_url = QShortcut(QKeySequence("Ctrl+L"), self)
        focus_url.activated.connect(self._focus_url)
        new_download = QShortcut(QKeySequence("Ctrl+N"), self)
        new_download.activated.connect(self._focus_url)
        paste_url = QShortcut(QKeySequence("Ctrl+Shift+V"), self)
        paste_url.activated.connect(self._download_from_clipboard)
        for index, key in enumerate(self.PAGE_ORDER[:6], start=1):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{index}"), self)
            shortcut.activated.connect(lambda key=key: self.show_page(key))

    def _focus_url(self) -> None:
        self.show_page("new")
        self.new_page.url_edit.setFocus()
        self.new_page.url_edit.selectAll()

    def _download_from_clipboard(self) -> None:
        self.bring_to_front()
        self.show_page("new")
        self.new_page.quick_download()

    def bring_to_front(self) -> None:
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def receive_urls(self, text: str) -> None:
        """Enlaces recibidos por línea de comandos o desde otra instancia."""
        self.bring_to_front()
        if text.strip():
            self.show_page("new")
            self.new_page.receive_text(text)

    def _on_clipboard_changed(self) -> None:
        if not self.context.settings.clipboard_monitor:
            return
        text = QGuiApplication.clipboard().text().strip()
        if not text or text == self._last_clipboard:
            return
        self._last_clipboard = text
        urls = extract_urls(text, limit=50)
        if not urls or self.new_page.is_analyzing():
            return
        if len(urls) == 1 and self.new_page.url_edit.text().strip() == urls[0]:
            return
        self.show_page("new")
        self.notify("Enlace detectado en el portapapeles.", "info")
        self.new_page.receive_text("\n".join(urls))

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802 - API Qt
        if event.mimeData().hasUrls() or event.mimeData().hasText():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802 - API Qt
        self.show_page("new")
        self.new_page.dropEvent(event)

    def _refresh_system_chip(self) -> None:
        try:
            status = self.context.dependencies.status()
        except Exception:
            status = None
        if status is not None and status.dependencies_ok:
            self.system_chip.set_kind("success", "SISTEMA LISTO")
            self.sidebar_status.setStyleSheet(f"color: {theme.SUCCESS}; font-size: 12pt;")
            self.sidebar_status_title.setText("Sistema operativo")
            self.sidebar_status_detail.setText("FFmpeg y FFprobe listos")
        else:
            self.system_chip.set_kind("warning", "DEPENDENCIAS")
            self.sidebar_status.setStyleSheet(f"color: {theme.WARNING}; font-size: 12pt;")
            self.sidebar_status_title.setText("Revisar dependencias")
            self.sidebar_status_detail.setText("FFmpeg o FFprobe no disponible")
        counts = self.context.database.counts()
        active = counts.get("downloading", 0)
        queued = counts.get("queued", 0) + counts.get("paused", 0)
        if active or queued:
            self.activity_label.setText(
                f"{active} descarga(s) activa(s) · {queued} pendiente(s)"
            )
        else:
            self.activity_label.setText("Sin descargas activas")

    def _open_download_folder(self) -> None:
        folder = Path(self.context.settings.output_dir)
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    # --------------------------------------------------------------- events
    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if hasattr(self, "toast"):
            self.toast.reposition()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._closing:
            event.accept()
            return
        self._closing = True
        self.context.settings_store.update(
            window_width=self.width(),
            window_height=self.height(),
            last_page=self.stack.currentIndex(),
        )
        self.library_page.shutdown()
        self.system_page.shutdown()
        if self.tray is not None:
            self.tray.hide()
        self.context.shutdown()
        event.accept()
