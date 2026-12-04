"""Просмотр скриншотов игры прямо в лаунчере."""
from __future__ import annotations

import os
import subprocess
from typing import List, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                             QVBoxLayout, QWidget)

from .theme import Theme
from .widgets import IconButton


def list_screenshots(game_dir: str) -> List[str]:
    """Полные пути к PNG/JPG в <game_dir>/screenshots, новые сверху."""
    folder = os.path.join(game_dir, "screenshots")
    result = []
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            if os.path.isfile(path) and name.lower().endswith((".png", ".jpg", ".jpeg")):
                result.append(path)
    result.sort(key=os.path.getmtime, reverse=True)
    return result


class ScreenshotsPage(QWidget):
    """Страница-галерея: список слева, превью справа."""

    def __init__(self, theme: Theme, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self.game_dir = ""
        self._pixmap: Optional[QPixmap] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("Скриншоты")
        title.setObjectName("PageHeader")
        header.addWidget(title)
        header.addStretch(1)
        self.refresh_button = IconButton("refresh", theme, size=40)
        self.refresh_button.setToolTip("Обновить")
        self.refresh_button.clicked.connect(self.reload)
        header.addWidget(self.refresh_button)
        self.open_button = IconButton("folder", theme, size=40)
        self.open_button.setToolTip("Открыть папку со скриншотами")
        self.open_button.clicked.connect(self._open_folder)
        header.addWidget(self.open_button)
        layout.addLayout(header)

        body = QHBoxLayout()
        body.setSpacing(12)
        self.list = QListWidget()
        self.list.setObjectName("ScreenshotList")
        self.list.setFixedWidth(250)
        self.list.currentItemChanged.connect(self._on_pick)
        body.addWidget(self.list)

        self.preview = QLabel("Выберите скриншот")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setObjectName("ScreenshotPreview")
        self.preview.setMinimumSize(360, 260)
        body.addWidget(self.preview, 1)
        layout.addLayout(body, 1)

        self.status = QLabel("")
        self.status.setObjectName("Support")
        layout.addWidget(self.status)

    def set_game_dir(self, game_dir: str) -> None:
        changed = game_dir != self.game_dir
        self.game_dir = game_dir
        if changed or not self.list.count():
            self.reload()

    def reload(self) -> None:
        self.list.clear()
        self._pixmap = None
        paths = list_screenshots(self.game_dir) if self.game_dir else []
        for path in paths:
            item = QListWidgetItem(os.path.basename(path))
            item.setData(Qt.ItemDataRole.UserRole, path)
            self.list.addItem(item)
        self.status.setText(f"Скриншотов: {len(paths)}" if paths
                            else "Скриншотов пока нет — сделайте снимок в игре (F2)")
        if paths:
            self.list.setCurrentRow(0)
        else:
            self.preview.clear()
            self.preview.setText("Скриншотов пока нет")

    def _on_pick(self, current: QListWidgetItem, _previous=None) -> None:
        if current is None:
            return
        path = current.data(Qt.ItemDataRole.UserRole)
        pix = QPixmap(path)
        if pix.isNull():
            self.preview.setText("Не удалось открыть изображение")
            self._pixmap = None
            return
        self._pixmap = pix
        self._render()
        self.status.setText(f"{os.path.basename(path)} · {pix.width()}×{pix.height()}")

    def _render(self) -> None:
        if self._pixmap is None:
            return
        self.preview.setPixmap(self._pixmap.scaled(
            self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._render()

    def _open_folder(self) -> None:
        folder = os.path.join(self.game_dir, "screenshots")
        os.makedirs(folder, exist_ok=True)
        try:
            if os.name == "nt":
                os.startfile(folder)  # noqa: S606
            else:
                subprocess.Popen(["open" if os.uname().sysname == "Darwin"
                                  else "xdg-open", folder])
        except Exception:  # noqa: BLE001
            pass

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.refresh_button.set_theme(theme)
        self.open_button.set_theme(theme)
