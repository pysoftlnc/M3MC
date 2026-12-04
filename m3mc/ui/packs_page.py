"""Страница текстур-паков из Modrinth: поиск, установка, прогресс."""
from __future__ import annotations

import os
import threading
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QScrollArea, QVBoxLayout,
                             QWidget)

from ..core import modrinth
from .theme import Theme
from .widgets import Chip, IconButton, RippleButton


class PackRow(QWidget):
    install_clicked = pyqtSignal(dict)

    def __init__(self, pack: Dict[str, Any], theme: Theme, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.pack = pack
        self.setObjectName("VersionRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(76)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 12, 10)
        layout.setSpacing(12)

        texts = QVBoxLayout()
        texts.setSpacing(2)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title = QLabel(pack.get("title", "")[:48])
        title.setObjectName("RowTitle")
        title_row.addWidget(title)
        downloads = pack.get("downloads", 0)
        label = f"{downloads / 1000000:.1f}M" if downloads >= 1000000 else f"{downloads // 1000}K" if downloads >= 1000 else str(downloads)
        title_row.addWidget(Chip(label, theme))
        title_row.addStretch(1)
        texts.addLayout(title_row)

        desc = QLabel((pack.get("description") or "")[:110])
        desc.setObjectName("RowSubtitle")
        texts.addWidget(desc)
        layout.addLayout(texts, 1)

        self.button = IconButton("download", theme, size=40, variant="tonal")
        self.button.setToolTip("Установить в resourcepacks")
        self.button.clicked.connect(lambda: self.install_clicked.emit(self.pack))
        layout.addWidget(self.button)

    def set_theme(self, theme: Theme) -> None:
        self.button.set_theme(theme)


class Loader(QObject):
    found = pyqtSignal(list)
    installed = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, query: str, game_version: str, mode: str = "search",
                 pack: Optional[Dict[str, Any]] = None, game_dir: str = ""):
        super().__init__()
        self.query = query
        self.game_version = game_version
        self.mode = mode
        self.pack = pack
        self.game_dir = game_dir

    def run(self) -> None:
        try:
            if self.mode == "search":
                self.found.emit(modrinth.search_resourcepacks(self.query, self.game_version, 20))
            else:
                path = modrinth.install(self.pack, self.game_dir, self.game_version)
                self.installed.emit(path)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class PacksPage(QWidget):
    """Поиск текстур-паков на Modrinth и установка в выбранную версию."""

    def __init__(self, theme: Theme, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self.game_dir = ""
        self.game_version = ""
        self._rows: List[PackRow] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(14)

        header_row = QHBoxLayout()
        header = QLabel("Текстур-паки")
        header.setObjectName("PageHeader")
        header_row.addWidget(header)
        header_row.addStretch(1)
        self.target_chip = Chip("Modrinth", theme)
        header_row.addWidget(self.target_chip)
        layout.addLayout(header_row)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск текстур-паков на Modrinth")
        self.search.returnPressed.connect(self.reload)
        search_row.addWidget(self.search, 1)
        self.reload_button = IconButton("refresh", theme, size=44)
        self.reload_button.clicked.connect(self.reload)
        search_row.addWidget(self.reload_button)
        layout.addLayout(search_row)

        self.status = QLabel("")
        self.status.setObjectName("Support")
        layout.addWidget(self.status)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.container = QWidget()
        self.container.setObjectName("ListScroll")
        self.container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.list_layout = QVBoxLayout(self.container)
        self.list_layout.setContentsMargins(0, 0, 8, 0)
        self.list_layout.setSpacing(4)
        self.list_layout.addStretch(1)
        self.scroll.setWidget(self.container)
        layout.addWidget(self.scroll, 1)

    # ---------- контекст ----------
    def set_context(self, game_dir: str, game_version: str) -> None:
        self.game_dir = game_dir
        self.game_version = game_version
        self.target_chip.setText(f"для {game_version}" if game_version else "Modrinth")

    # ---------- данные ----------
    def reload(self) -> None:
        self._thread(Loader(self.search.text().strip(), self.game_version))

    def _thread(self, loader: Loader) -> None:
        loader.found.connect(self._on_found)
        loader.installed.connect(self._on_installed)
        loader.failed.connect(self._on_failed)
        self._loader = loader
        threading.Thread(target=loader.run, daemon=True).start()

    def _clear(self) -> None:
        for row in self._rows:
            row.hide()
            row.setParent(None)
            row.deleteLater()
        self._rows = []

    def _on_found(self, packs: List[Dict[str, Any]]) -> None:
        self._clear()
        if not packs:
            self.status.setText("Ничего не найдено")
            return
        self.status.setText(f"Найдено: {len(packs)}")
        for pack in packs:
            row = PackRow(pack, self._theme)
            row.install_clicked.connect(self._install)
            self.list_layout.insertWidget(self.list_layout.count() - 1, row)
            self._rows.append(row)
        needed = len(self._rows) * 76 + max(0, len(self._rows) - 1) * 4
        self.container.setMinimumHeight(needed)
        self.list_layout.activate()
        self.container.updateGeometry()

    def _install(self, pack: Dict[str, Any]) -> None:
        if not self.game_dir:
            self.status.setText("Сначала выберите и запустите версию")
            return
        self.status.setText(f"Установка: {pack.get('title', '')}")
        self._thread(Loader("", self.game_version, mode="install",
                            pack=pack, game_dir=self.game_dir))

    def _on_installed(self, path: str) -> None:
        self.status.setText("Установлено: " + os.path.basename(path))

    def _on_failed(self, message: str) -> None:
        self.status.setText("Ошибка: " + message)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.reload_button.set_theme(theme)
        self.target_chip.set_theme(theme)
        for row in self._rows:
            row.set_theme(theme)
