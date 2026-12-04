"""Создание сборки: название, иконка, версия Minecraft, загрузчик и его версия."""
from __future__ import annotations

from typing import List, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit,
                             QPushButton, QVBoxLayout, QWidget)

from .theme import Theme
from .widgets import RippleButton

EMOJI = ["", "A", "B", "C", "F", "M", "S", "T", "W", "Z"]


class CreateInstanceDialog(QDialog):
    """Модальное окно создания сборки. Результат — словарь или None."""

    def __init__(self, theme: Theme, versions: List,
                 loaders: List[str], parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self.data: Optional[dict] = None
        self.setWindowTitle("Новая сборка")
        self.setModal(True)
        self.setMinimumWidth(460)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._drag = None
        c = theme.c
        self.setStyleSheet(
            f"QDialog {{ background: transparent; }}"
            f"#DialogRoot {{ background: {c['surface']};"
            " border-radius: 18px; border: 1px solid "
            f"{c['outlineVariant']}; }}"
            f"QLabel {{ background: transparent; }}"
            f"QComboBox {{ background: {c['surfaceContainerHighest']};"
            f" color: {c['onSurface']}; border: 1px solid {c['outlineVariant']};"
            " border-radius: 10px; padding: 8px 10px; }"
            f"QComboBox QAbstractItemView {{ background: {c['surfaceContainerHigh']};"
            f" color: {c['onSurface']}; border: 1px solid {c['outlineVariant']}; }}"
            f"QPushButton {{ background: {c['surfaceContainerHighest']};"
            f" color: {c['onSurfaceVariant']}; border: 1px solid {c['outlineVariant']};"
            " border-radius: 10px; padding: 6px 12px; }"
            f"QPushButton:checked {{ background: {c['primary']};"
            f" color: {c['onPrimary']}; border: 1px solid {c['primary']}; }}"
            f"QLineEdit {{ background: {c['surfaceContainerHighest']};"
            f" color: {c['onSurface']}; border: 1px solid {c['outlineVariant']};"
            " border-radius: 10px; padding: 8px 10px; }")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self._root = QWidget(self)
        self._root.setObjectName("DialogRoot")
        outer.addWidget(self._root)
        layout = QVBoxLayout(self._root)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(12)

        title_row = QHBoxLayout()
        title = QLabel("Новая сборка")
        title.setObjectName("PageHeader")
        title_row.addWidget(title)
        title_row.addStretch(1)
        from .icons import icon as svg_icon
        close_btn = QPushButton()
        close_btn.setObjectName("DialogClose")
        close_btn.setFixedSize(32, 32)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setIcon(svg_icon("close", c["onSurfaceVariant"], 16))
        close_btn.clicked.connect(self.reject)
        close_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none;"
            " border-radius: 8px; }"
            f"QPushButton:hover {{ background: {c['surfaceContainerHighest']}; }}")
        title_row.addWidget(close_btn)
        layout.addLayout(title_row)

        self.name = QLineEdit()
        self.name.setPlaceholderText("Название сборки")
        layout.addWidget(self.name)

        layout.addWidget(self._label("Иконка"))
        icons = QHBoxLayout()
        icons.setSpacing(6)
        self._icon = EMOJI[0]
        self._icon_buttons = []
        for symbol in EMOJI:
            button = QPushButton(symbol, self)
            button.setFixedSize(40, 40)
            if not symbol:
                from PyQt6.QtCore import QByteArray, QRectF
                from PyQt6.QtGui import QIcon, QPainter, QPixmap
                from PyQt6.QtSvg import QSvgRenderer
                from .icons import PATHS
                svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
                       f'<path fill="{theme.c["onSurface"]}" d="{PATHS["cube"]}"/></svg>').encode()
                r = QSvgRenderer(QByteArray(svg))
                pm = QPixmap(24, 24)
                pm.fill(Qt.GlobalColor.transparent)
                pn = QPainter(pm)
                pn.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                r.render(pn, QRectF(0, 0, 24, 24))
                pn.end()
                button.setIcon(QIcon(pm))
                button.setIconSize(__import__("PyQt6.QtCore", fromlist=["QSize"]).QSize(24, 24))
                button.setText("")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setCheckable(True)
            button.clicked.connect(lambda _=False, s=symbol: self._pick_icon(s))
            icons.addWidget(button)
            self._icon_buttons.append(button)
        icons.addStretch(1)
        layout.addLayout(icons)

        layout.addWidget(self._label("Версия Minecraft"))
        from .filtering import filter_versions
        self._versions = versions or [{"id": "1.21.4", "type": "release"}]
        same = QHBoxLayout()
        self.mc = QComboBox()
        same.addWidget(self.mc, 1)
        self._snap_check = QPushButton("Снапшоты")
        self._snap_check.setCheckable(True)
        self._snap_check.setFixedHeight(34)
        self._snap_check.toggled.connect(self._refill_versions)
        same.addWidget(self._snap_check)
        layout.addLayout(same)
        self._refill_versions()

        layout.addWidget(self._label("Загрузчик"))
        self.loader = QComboBox()
        self.loader.addItems(loaders or ["vanilla", "fabric", "forge"])
        self.loader.currentTextChanged.connect(self._on_loader)
        layout.addWidget(self.loader)

        self.loader_version_label = self._label("Версия загрузчика")
        layout.addWidget(self.loader_version_label)
        self.loader_version = QComboBox()
        self.loader_version.setEditable(False)
        layout.addWidget(self.loader_version)
        self.mc.currentTextChanged.connect(self._reload_loader_versions)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = RippleButton("Отмена", self, theme=theme, variant="text", radius=18)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        create = RippleButton("Создать", self, theme=theme, variant="filled",
                              radius=18, icon_name="check")
        create.clicked.connect(self._create)
        buttons.addWidget(create)
        layout.addLayout(buttons)

        self._on_loader(self.loader.currentText())
        self.name.returnPressed.connect(self._create)
        self._pick_icon(EMOJI[0])

    def _label(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("LabelSmall")
        return label

    def _pick_icon(self, symbol: str) -> None:
        self._icon = symbol
        c = self._theme.c
        for button, name in zip(self._icon_buttons, EMOJI):
            on = name == symbol
            button.setChecked(on)
            button.setStyleSheet(
                f"QPushButton {{ border-radius: 12px; font-size: 18px; font-weight: 700;"
                f" background: {c['primary'] if on else c['surfaceContainerHighest']};"
                f" color: {c['onPrimary'] if on else c['onSurface']}; border: none; }}")

    def _refill_versions(self, *_args) -> None:
        from .filtering import filter_versions
        show = self._snap_check.isChecked()
        current = self.mc.currentText()
        self.mc.blockSignals(True)
        self.mc.clear()
        self.mc.addItems([v.get("id", "") for v in filter_versions(self._versions, show)])
        if current and self.mc.findText(current) >= 0:
            self.mc.setCurrentText(current)
        self.mc.blockSignals(False)

    def _on_loader(self, value: str) -> None:
        needs = value not in ("", "vanilla")
        self.loader_version_label.setVisible(needs)
        self.loader_version.setVisible(needs)
        if needs:
            self._reload_loader_versions()

    def _reload_loader_versions(self) -> None:
        loader = self.loader.currentText()
        if loader in ("", "vanilla"):
            return
        from ..core.loaders import loader_versions
        items = loader_versions(self.mc.currentText().strip(), loader)
        self.loader_version.blockSignals(True)
        self.loader_version.clear()
        if items:
            self.loader_version.addItems(items)
        else:
            self.loader_version.addItem("последняя")
        self.loader_version.blockSignals(False)

    def _chosen_loader_version(self) -> str:
        if self.loader.currentText() in ("", "vanilla"):
            return ""
        value = self.loader_version.currentText().strip()
        return "" if value == "последняя" else value

    def _create(self) -> None:
        errors = []
        name = self.name.text().strip()
        if not name:
            errors.append("название")
        if not errors:
            self.data = {
                "name": name,
                "icon": self._icon,
                "mc": self.mc.currentText().strip(),
                "loader": self.loader.currentText(),
                "loader_version": self._chosen_loader_version(),
            }
            self.accept()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 60:
            self._drag = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag = None
        super().mouseReleaseEvent(event)
