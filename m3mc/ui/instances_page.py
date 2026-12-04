"""Страница сборок: квадратные плитки, быстрый запуск и настройка сборки."""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QPushButton,
                             QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from ..core import instances
from ..core.loaders import LOADERS
from .theme import Theme
from .widgets import IconButton


class InstanceTile(QWidget):
    """Карточка сборки как в макете: куб в рамке, кольцо и круглая play."""

    opened = pyqtSignal(dict)
    play = pyqtSignal(dict)
    delete = pyqtSignal(dict)

    def __init__(self, item: Dict[str, Any], theme: Theme,
                 parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.item = item
        self._theme = theme
        self._hover = False
        self.setFixedSize(196, 236)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

        # рамка карточки — внутренний виджет
        self.frame = QWidget(self)
        self.frame.setObjectName("InstanceFrame")
        self.frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.frame.setGeometry(0, 0, self.width(), self.height())

        # область с кубом
        self.art = QLabel(self.frame)
        self.art.setObjectName("InstanceArt")
        self.art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.art.setGeometry(12, 12, self.width() - 24, 150)

        # крупная иконка куба (или буква, если задана)
        symbol = str(item.get("icon") or "").strip()
        self.icon_label = QLabel(symbol if symbol else "", self.art)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label.setGeometry(0, 0, self.width() - 24, 150)
        self._symbol = symbol

        # кольцо в правом верхнем углу (удаление)
        self.ring = QPushButton(self.art)
        self.ring.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ring.setToolTip("Удалить сборку")
        self.ring.clicked.connect(lambda: self.delete.emit(self.item))
        self.ring.setGeometry(self.art.width() - 40, 6, 28, 28)

        # круглая кнопка play (появляется при наведении)
        self.play_button = IconButton("play", theme, self.art, size=48,
                                      variant="filled")
        self.play_button.setToolTip("Играть")
        self.play_button.clicked.connect(lambda: self.play.emit(self.item))
        self.play_button.setGeometry(self.art.width() - 56, self.art.height() - 56,
                                     48, 48)
        self.play_button.hide()

        # подписи
        name = QLabel(str(item.get("name") or "")[:24], self.frame)
        name.setObjectName("InstanceName")
        name.setFixedWidth(self.width() - 24)
        name.setGeometry(12, 172, self.width() - 24, 26)
        meta_text = self._meta(item)
        meta = QLabel(meta_text, self.frame)
        meta.setObjectName("InstanceMeta")
        meta.setFixedWidth(self.width() - 24)
        meta.setGeometry(12, 198, self.width() - 24, 22)

        self.name_label = name
        self.meta_label = meta
        self.set_theme(theme)

    @staticmethod
    def _meta(item: Dict[str, Any]) -> str:
        loader = item.get("loader") or "vanilla"
        label = {"vanilla": "Vanilla", "fabric": "Fabric", "forge": "Forge"}.get(loader, loader.title())
        mc = item.get("mc", "")
        ver = item.get("loader_version") or ""
        text = f"{label} {mc}".strip()
        if ver and loader != "vanilla":
            text += f" · {ver}"
        return text

    def paintEvent(self, event) -> None:  # noqa: N802
        from PyQt6.QtGui import QColor, QPainter, QPainterPath
        from PyQt6.QtCore import QRectF
        c = self._theme.c
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        path = QPainterPath()
        path.addRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 2), 16, 16)
        painter.fillPath(path, QColor(c["surfaceContainerLow"]))
        pen = QColor(c["primary"] if self._hover else c["outlineVariant"])
        pen.setAlphaF(0.85 if self._hover else 0.4)
        painter.setPen(pen)
        painter.drawPath(path)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        # дочерние виджеты показываются после родителя — прячем на следующем тике
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(0, self._sync_play_visibility)

    def _sync_play_visibility(self) -> None:
        if self._hover:
            self.play_button.show()
            self.play_button.raise_()
        else:
            self.play_button.hide()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.play_button.show()
        self.play_button.raise_()
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.play_button.hide()
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.opened.emit(self.item)
        super().mousePressEvent(event)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.play_button.set_theme(theme)
        c = theme.c
        self.ring.setStyleSheet(
            f"QPushButton {{ background: transparent; border: 2px solid "
            f"{c['onSurfaceVariant']}; border-radius: 14px; }}")
        c = theme.c
        self.art.setStyleSheet(
            f"background-color: {c['surfaceContainerHigh']};"
            " border-radius: 12px;")
        if self._symbol:
            self.icon_label.setStyleSheet(
                f"color: {c['onSurfaceVariant']}; background: transparent;"
                " font-size: 44px; font-weight: 700;")
        else:
            from PyQt6.QtCore import QByteArray, QRectF, Qt
            from PyQt6.QtGui import QPainter, QPixmap
            from PyQt6.QtSvg import QSvgRenderer
            from .icons import PATHS
            svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
                   f'<path fill="{c["onSurfaceVariant"]}" d="{PATHS["cube"]}"/></svg>').encode()
            renderer = QSvgRenderer(QByteArray(svg))
            pm = QPixmap(104, 104)
            pm.fill(Qt.GlobalColor.transparent)
            pn = QPainter(pm)
            pn.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            renderer.render(pn, QRectF(0, 0, 104, 104))
            pn.end()
            self.icon_label.setPixmap(pm)
            self.icon_label.setStyleSheet("background: transparent;")
        self.name_label.setStyleSheet(
            f"color: {c['onSurface']}; font-size: 15px;"
            " font-weight: 700; background: transparent;")
        self.meta_label.setStyleSheet(
            f"color: {c['onSurfaceVariant']}; font-size: 12px;"
            " font-weight: 600; background: transparent;")


class AddTile(QPushButton):
    """Плитка «+» для создания новой сборки."""

    def __init__(self, theme: Theme, parent: Optional[QWidget] = None):
        super().__init__("+", parent)
        self.setObjectName("InstanceAdd")
        self.setFixedSize(196, 236)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class InstancesPage(QWidget):
    """Страница сборок: сетка квадратных плиток."""

    create_requested = pyqtSignal()
    open_requested = pyqtSignal(dict)
    play_requested = pyqtSignal(dict)

    def __init__(self, theme: Theme, root: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self.root = root

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(14)

        header = QHBoxLayout()
        title = QLabel("Сборки")
        title.setObjectName("PageHeader")
        header.addWidget(title)
        header.addStretch(1)
        layout.addLayout(header)

        self.empty = QLabel("Пока нет сборок — создайте первую кнопкой «+»")
        self.empty.setObjectName("Support")
        layout.addWidget(self.empty)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.container = QWidget()
        self.container.setObjectName("ListScroll")
        self.container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.grid = QGridLayout(self.container)
        self.grid.setContentsMargins(0, 0, 8, 0)
        self.grid.setSpacing(16)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.scroll.setWidget(self.container)
        layout.addWidget(self.scroll, 1)

        self._tiles: List[QWidget] = []
        self._columns = 4

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        width = max(1, self.scroll.viewport().width() - 8)
        columns = max(1, (width + 16) // (196 + 16))
        if columns != self._columns:
            self.refresh()

    def refresh(self) -> None:
        for tile in self._tiles:
            tile.hide()
            tile.setParent(None)
            tile.deleteLater()
        self._tiles = []
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        items = instances.load(self.root)
        self.empty.setVisible(not items)

        width = max(1, self.scroll.viewport().width() - 8)
        columns = max(1, (width + 16) // (196 + 16))
        self._columns = columns
        entry = AddTile(self._theme)
        entry.clicked.connect(self.create_requested.emit)
        self._tiles.append(entry)
        self.grid.addWidget(entry, 0, 0)

        position = 1
        for item in items:
            tile = InstanceTile(item, self._theme)
            tile.opened.connect(self.open_requested.emit)
            tile.play.connect(self.play_requested.emit)
            tile.delete.connect(self._delete)
            self._tiles.append(tile)
            row, col = divmod(position, columns)
            self.grid.addWidget(tile, row, col)
            position += 1

    def _delete(self, item: Dict[str, Any]) -> None:
        instances.delete(self.root, item.get("id", ""))
        self.refresh()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        for tile in self._tiles:
            if hasattr(tile, "set_theme"):
                tile.set_theme(theme)
