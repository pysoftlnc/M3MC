"""Главная страница: фоновая заливка на всю страницу + два dropdown-выбора."""
from __future__ import annotations

import math
import time
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import (QEasingCurve, QEvent, QPoint, QPointF, QPropertyAnimation, QRect,
                          QRectF, QSize, Qt, QTimer, pyqtProperty, pyqtSignal)
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (QComboBox, QGridLayout, QHBoxLayout, QLabel,
                             QListWidget, QListWidgetItem, QSizePolicy, QVBoxLayout,
                             QWidget)

from .filtering import filter_versions
from .icons import icon as svg_icon
from .theme import Theme
from .widgets import Chip, IconButton, RippleButton


class Dropdown(QWidget):
    """Выбор по клику: открывается вниз/вверх, повторный клик закрывает."""

    changed = pyqtSignal(str)
    snapshots_changed = pyqtSignal(bool)

    def __init__(self, theme: Theme, title: str, placeholder: str = "не выбрано",
                 parent: Optional[QWidget] = None, maximum_height: int = 320,
                 footer: Optional[str] = None):
        super().__init__(parent)
        self._theme = theme
        self._title = title
        self._placeholder = placeholder
        self._value = ""
        self._items: List[Dict[str, str]] = []
        self._all_items: List[Dict[str, str]] = []
        self._open = False
        self._hover = -1
        self._footer = footer
        self._footer_checked = False
        self.show_all = True
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(64)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        self._popup = None
        self._list = None
        self._header = None
        self._header_h = 34 if footer else 0

    # ---------- данные ----------
    def _ensure_popup(self) -> None:
        """Создаём лениво, чтобы родителем было реальное окно."""
        if self._popup is not None:
            return
        self._popup = QWidget(self.window())
        self._popup.setObjectName("DropdownPopup")
        self._popup.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._popup.setMouseTracking(True)
        popup_layout = QVBoxLayout(self._popup)
        popup_layout.setContentsMargins(6, 6, 6, 6)
        popup_layout.setSpacing(2)

        if self._footer:
            from .content_widgets import Checkbox
            self._header = QWidget(self._popup)
            self._header.setObjectName("DropdownFooter")
            self._header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            self._header.setFixedHeight(self._header_h)
            header_layout = QHBoxLayout(self._header)
            header_layout.setContentsMargins(8, 0, 8, 0)
            self._check = Checkbox(self._theme, self._footer, checked=self.show_all)
            self._check.toggled.connect(self.set_show_all)
            header_layout.addWidget(self._check, 1)
            popup_layout.addWidget(self._header)

        self._list = QListWidget()
        self._list.setObjectName("DropdownList")
        self._list.setFrameShape(QListWidget.Shape.NoFrame)
        self._list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.itemClicked.connect(self._on_pick)
        popup_layout.addWidget(self._list)
        self._popup.hide()
        self.set_theme(self._theme)
        self._refill()

    def _refill(self) -> None:
        if self._list is None:
            return
        self._list.clear()
        for item in filter_versions(self._all_items, self.show_all):
            entry = QListWidgetItem(item.get("label", ""))
            entry.setData(Qt.ItemDataRole.UserRole, item.get("value", ""))
            self._list.addItem(entry)

    def set_items(self, items: List[Dict[str, str]]) -> None:
        self._all_items = items
        self._items = filter_versions(items, self.show_all)
        self._refill()
        self.update()

    def set_value(self, value: str) -> None:
        self._value = value
        if self._list is not None:
            for row in range(self._list.count()):
                item = self._list.item(row)
                if item.data(Qt.ItemDataRole.UserRole) == value:
                    item.setSelected(True)
        self.update()

    def value(self) -> str:
        return self._value

    def label(self) -> str:
        for item in self._items:
            if item.get("value") == self._value:
                return item.get("label", self._value)
        return self._value or ""

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        if self._popup is None:
            return
        self._popup.setStyleSheet(
            f"#DropdownPopup {{ background: {theme.c['surfaceContainerHigh']};"
            f" border: 1px solid {theme.c['outlineVariant']}; border-radius: 16px; }}"
            f"QListWidget#DropdownList {{ background: transparent; border: none;"
            f" color: {theme.c['onSurface']}; outline: none; }}"
            f"QListWidget#DropdownList::item {{ padding: 9px 12px; border-radius: 8px; }}"
            f"QListWidget#DropdownList::item:selected {{"
            f" background: {theme.c['secondaryContainer']}; color: {theme.c['onSecondaryContainer']}; }}"
            f"QListWidget#DropdownList::item:hover {{"
            f" background: {theme.c['surfaceContainerHighest']}; }}")
        self._paint_header()
        self.update()

    # ---------- открытие ----------
    def toggle(self) -> None:
        self.close_popup() if self._open else self.open_popup()

    def open_popup(self) -> None:
        if not self._items and not self._footer:
            return
        self._ensure_popup()
        rows = min(len(self._items), 8)
        row_h = 36
        height = rows * row_h + 12 + self._header_h
        width = max(self.width(), 260)
        top_left = self.mapTo(self.window(), QPoint(0, 0))
        window_h = self.window().height()
        below = top_left.y() + self.height() + 6
        above = top_left.y() - height - 6
        if below + height <= window_h - 8:
            y = below
        elif above >= 8:
            y = above
        else:
            y = max(8, min(below, window_h - height - 8))
        self._popup.setGeometry(top_left.x(), y, width, height)
        self._popup.raise_()
        self._popup.show()
        self._animate_popup(y, height)
        self._open = True
        self.update()

    def _animate_popup(self, y: int, height: int) -> None:
        """Вылет панели: сверху если открылась вниз, снизу если вверх."""
        from PyQt6.QtCore import QEasingCurve, QPropertyAnimation
        from PyQt6.QtWidgets import QGraphicsOpacityEffect

        effect = QGraphicsOpacityEffect(self._popup)
        self._popup.setGraphicsEffect(effect)
        opens_down = y >= self.mapTo(self.window(), QPoint(0, 0)).y()
        shift = -10 if opens_down else 10
        start = QRect(self._popup.geometry())
        start.translate(0, shift)

        if getattr(self, "_popup_anim", None) is not None:
            self._popup_anim.stop()
            self._popup_fade.stop()

        geom = QPropertyAnimation(self._popup, b"geometry")
        geom.setDuration(160)
        geom.setStartValue(start)
        geom.setEndValue(self._popup.geometry())
        geom.setEasingCurve(QEasingCurve.Type.OutCubic)

        fade = QPropertyAnimation(effect, b"opacity")
        fade.setDuration(140)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)

        geom.finished.connect(lambda: self._popup.setGraphicsEffect(None))
        self._popup_anim = geom
        self._popup_fade = fade
        geom.start()
        fade.start()

    def close_popup(self) -> None:
        self._open = False
        if self._popup is not None:
            self._popup.hide()
        self.update()

    def _on_pick(self, item: QListWidgetItem) -> None:
        value = item.data(Qt.ItemDataRole.UserRole)
        self._value = str(value)
        self.close_popup()
        self.update()
        self.changed.emit(self._value)

    # ---------- чекбокс в шапке панели ----------
    def set_show_all(self, enabled: bool) -> None:
        self.show_all = bool(enabled)
        self._items = filter_versions(self._all_items, self.show_all)
        self._refill()
        self._paint_header()
        if self._open:
            self.close_popup()
            self.open_popup()
        self.snapshots_changed.emit(self.show_all)

    def _paint_header(self) -> None:
        if self._header is None:
            return
        self._header.setStyleSheet("QWidget#DropdownFooter { background: transparent; }")
        if getattr(self, "_check", None) is not None:
            self._check.set_theme(self._theme)
            self._check.blockSignals(True)
            self._check.setChecked(self.show_all)
            self._check.blockSignals(False)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self._header and event.type() == QEvent.Type.MouseButtonPress:
            self.set_show_all(not self.show_all)
            return True
        return super().eventFilter(obj, event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle()

    def hideEvent(self, event) -> None:  # noqa: N802
        self.close_popup()
        super().hideEvent(event)

    def changeEvent(self, event) -> None:  # noqa: N802
        # закрываем при уходе окна в фон/смене страницы
        if event.type() == QEvent.Type.ActivationChange and not self.window().isActiveWindow():
            self.close_popup()
        super().changeEvent(event)

    # ---------- отрисовка ----------
    def paintEvent(self, event) -> None:  # noqa: N802
        c = self._theme.c
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = 16

        painter.setBrush(QColor(255, 255, 255, 18))
        border = QColor(c["outline"])
        border.setAlphaF(0.55)
        painter.setPen(QPen(border, 1))
        painter.drawRoundedRect(rect, radius, radius)

        # подпись сверху
        painter.setPen(QColor(c["onSurfaceVariant"]))
        small = painter.font()
        small.setPixelSize(11)
        small.setWeight(500)
        painter.setFont(small)
        painter.drawText(QRectF(18, 9, rect.width() - 50, 16),
                         int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), self._title)

        # значение
        painter.setPen(QColor(c["onSurface"] if self._value else c["onSurfaceVariant"]))
        big = painter.font()
        big.setPixelSize(17)
        big.setWeight(500)
        painter.setFont(big)
        text = self.label() or self._placeholder
        painter.drawText(QRectF(18, 27, rect.width() - 54, 26),
                         int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), text)

        # шеврон
        name = "expand" if self._open else "chevron"
        chev = svg_icon(name, c["onSurfaceVariant"], 22)
        chev.paint(painter, QRectF(rect.width() - 40, 20, 22, 22).toRect())


class InstanceRow(QWidget):
    """Строка сборки на главной: иконка, жирное имя, справа версия/загрузчик."""

    clicked = pyqtSignal(dict)
    play = pyqtSignal(dict)

    def __init__(self, item: Dict[str, Any], theme: Theme,
                 parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.item = item
        self._theme = theme
        self.setObjectName("VersionRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(72)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 12, 10)
        layout.setSpacing(14)

        symbol = str(item.get("icon") or "").strip()
        self.icon = QLabel(symbol[:2] if symbol else "",
                           self)
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon.setFixedSize(44, 44)
        layout.addWidget(self.icon)

        name = QLabel(str(item.get("name") or ""))
        name.setObjectName("RowTitle")
        layout.addWidget(name, 1)

        loader = item.get("loader") or "vanilla"
        label = {"vanilla": "Vanilla", "fabric": "Fabric", "forge": "Forge"}.get(loader, loader.title())
        ver = item.get("loader_version") or ""
        meta_text = f"{label} {item.get('mc', '')}".strip()
        if ver and loader != "vanilla":
            meta_text += f" · {ver}"
        meta = QLabel(meta_text)
        meta.setObjectName("RowSubtitle")
        meta.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(meta)

        self.play_button = IconButton("play", theme, self, size=36, variant="tonal")
        self.play_button.setToolTip("Играть")
        self.play_button.clicked.connect(lambda: self.play.emit(self.item))
        layout.addWidget(self.play_button)
        self.set_theme(theme)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.item)
        super().mousePressEvent(event)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.play_button.set_theme(theme)
        c = theme.c
        self.icon.setStyleSheet(
            f"background: {c['secondaryContainer']}; color: {c['onSecondaryContainer']};"
            "border-radius: 12px; font-size: 18px; font-weight: 700;")


class HomePage(QWidget):
    """Фон на всю страницу с градиентом вниз + крупный заголовок и два выбора."""

    play_clicked = pyqtSignal()
    stop_clicked = pyqtSignal()
    cancel_clicked = pyqtSignal()
    version_changed = pyqtSignal(str)
    loader_changed = pyqtSignal(str)
    folder_clicked = pyqtSignal()
    create_requested = pyqtSignal()
    instance_opened = pyqtSignal(dict)
    instance_play = pyqtSignal(dict)

    def __init__(self, theme: Theme, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self._title = "Готовые сборки"
        self._subtitle = "Откройте сборку или создайте новую"
        self._status = ""
        self._percent = ""
        self._running = False
        self._downloading = False
        self._speed_samples: List[tuple] = []



        self._drift = 0.0
        self._drift2 = 0.0
        self._drift3 = 0.0
        self._drift4 = 0.0
        self._drift_anim_enabled = True
        self._drift_timer = QTimer(self)
        self._drift_timer.setSingleShot(True)
        self._drift_timer.timeout.connect(self._next_drift)
        self._drift_anims = []
        for prop in (b"drift", b"drift2", b"drift3", b"drift4"):
            anim = QPropertyAnimation(self, prop, self)
            anim.setDuration(3200)
            anim.setEasingCurve(QEasingCurve.Type.InOutSine)
            self._drift_anims.append(anim)
        self._drift_anims[-1].finished.connect(self._schedule_drift)
        QTimer.singleShot(1200, lambda: self._drift_timer.start(0))
        self._drift_pending = True

        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 34, 40, 18)
        layout.setSpacing(0)
        top = QHBoxLayout()
        self.brand = QLabel("M3MC")
        self.brand.setObjectName("LabelSmall")
        top.addWidget(self.brand)
        top.addStretch(1)
        self.installed_chip = Chip("", theme)
        top.addWidget(self.installed_chip)
        layout.addLayout(top)
        layout.addSpacing(26)
        self.title = QLabel("Готовые сборки")
        self.title.setObjectName("HeroTitle")
        layout.addWidget(self.title)
        self.subtitle = QLabel("Откройте сборку или создайте новую")
        self.subtitle.setObjectName("HeroSub")
        layout.addWidget(self.subtitle)
        layout.addSpacing(20)
        # весь выбор сборки и запуск прижат вниз
        self._instances: List[dict] = []
        self.instances_box = None
        self.instances_layout = None

        layout.addStretch(1)

        pick_row = QHBoxLayout()
        pick_row.setSpacing(12)
        self.instance_combo = QComboBox()
        self.instance_combo.setFixedHeight(52)
        self.instance_combo.currentIndexChanged.connect(self._on_instance_changed)
        pick_row.addWidget(self.instance_combo, 1)

        self.play_btn = RippleButton("Играть", self, theme=theme, variant="filled",
                                     radius=24, icon_name="play")
        self.play_btn.setFixedHeight(52)
        self.play_btn.setMinimumWidth(160)
        self.play_btn.clicked.connect(self._play_current)
        pick_row.addWidget(self.play_btn)
        layout.addLayout(pick_row)

        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        self.cancel_button = RippleButton("Отменить", self, theme=theme, variant="tonal",
                                          radius=24, icon_name="close")
        self.cancel_button.setFixedHeight(52)
        self.cancel_button.clicked.connect(self.cancel_clicked.emit)
        self.cancel_button.hide()
        bottom.addWidget(self.cancel_button)
        self.status = QLabel("")
        self.status.setObjectName("HeroSub")
        bottom.addWidget(self.status)
        bottom.addStretch(1)
        self.percent = QLabel("")
        self.percent.setObjectName("HeroPercent")
        bottom.addWidget(self.percent)
        layout.addLayout(bottom)

        # совместимость: внешние вызовы set_versions/set_version больше не нужны
        self.version_dd = None
        self.loader_dd = None
        self.play_button = self.cancel_button
        self._tiles = []
    # ---------- данные ----------
    def get_drift(self) -> float:
        return self._drift

    def set_drift(self, value: float) -> None:
        self._drift = float(value)
        self.update()

    drift = pyqtProperty(float, fget=get_drift, fset=set_drift)

    def get_drift2(self) -> float:
        return self._drift2

    def set_drift2(self, value: float) -> None:
        self._drift2 = float(value)
        self.update()

    drift2 = pyqtProperty(float, fget=get_drift2, fset=set_drift2)

    def get_drift3(self) -> float:
        return self._drift3

    def set_drift3(self, value: float) -> None:
        self._drift3 = float(value)
        self.update()

    drift3 = pyqtProperty(float, fget=get_drift3, fset=set_drift3)

    def get_drift4(self) -> float:
        return self._drift4

    def set_drift4(self, value: float) -> None:
        self._drift4 = float(value)
        self.update()

    drift4 = pyqtProperty(float, fget=get_drift4, fset=set_drift4)

    def set_drift_enabled(self, enabled: bool) -> None:
        self._drift_anim_enabled = bool(enabled)
        for anim in getattr(self, "_drift_anims", []):
            anim.stop()
        self._drift_timer.stop()
        if enabled:
            self._drift_timer.start(400)
        else:
            self._drift = self._drift2 = self._drift3 = self._drift4 = 0.0
            self.update()

    def _schedule_drift(self) -> None:
        if not self._drift_anim_enabled:
            return
        self._drift_timer.start(120)

    def set_versions(self, items: List[Dict[str, str]]) -> None:
        """Оставлено для совместимости: в главной выбора версий больше нет."""

    def set_version(self, version_id: Optional[str]) -> None:
        self._title = version_id or "Готовые сборки"
        self.title.setText(self._title)
        self.subtitle.setText("Выберите сборку или создайте новую")

    def _small_label(self, text: str):
        lbl = QLabel(text)
        lbl.setObjectName("LabelSmall")
        return lbl

    def _instance_meta(self, item: dict) -> str:
        loader = item.get("loader") or "vanilla"
        label = {"vanilla": "Vanilla", "fabric": "Fabric",
                 "forge": "Forge"}.get(loader, loader.title())
        ver = item.get("loader_version") or ""
        text = f"{label} {item.get('mc', '')}".strip()
        if ver and loader != "vanilla":
            text += f" · {ver}"
        return text

    def set_instances(self, items: List[dict]) -> None:
        """Заполняет выпадающий список сборок."""
        self._instances = list(items)
        self.instance_combo.blockSignals(True)
        self.instance_combo.clear()
        for item in items:
            self.instance_combo.addItem(
                f"{item.get('name', '')}    ·    {self._instance_meta(item)}")
        self.instance_combo.blockSignals(False)
        self.play_btn.setEnabled(bool(items))

    def _current_instance(self):
        idx = self.instance_combo.currentIndex()
        if 0 <= idx < len(self._instances):
            return self._instances[idx]
        return None

    def _on_instance_changed(self, _index: int) -> None:
        pass

    def _play_current(self) -> None:
        item = self._current_instance()
        if item is not None:
            self.instance_play.emit(item)

    def _next_drift(self) -> None:
        if not self._drift_anim_enabled or not self.isVisible():
            return
        import random
        current = [self._drift, self._drift2, self._drift3, self._drift4]
        target = [random.uniform(-60, 60), random.uniform(-40, 40),
                  random.uniform(-50, 50), random.uniform(-35, 35)]
        for anim, start, end in zip(self._drift_anims, current, target):
            anim.stop()
            anim.setStartValue(float(start))
            anim.setEndValue(float(end))
            anim.start()


    def selected_version(self) -> str:
        return self.version_dd.value()

    def set_busy(self, busy: bool, label: str = "") -> None:
        self._downloading = busy
        self.play_button.setVisible(not busy)
        self.cancel_button.setVisible(busy)
        self.play_button.setEnabled(not busy)
        self.status.setVisible(busy)
        if busy:
            self.status.setText(label or "Подготовка...")
            self.percent.setText("")
        else:
            self.percent.setText("")

    def set_progress(self, done: int, total: int, label: str) -> None:
        ratio = min(1.0, done / total) if total else 0.0
        self.percent.setText(f"{int(ratio * 100)}%")
        speed = self._speed(done)
        self.status.setText(f"{label} · {speed}" if speed else label)

    def _speed(self, done: int) -> str:
        now = time.monotonic()
        self._speed_samples.append((now, done))
        window = [s for s in self._speed_samples if now - s[0] <= 3.0][-40:]
        self._speed_samples = window
        if len(window) < 2 or now - window[0][0] <= 0.2:
            return ""
        rate = (done - window[0][1]) / (now - window[0][0])
        if rate <= 0:
            return ""
        return f"{rate / 1048576:.1f} МиБ/с" if rate >= 1048576 else f"{rate / 1024:.0f} КиБ/с"

    def set_running(self, running: bool, version_id: str = "") -> None:
        self._running = running
        self.set_busy(False)
        self.play_button.setText("Остановить" if running else "Играть")
        self.play_button.set_icon_name("close" if running else "play")
        self.status.setVisible(running)
        if running:
            self.status.setText(f"Запущено: {version_id}")

    def _on_click(self) -> None:
        self.stop_clicked.emit() if self._running else self.play_clicked.emit()

    def _on_loader(self, value: str) -> None:
        self.loader_changed.emit(value)

    def loader(self) -> str:
        return "vanilla"

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.cancel_button.set_theme(theme)
        self.installed_chip.set_theme(theme)
        if hasattr(self, "play_btn"):
            self.play_btn.set_theme(theme)
        self.update()

    # ---------- фон ----------
    def paintEvent(self, event) -> None:  # noqa: N802
        c = self._theme.c
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())

        base = QColor(c["surface"])
        painter.fillRect(rect, base)

        # верх: плотный primary, низ: полностью уходит в surface
        top = QColor(c["primary"])
        top.setAlphaF(0.55)
        mid = QColor(c["tertiary"])
        mid.setAlphaF(0.20)
        fade = QColor(base)
        fade.setAlphaF(1.0)

        gradient = QLinearGradient(0, 0, 0, rect.height())
        gradient.setColorAt(0.0, fade)
        gradient.setColorAt(0.06, top)
        gradient.setColorAt(0.52, mid)
        gradient.setColorAt(0.82, fade)
        gradient.setColorAt(1.0, fade)
        painter.fillRect(rect, gradient)

        # декоративные круги: с анимацией "плавный дрейф" из настроек
        painter.setPen(Qt.PenStyle.NoPen)
        glow = QColor(c["primary"])
        glow.setAlphaF(0.35)
        painter.setBrush(glow)
        painter.drawEllipse(QRectF(rect.width() - 300 + self._drift, -170 + self._drift2, 460, 460))
        softer = QColor(c["tertiary"])
        softer.setAlphaF(0.22)
        painter.setBrush(softer)
        painter.drawEllipse(QRectF(rect.width() - 430 + self._drift3, 90 + self._drift4, 260, 260))
