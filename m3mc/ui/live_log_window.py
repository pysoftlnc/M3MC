"""Отдельное окно live-лога, открывается при запуске игры."""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (QCheckBox, QHBoxLayout, QLabel, QMainWindow,
                             QPlainTextEdit, QVBoxLayout, QWidget)

from .theme import Theme
from .widgets import IconButton


class LiveLogWindow(QMainWindow):
    """Окно с живым потоком лога клиента (своё, не перекрывает лаунчер)."""

    def __init__(self, theme: Theme, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self.setWindowTitle("M3MC — Live лог")
        self.resize(980, 620)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("Live лог")
        title.setObjectName("PageHeader")
        header.addWidget(title)
        header.addStretch(1)
        self.autoscroll = QCheckBox("Прокручивать")
        self.autoscroll.setChecked(True)
        header.addWidget(self.autoscroll)
        self.copy_button = IconButton("list", theme, size=36)
        self.copy_button.setToolTip("Копировать всё")
        self.copy_button.clicked.connect(self._copy)
        header.addWidget(self.copy_button)
        layout.addLayout(header)

        self.view = QPlainTextEdit()
        self.view.setObjectName("Log")
        self.view.setReadOnly(True)
        self.view.setMaximumBlockCount(20000)
        self.view.setFont(QFont("Cascadia Mono", 10))
        layout.addWidget(self.view, 1)

    def append(self, line: str) -> None:
        self.view.appendPlainText(line)
        if self.autoscroll.isChecked():
            bar = self.view.verticalScrollBar()
            bar.setValue(bar.maximum())

    def clear(self) -> None:
        self.view.clear()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.copy_button.set_theme(theme)

    def _copy(self) -> None:
        from PyQt6.QtWidgets import QApplication
        QApplication.clipboard().setText(self.view.toPlainText())
