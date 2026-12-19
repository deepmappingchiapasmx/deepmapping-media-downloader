from __future__ import annotations

import ctypes
import os
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication, QWidget

from deep_media_downloader.core.paths import resource_path

BG = "#0B1017"
SIDEBAR = "#0D1620"
PANEL = "#15232F"
PANEL_DARK = "#101C26"
PANEL_LIGHT = "#1B2D3B"
BORDER = "#223442"
BORDER_SOFT = "#1A2A36"
CYAN = "#00DEF5"
CYAN_DIM = "#0B6F7D"
MAGENTA = "#ED279B"
TEXT = "#F1F5F9"
MUTED = "#8495A7"
SUCCESS = "#37D39B"
WARNING = "#FFB020"
ERROR = "#FF5C7A"
FONT_FAMILY = "Segoe UI"


def _qss_url(relative: str) -> str:
    path = resource_path(relative).resolve()
    return str(path).replace("\\", "/")


def build_stylesheet() -> str:
    chevron = _qss_url("icons/chevron-down.svg")
    check = _qss_url("icons/check.svg")
    return f"""
    * {{
        font-family: "{FONT_FAMILY}", "Segoe UI Variable", "Arial";
        outline: none;
    }}
    QWidget {{
        color: {TEXT};
        font-size: 10pt;
    }}
    QMainWindow, QDialog {{
        background: {BG};
    }}
    QWidget#Root, QWidget#Page {{
        background: {BG};
    }}
    QFrame#Sidebar {{
        background: {SIDEBAR};
        border-right: 1px solid {BORDER_SOFT};
    }}
    QFrame#ContentShell {{
        background: {BG};
    }}
    QFrame#Footer {{
        background: {SIDEBAR};
        border-top: 1px solid {BORDER_SOFT};
    }}
    QLabel {{
        background: transparent;
    }}
    QLabel[role="pageTitle"] {{
        font-size: 23pt;
        font-weight: 600;
        color: {TEXT};
    }}
    QLabel[role="pageSubtitle"] {{
        font-size: 9.5pt;
        color: {MUTED};
    }}
    QLabel[role="sectionTitle"] {{
        font-size: 12pt;
        font-weight: 600;
        color: {TEXT};
    }}
    QLabel[role="cardTitle"] {{
        font-size: 11pt;
        font-weight: 600;
        color: {TEXT};
    }}
    QLabel[role="muted"] {{
        color: {MUTED};
    }}
    QLabel[role="caption"] {{
        color: {MUTED};
        font-size: 8.5pt;
    }}
    QLabel[role="metric"] {{
        font-size: 18pt;
        font-weight: 600;
        color: {TEXT};
    }}
    QLabel[role="metricSmall"] {{
        font-size: 12pt;
        font-weight: 600;
        color: {TEXT};
    }}
    QLabel[role="accent"] {{
        color: {CYAN};
    }}
    QLabel[role="magenta"] {{
        color: {MAGENTA};
    }}
    QLabel[role="error"] {{
        color: {ERROR};
    }}
    QLabel[role="success"] {{
        color: {SUCCESS};
    }}
    QLabel[role="warning"] {{
        color: {WARNING};
    }}
    QLabel[role="brandName"] {{
        font-size: 14pt;
        font-weight: 700;
        letter-spacing: 1px;
        color: {TEXT};
    }}
    QLabel[role="brandTag"] {{
        color: {MUTED};
        font-size: 7.5pt;
        letter-spacing: 1px;
    }}
    QLabel[badge="cyan"], QLabel[badge="success"], QLabel[badge="magenta"],
    QLabel[badge="warning"], QLabel[badge="error"], QLabel[badge="muted"] {{
        border-radius: 8px;
        padding: 4px 9px;
        font-size: 8.2pt;
        font-weight: 600;
    }}
    QLabel[badge="cyan"] {{ color: {CYAN}; background: rgba(0, 222, 245, 0.12); border: 1px solid rgba(0, 222, 245, 0.28); }}
    QLabel[badge="success"] {{ color: {SUCCESS}; background: rgba(55, 211, 155, 0.12); border: 1px solid rgba(55, 211, 155, 0.28); }}
    QLabel[badge="magenta"] {{ color: {MAGENTA}; background: rgba(237, 39, 155, 0.12); border: 1px solid rgba(237, 39, 155, 0.28); }}
    QLabel[badge="warning"] {{ color: {WARNING}; background: rgba(255, 176, 32, 0.12); border: 1px solid rgba(255, 176, 32, 0.28); }}
    QLabel[badge="error"] {{ color: {ERROR}; background: rgba(255, 92, 122, 0.12); border: 1px solid rgba(255, 92, 122, 0.28); }}
    QLabel[badge="muted"] {{ color: {MUTED}; background: rgba(132, 149, 167, 0.10); border: 1px solid rgba(132, 149, 167, 0.20); }}
    QFrame[card="true"] {{
        background: {PANEL};
        border: 1px solid {BORDER};
        border-radius: 14px;
    }}
    QFrame[card="dark"] {{
        background: {PANEL_DARK};
        border: 1px solid {BORDER_SOFT};
        border-radius: 12px;
    }}
    QFrame[card="flat"] {{
        background: transparent;
        border: 1px solid {BORDER_SOFT};
        border-radius: 12px;
    }}
    QFrame[accent="true"] {{
        background: rgba(0, 222, 245, 0.06);
        border: 1px solid rgba(0, 222, 245, 0.30);
        border-radius: 10px;
    }}
    QFrame[errorBox="true"] {{
        background: rgba(255, 92, 122, 0.08);
        border: 1px solid rgba(255, 92, 122, 0.35);
        border-radius: 10px;
    }}
    QPushButton {{
        background: {PANEL_LIGHT};
        color: {TEXT};
        border: 1px solid {BORDER};
        border-radius: 8px;
        padding: 9px 14px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background: #223A4B;
        border-color: #315063;
    }}
    QPushButton:pressed {{
        background: #172A38;
    }}
    QPushButton:disabled {{
        color: #526474;
        background: #13202A;
        border-color: #1A2B36;
    }}
    QPushButton[variant="primary"] {{
        background: {CYAN};
        color: #041016;
        border: 1px solid {CYAN};
        font-weight: 700;
        padding: 11px 18px;
    }}
    QPushButton[variant="primary"]:hover {{
        background: #43E9FA;
        border-color: #43E9FA;
    }}
    QPushButton[variant="primary"]:pressed {{
        background: #00BCCF;
    }}
    QPushButton[variant="primary"]:disabled {{
        background: #13363D;
        border-color: #13363D;
        color: #4E7078;
    }}
    QPushButton[variant="magenta"] {{
        background: {MAGENTA};
        color: #FFFFFF;
        border-color: {MAGENTA};
        font-weight: 600;
    }}
    QPushButton[variant="ghost"] {{
        background: transparent;
        border: 1px solid transparent;
        color: {MUTED};
    }}
    QPushButton[variant="ghost"]:hover {{
        background: {PANEL};
        color: {TEXT};
        border-color: {BORDER};
    }}
    QPushButton[variant="danger"] {{
        background: transparent;
        color: {ERROR};
        border: 1px solid rgba(255, 92, 122, 0.35);
    }}
    QPushButton[variant="danger"]:hover {{
        background: rgba(255, 92, 122, 0.10);
    }}
    QPushButton[variant="icon"] {{
        padding: 0;
        min-width: 34px;
        max-width: 34px;
        min-height: 34px;
        max-height: 34px;
        background: transparent;
        border: 1px solid transparent;
    }}
    QPushButton[variant="icon"]:hover {{
        background: {PANEL_LIGHT};
        border-color: {BORDER};
    }}
    QPushButton#NavButton {{
        text-align: left;
        padding: 12px 14px;
        background: transparent;
        border: 1px solid transparent;
        border-left: 3px solid transparent;
        border-radius: 8px;
        color: {MUTED};
        font-weight: 500;
    }}
    QPushButton#NavButton:hover {{
        background: #12212C;
        color: {TEXT};
    }}
    QPushButton#NavButton[active="true"] {{
        background: #112530;
        color: {CYAN};
        border-left: 3px solid {CYAN};
        font-weight: 600;
    }}
    QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QComboBox {{
        background: {PANEL_DARK};
        border: 1px solid {BORDER};
        border-radius: 8px;
        padding: 9px 11px;
        color: {TEXT};
        selection-background-color: {CYAN};
        selection-color: #041016;
        min-height: 20px;
    }}
    QLineEdit:hover, QComboBox:hover, QSpinBox:hover {{
        border-color: #2D485A;
    }}
    QLineEdit:focus, QTextEdit:focus, QSpinBox:focus, QComboBox:focus {{
        border: 1px solid {CYAN};
    }}
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{
        color: #536575;
        background: #0C151C;
    }}
    QLineEdit[invalid="true"] {{
        border: 1px solid {ERROR};
    }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: center right;
        width: 30px;
        border: none;
    }}
    QComboBox::down-arrow {{
        image: url("{chevron}");
        width: 14px;
        height: 14px;
    }}
    QComboBox QAbstractItemView {{
        background: {PANEL};
        border: 1px solid {BORDER};
        border-radius: 8px;
        selection-background-color: #123C47;
        selection-color: {TEXT};
        padding: 5px;
        outline: 0;
    }}
    QSpinBox::up-button, QSpinBox::down-button {{
        width: 18px;
        background: {PANEL_LIGHT};
        border: none;
    }}
    QCheckBox {{
        spacing: 10px;
        color: {TEXT};
    }}
    QCheckBox::indicator {{
        width: 18px;
        height: 18px;
        border: 1px solid #375164;
        border-radius: 5px;
        background: {PANEL_DARK};
    }}
    QCheckBox::indicator:hover {{
        border-color: {CYAN};
    }}
    QCheckBox::indicator:checked {{
        background: {CYAN};
        border-color: {CYAN};
        image: url("{check}");
    }}
    QProgressBar {{
        background: #172833;
        border: none;
        border-radius: 3px;
        min-height: 6px;
        max-height: 6px;
        text-align: center;
        color: transparent;
    }}
    QProgressBar::chunk {{
        border-radius: 3px;
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {CYAN}, stop:1 {MAGENTA});
    }}
    QProgressBar[busy="true"]::chunk {{
        background: {CYAN};
    }}
    QListWidget {{
        background: {PANEL_DARK};
        border: 1px solid {BORDER};
        border-radius: 10px;
        color: {TEXT};
        padding: 4px;
        outline: none;
    }}
    QListWidget::item {{
        padding: 6px 8px;
        border-radius: 6px;
    }}
    QListWidget::item:selected {{
        background: rgba(0, 222, 245, 0.12);
        color: {TEXT};
    }}
    QListWidget::indicator {{
        width: 16px;
        height: 16px;
        border-radius: 4px;
        border: 1px solid {BORDER};
        background: {PANEL};
    }}
    QListWidget::indicator:checked {{
        background: {CYAN};
        border: 1px solid {CYAN};
    }}
    QWidget#DropHint {{
        border: 2px dashed {CYAN};
        border-radius: 14px;
        background: rgba(0, 222, 245, 0.06);
    }}
    QTableWidget, QTableView {{
        background: {PANEL_DARK};
        alternate-background-color: #0E1922;
        border: 1px solid {BORDER_SOFT};
        border-radius: 10px;
        gridline-color: transparent;
        selection-background-color: #12313D;
        selection-color: {TEXT};
        padding: 2px;
    }}
    QTableWidget::item, QTableView::item {{
        padding: 6px;
        border-bottom: 1px solid #162531;
    }}
    QHeaderView::section {{
        background: {PANEL};
        color: {MUTED};
        border: none;
        border-bottom: 1px solid {BORDER};
        padding: 9px 8px;
        font-size: 8.5pt;
        font-weight: 600;
    }}
    QTableCornerButton::section {{
        background: {PANEL};
        border: none;
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QScrollArea > QWidget > QWidget {{
        background: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: #2A4050;
        border-radius: 4px;
        min-height: 30px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: #3A5A6E;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 10px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: #2A4050;
        border-radius: 4px;
        min-width: 30px;
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0;
    }}
    QMenu {{
        background: {PANEL};
        border: 1px solid {BORDER};
        border-radius: 8px;
        padding: 6px;
    }}
    QMenu::item {{
        padding: 7px 24px 7px 10px;
        border-radius: 5px;
    }}
    QMenu::item:selected {{
        background: #17313E;
        color: {CYAN};
    }}
    QToolTip {{
        background: #1B2D3B;
        color: {TEXT};
        border: 1px solid #345267;
        border-radius: 6px;
        padding: 6px 8px;
    }}
    QMessageBox {{
        background: {PANEL};
    }}
    QMessageBox QLabel {{
        color: {TEXT};
    }}
    QSplitter::handle {{
        background: {BORDER_SOFT};
        width: 1px;
    }}
    QFrame#Toast {{
        background: #1A3040;
        border: 1px solid #2E4C60;
        border-radius: 10px;
    }}
    QFrame#Toast[kind="success"] {{
        border-color: rgba(55, 211, 155, 0.55);
    }}
    QFrame#Toast[kind="error"] {{
        border-color: rgba(255, 92, 122, 0.55);
    }}
    QFrame#Toast[kind="info"] {{
        border-color: rgba(0, 222, 245, 0.45);
    }}
    QLabel#Thumbnail {{
        background: {PANEL_DARK};
        border: 1px solid {BORDER};
        border-radius: 10px;
    }}
    QLabel#ActivityText {{
        color: {MUTED};
        font-size: 8.5pt;
    }}
    QLabel#StatusChip {{
        padding: 5px 10px;
        border-radius: 9px;
        font-size: 8.2pt;
        font-weight: 600;
    }}
    QLabel#StatusChip[ok="true"] {{
        color: {SUCCESS};
        background: rgba(55, 211, 155, 0.10);
        border: 1px solid rgba(55, 211, 155, 0.28);
    }}
    QLabel#StatusChip[ok="false"] {{
        color: {WARNING};
        background: rgba(255, 176, 32, 0.10);
        border: 1px solid rgba(255, 176, 32, 0.28);
    }}
    """


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(BG))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Base, QColor(PANEL_DARK))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(PANEL))
    palette.setColor(QPalette.ColorRole.Text, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Button, QColor(PANEL_LIGHT))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(CYAN))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#041016"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(PANEL))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(TEXT))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(MUTED))
    app.setPalette(palette)
    font = QFont(FONT_FAMILY, 10)
    font.setStyleHint(QFont.StyleHint.SansSerif)
    app.setFont(font)
    app.setStyleSheet(build_stylesheet())


def set_dark_title_bar(widget: QWidget) -> None:
    if os.name != "nt":
        return
    windll = getattr(ctypes, "windll", None)
    if windll is None:
        return
    try:
        hwnd = int(widget.winId())
        enabled = ctypes.c_int(1)
        for attribute in (20, 19):
            result = windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attribute, ctypes.byref(enabled), ctypes.sizeof(enabled)
            )
            if result == 0:
                break
    except Exception:
        pass


def color(name: str) -> QColor:
    return QColor(
        {
            "bg": BG,
            "panel": PANEL,
            "cyan": CYAN,
            "magenta": MAGENTA,
            "text": TEXT,
            "muted": MUTED,
            "success": SUCCESS,
            "warning": WARNING,
            "error": ERROR,
        }.get(name, TEXT)
    )
