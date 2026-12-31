"""Colours shared by the pill and the windows, light or dark like the desktop."""

import shutil
import subprocess
from dataclasses import dataclass

from PyQt5.QtCore import QSettings
from PyQt5.QtGui import QPalette
from PyQt5.QtWidgets import QApplication

from windows import WINDOWS


@dataclass(frozen=True)
class Theme:
    ground: str
    card: str
    ink: str
    soft: str
    line: str
    accent: str
    on_accent: str
    pill: str


LIGHT = Theme(ground='#f5f4f0', card='#ffffff', ink='#1d2421', soft='#66706b', line='#d9dbd5',
              accent='#0b6e5c', on_accent='#ffffff', pill='#ffffff')
DARK = Theme(ground='#151917', card='#1f2522', ink='#edf0ed', soft='#9ba6a0', line='#353d39',
             accent='#5cc9b0', on_accent='#151917', pill='#121614')

WINDOWS_COLOURS = (r'HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion'
                   r'\Themes\Personalize')

VOICE, WAIT, ALERT = '#12a085', '#e0a020', '#d8492a'


def current_theme():
    """The desktop's choice, which Qt 5 does not know by itself."""
    if WINDOWS:
        light = QSettings(WINDOWS_COLOURS, QSettings.NativeFormat).value('AppsUseLightTheme', 1)
        return LIGHT if int(light) else DARK
    if shutil.which('gsettings'):
        try:
            answer = subprocess.run(
                ['gsettings', 'get', 'org.gnome.desktop.interface', 'color-scheme'],
                capture_output=True, text=True, timeout=1, check=True).stdout
            return DARK if 'dark' in answer else LIGHT
        except (OSError, subprocess.SubprocessError):
            pass
    window = QApplication.palette().color(QPalette.Window)
    return DARK if window.lightness() < 128 else LIGHT


def stylesheet(theme):
    return f'''
        QWidget {{ background: {theme.ground}; color: {theme.ink}; font-size: 14px; }}
        QLabel {{ background: transparent; }}
        QLabel[role="title"] {{ font-size: 19px; font-weight: 600; }}
        QLabel[role="soft"] {{ color: {theme.soft}; font-size: 12px; }}
        QFrame[role="card"] {{ background: {theme.card}; border: 1px solid {theme.line};
                               border-radius: 10px; }}
        QFrame[role="card"] QLabel, QFrame[role="card"] QCheckBox {{ background: transparent; }}
        QFrame[role="line"] {{ background: {theme.line}; border: none; }}
        QListWidget {{ background: {theme.ground}; border: none; outline: none; }}
        QListWidget::item {{ padding: 9px 12px; border-radius: 7px; color: {theme.ink}; }}
        QListWidget::item:selected {{ background: {theme.accent}; color: {theme.on_accent}; }}
        QLineEdit, QComboBox, QPushButton {{ background: {theme.card}; border: 1px solid {theme.line};
                               border-radius: 7px; padding: 6px 11px; min-height: 20px; }}
        QLineEdit:focus, QComboBox:focus, QPushButton:focus {{ border-color: {theme.accent}; }}
        QPushButton:hover {{ border-color: {theme.soft}; }}
        QPushButton:disabled {{ color: {theme.soft}; }}
        QPushButton[role="main"] {{ background: {theme.accent}; color: {theme.on_accent};
                               border-color: {theme.accent}; font-weight: 600; }}
        QPushButton[role="main"]:disabled {{ background: {theme.line}; color: {theme.soft};
                               border-color: {theme.line}; }}
        QComboBox {{ padding-right: 26px; }}
        QComboBox::drop-down {{ border: none; width: 26px; }}
        QComboBox::down-arrow {{ image: url(assets/chevron.svg); width: 12px; height: 12px; }}
        QComboBox QAbstractItemView {{ background: {theme.card}; border: 1px solid {theme.line};
                               selection-background-color: {theme.accent};
                               selection-color: {theme.on_accent}; }}
        QTableWidget {{ background: {theme.card}; border: 1px solid {theme.line}; border-radius: 7px;
                               gridline-color: {theme.line}; }}
        QTableWidget::item:selected {{ background: {theme.accent}; color: {theme.on_accent}; }}
        QHeaderView::section {{ background: {theme.card}; color: {theme.soft}; border: none;
                               border-bottom: 1px solid {theme.line}; padding: 5px 8px; }}
        QScrollArea {{ border: none; }}
        QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
        QScrollBar::handle:vertical {{ background: {theme.line}; border-radius: 3px;
                               min-height: 30px; }}
        QScrollBar::handle:vertical:hover {{ background: {theme.soft}; }}
        QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page,
        QScrollBar::sub-page {{ background: none; border: none; height: 0; }}
        QToolTip {{ background: {theme.card}; color: {theme.ink}; border: 1px solid {theme.line}; }}
    '''
