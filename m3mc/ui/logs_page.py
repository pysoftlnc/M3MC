"""Вкладка «Логи»: чтение краш-логов и обычных логов игры с диска."""
from __future__ import annotations

from typing import List, Optional, Tuple

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QComboBox, QLabel, QPlainTextEdit, QTabWidget,
                             QVBoxLayout, QWidget)

from ..core import logfiles
from .theme import Theme
from .widgets import RippleButton


class LogTab(QWidget):
    """Список файлов (combo) + текст выбранного лога."""

    def __init__(self, theme: Theme, empty: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self._paths: List[Tuple[str, str]] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)
        layout.setSpacing(10)

        row = QVBoxLayout()
        line = QLabel(empty)
        line.setObjectName("Support")
        row.addWidget(line)
        self.picker = QComboBox()
        self.picker.currentIndexChanged.connect(self._show_index)
        row.addWidget(self.picker)
        layout.addLayout(row)

        self.view = QPlainTextEdit()
        self.view.setObjectName("Log")
        self.view.setReadOnly(True)
        self.view.setMaximumBlockCount(20000)
        layout.addWidget(self.view, 1)

    def set_files(self, files: List[Tuple[str, str]], empty_text: str) -> None:
        self._paths = files
        self.picker.blockSignals(True)
        self.picker.clear()
        for label, _path in files:
            self.picker.addItem(label)
        self.picker.blockSignals(False)
        if files:
            self.picker.setCurrentIndex(0)
            self._show_index(0)
        else:
            self.view.setPlainText(empty_text)

    def _show_index(self, index: int) -> None:
        if index < 0 or index >= len(self._paths):
            return
        _label, path = self._paths[index]
        self.view.setPlainText(logfiles.read_text(path))


class LogsPage(QWidget):
    """Две вкладки: краш-логи и обычные логи. Live-лог живёт в своём окне."""

    live_clicked = pyqtSignal()

    def __init__(self, theme: Theme, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self.game_dir = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(12)

        from PyQt6.QtWidgets import QHBoxLayout
        header = QHBoxLayout()
        title = QLabel("Логи")
        title.setObjectName("PageHeader")
        header.addWidget(title)
        header.addStretch(1)
        self.live_button = RippleButton("Live лог", self, theme=theme,
                                        variant="tonal", radius=16, icon_name="terminal")
        self.live_button.setFixedHeight(40)
        self.live_button.clicked.connect(self.live_clicked.emit)
        header.addWidget(self.live_button)
        self.refresh_button = RippleButton("Обновить", self, theme=theme,
                                           variant="text", radius=16)
        self.refresh_button.setFixedHeight(40)
        self.refresh_button.clicked.connect(self.reload)
        header.addWidget(self.refresh_button)
        layout.addLayout(header)

        self.tabs = QTabWidget()
        self.crash_tab = LogTab(theme, "Краш-репорты (crash-reports/)")
        self.game_tab = LogTab(theme, "Логи игры (logs/)")
        self.tabs.addTab(self.crash_tab, "Краш-логи")
        self.tabs.addTab(self.game_tab, "Логи")
        layout.addWidget(self.tabs, 1)

    def set_game_dir(self, game_dir: str) -> None:
        changed = game_dir != self.game_dir
        self.game_dir = game_dir
        if changed:
            self.reload()

    def reload(self) -> None:
        crashes = logfiles.list_crashes(self.game_dir) if self.game_dir else []
        logs = logfiles.list_logs(self.game_dir) if self.game_dir else []
        self.crash_tab.set_files(crashes, "Краш-репортов нет — всё хорошо")
        self.game_tab.set_files(logs, "Файлов логов нет — запустите игру")

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.live_button.set_theme(theme)
        self.refresh_button.set_theme(theme)
