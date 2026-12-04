"""Страница со списком версий + hero-карточка запуска."""
from __future__ import annotations

import threading
from typing import Any, Callable, Dict, List, Optional

from PyQt6 import sip
from PyQt6.QtCore import QObject, QRectF, QSize, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QScrollArea,
                             QSizePolicy, QVBoxLayout, QWidget)

from ..core import download as dl
from ..core.installer import list_installed
from ..ui.theme import Theme
from ..ui.widgets import Chip, IconButton, RippleButton, Switch, divider

MANIFEST_CACHE = "_manifest_cache.json"


class ManifestLoader(QObject):
    """Загрузка манифеста в daemon-потоке; сигналы доставляются в GUI-поток."""

    loaded = pyqtSignal(list)
    failed = pyqtSignal(str)

    def __init__(self, cache_path: str, parent: Optional[QObject] = None):
        super().__init__(parent)
        self.cache_path = cache_path

    def run(self) -> None:
        import json
        import os
        try:
            manifest = dl.load_manifest()
            versions = manifest.get("versions") or []
            try:
                os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
                with open(self.cache_path, "w", encoding="utf-8") as fh:
                    json.dump(versions, fh)
            except OSError:
                pass
            self.loaded.emit(versions)
        except Exception as exc:  # noqa: BLE001
            cached: List[Dict[str, Any]] = []
            try:
                with open(self.cache_path, "r", encoding="utf-8") as fh:
                    cached = json.load(fh)
            except (OSError, ValueError):
                cached = []
            if cached:
                self.loaded.emit(cached)
            else:
                self.failed.emit(str(exc))


class VersionRow(QWidget):
    """Строка версии в списке: название, дата/тип, статус, иконка запуска."""

    clicked = pyqtSignal(str)
    play_clicked = pyqtSignal(str)

    def __init__(self, version: Dict[str, Any], theme: Theme, *, installed: bool = False,
                 selected: bool = False, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.version = version
        self.version_id = version.get("id", "")
        self._theme = theme
        self._installed = installed
        self.setObjectName("VersionRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(False)
        self.setFixedHeight(72)
        self.setProperty("selected", "true" if selected else "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 12, 10)
        layout.setSpacing(12)

        text_box = QVBoxLayout()
        text_box.setSpacing(0)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        self.title = QLabel(self.version_id)
        self.title.setObjectName("RowTitle")
        self.title.setProperty("selected", "true" if selected else "false")
        self.title.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        title_row.addWidget(self.title, 0, Qt.AlignmentFlag.AlignLeft)

        vtype = version.get("type", "release")
        type_label = {"release": "release", "snapshot": "snapshot", "old_beta": "beta", "old_alpha": "alpha"}.get(vtype, vtype)
        self.type_chip = Chip(type_label, theme, accent=(vtype == "release"))
        title_row.addWidget(self.type_chip, 0, Qt.AlignmentFlag.AlignLeft)
        if installed:
            title_row.addWidget(Chip("установлена", theme), 0, Qt.AlignmentFlag.AlignLeft)
        title_row.addStretch(1)
        text_box.addLayout(title_row)

        raw_date = version.get("releaseTime") or version.get("time") or ""
        date = raw_date.split("T")[0] if raw_date else ""
        self.subtitle = QLabel(date)
        self.subtitle.setObjectName("RowSubtitle")
        self.subtitle.setProperty("selected", "true" if selected else "false")
        text_box.addWidget(self.subtitle)
        layout.addLayout(text_box, 1)

        self.play_button = IconButton("play", theme, size=40, variant="tonal")
        self.play_button.setToolTip("Запустить")
        self.play_button.clicked.connect(lambda: self.play_clicked.emit(self.version_id))
        layout.addWidget(self.play_button, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", "true" if selected else "false")
        for widget in (self.title, self.subtitle):
            widget.setProperty("selected", "true" if selected else "false")
            widget.style().unpolish(widget)
            widget.style().polish(widget)
        self.style().unpolish(self)
        self.style().polish(self)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.play_button.set_theme(theme)
        self.type_chip.set_theme(theme)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.version_id)


class VersionList(QWidget):
    """Прокручиваемый список версий с поиском."""

    version_selected = pyqtSignal(str)
    version_play = pyqtSignal(str)
    versions_loaded = pyqtSignal()

    def __init__(self, theme: Theme, root: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self.root = root
        self._rows: List[VersionRow] = []
        self._versions: List[Dict[str, Any]] = []
        self._selected: Optional[str] = None
        self._query = ""

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск версии")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._on_search)
        search_row.addWidget(self.search, 1)

        self.refresh_button = IconButton("refresh", theme, size=44)
        self.refresh_button.setToolTip("Обновить список версий")
        search_row.addWidget(self.refresh_button)
        outer.addLayout(search_row)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setObjectName("ListScroll")
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.container = QWidget()
        self.container.setObjectName("ListScroll")
        self.container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.list_layout = QVBoxLayout(self.container)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(4)
        self.list_layout.addStretch(1)
        self.scroll.setWidget(self.container)
        outer.addWidget(self.scroll, 1)

        self.empty = QLabel("Версии не загружены")
        self.empty.setObjectName("Support")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(self.empty)
        self.empty.hide()

        self.refresh_button.clicked.connect(lambda: self.request_manifest())

    # ---------- данные ----------
    def request_manifest(self) -> None:
        import os
        import threading
        self.empty.setText("Загрузка списка версий...")
        self.empty.show()
        loader = ManifestLoader(os.path.join(self.root, "launcher", MANIFEST_CACHE), self)
        loader.loaded.connect(self.set_versions)
        loader.failed.connect(self._on_failed)
        self._loader = loader
        threading.Thread(target=loader.run, daemon=True).start()

    def _on_failed(self, message: str) -> None:
        self.empty.setText(f"Не удалось получить список версий: {message}")
        self.empty.show()

    def set_versions(self, versions: List[Dict[str, Any]]) -> None:
        self._versions = [v for v in versions if v.get("type") in ("release", "snapshot")]
        self.empty.hide()
        self._rebuild()
        self.versions_loaded.emit()

    def _on_search(self, text: str) -> None:
        self._query = text.strip().lower()
        self._rebuild()

    def _rebuild(self) -> None:
        for row in self._rows:
            row.hide()
            row.setParent(None)
            row.deleteLater()
        self._rows = []

        installed = set(list_installed(self.root))
        shown = 0
        for version in self._versions:
            if self._query and self._query not in version.get("id", "").lower():
                continue
            row = VersionRow(version, self._theme, installed=version.get("id") in installed,
                             selected=version.get("id") == self._selected)
            row.clicked.connect(self._on_row_clicked)
            row.play_clicked.connect(self.version_play.emit)
            self.list_layout.insertWidget(self.list_layout.count() - 1, row)
            self._rows.append(row)
            self._animate_in(row, shown)
            shown += 1
        if shown == 0 and self._versions:
            self.empty.setText("Ничего не найдено")
            self.empty.show()

        spacing = self.list_layout.spacing()
        needed = shown * 72 + max(0, shown - 1) * spacing
        self.container.setMinimumHeight(needed)
        self.list_layout.activate()
        self.container.updateGeometry()

    def _animate_in(self, row: QWidget, index: int) -> None:
        """Появление: только затухание, позицией владеет layout."""
        from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QTimer
        from PyQt6.QtWidgets import QGraphicsOpacityEffect

        if index > 10:
            return
        effect = QGraphicsOpacityEffect(row)
        row.setGraphicsEffect(effect)
        effect.setOpacity(0.0)

        fade = QPropertyAnimation(effect, b"opacity", row)
        fade.setDuration(180)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)

        def cleanup() -> None:
            if not sip.isdeleted(row):
                row.setGraphicsEffect(None)

        fade.finished.connect(cleanup)

        def begin() -> None:
            if sip.isdeleted(row):
                return
            fade.start()

        starter = QTimer(row)
        starter.setSingleShot(True)
        starter.timeout.connect(begin)
        starter.start(max(0, min(index, 8) * 24))

    def _on_row_clicked(self, version_id: str) -> None:
        self.select(version_id)
        self.version_selected.emit(version_id)

    def select(self, version_id: str) -> None:
        self._selected = version_id
        for row in self._rows:
            row.set_selected(row.version_id == version_id)

    def selected(self) -> Optional[str]:
        return self._selected

    def refresh_installed(self) -> None:
        installed = set(list_installed(self.root))
        for row in self._rows:
            row._installed = row.version_id in installed

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.refresh_button.set_theme(theme)
        for row in self._rows:
            row.set_theme(theme)
