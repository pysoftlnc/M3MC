"""M3-компоненты для контента: Checkbox, карточка с баннером, плашка зависимостей."""
from __future__ import annotations

import os
import tempfile
from typing import Any, Callable, Dict, List, Optional

from PyQt6.QtCore import (QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, QTimer,
                          pyqtProperty, pyqtSignal)
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget)

from .icons import icon as svg_icon
from .theme import Theme
from .widgets import Chip, RippleButton

IMAGE_CACHE: Dict[str, QPixmap] = {}
RAW_CACHE: Dict[str, bytes] = {}
_HTTP = None


def _session():
    """Одно keep-alive соединение на все картинки: без TLS-хендшейка на каждую."""
    global _HTTP
    if _HTTP is None:
        import requests
        from requests.adapters import HTTPAdapter

        _HTTP = requests.Session()
        _HTTP.headers["User-Agent"] = "M3MC/1.4"
        adapter = HTTPAdapter(pool_connections=16, pool_maxsize=16)
        _HTTP.mount("https://", adapter)
    return _HTTP


def download_image(url: str) -> Optional[bytes]:
    """Только сеть + байты (можно звать из потока, без Qt-объектов)."""
    if not url:
        return None
    if url in RAW_CACHE:
        return RAW_CACHE[url]
    try:
        resp = _session().get(url, timeout=20)
        resp.raise_for_status()
        RAW_CACHE[url] = resp.content
        return resp.content
    except Exception:  # noqa: BLE001
        return None


def to_pixmap(url: str, size: int = 64) -> Optional[QPixmap]:
    """Создаёт QPixmap из уже скачанных байтов. Вызывать только в GUI-потоке."""
    if not url:
        return None
    if url in IMAGE_CACHE:
        return IMAGE_CACHE[url]
    data = RAW_CACHE.get(url)
    if not data:
        return None
    pix = QPixmap()
    if not pix.loadFromData(data):
        return None
    pix = pix.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                     Qt.TransformationMode.SmoothTransformation)
    IMAGE_CACHE[url] = pix
    return pix


class Checkbox(QWidget):
    """M3 Checkbox: квадрат со скруглением и анимированной галочкой."""

    toggled = pyqtSignal(bool)

    def __init__(self, theme: Theme, text: str = "", checked: bool = False,
                 parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self._checked = checked
        self._text = text
        self._progress = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"progress", self)
        self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(28)
        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)

    def get_progress(self) -> float:
        return self._progress

    def set_progress(self, value: float) -> None:
        self._progress = value
        self.update()

    progress = pyqtProperty(float, fget=get_progress, fset=set_progress)

    def _animate_to(self, target: float) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._progress)
        self._anim.setEndValue(target)
        self._anim.start()

    def isChecked(self) -> bool:  # noqa: N802
        return self._checked

    def setChecked(self, value: bool) -> None:  # noqa: N802
        value = bool(value)
        if value == self._checked:
            return
        self._checked = value
        self._animate_to(1.0 if value else 0.0)
        if not self.signalsBlocked():
            self.toggled.emit(value)

    def setText(self, text: str) -> None:  # noqa: N802
        self._text = text
        self.update()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        metrics = self.fontMetrics()
        return QSize(30 + metrics.horizontalAdvance(self._text) + 8, 28)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._checked = not self._checked
            self._animate_to(1.0 if self._checked else 0.0)
            self.toggled.emit(self._checked)

    def paintEvent(self, event) -> None:  # noqa: N802
        c = self._theme.c
        p = self._progress
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        box = QRectF(2, (self.height() - 18) / 2, 18, 18)

        # заливка растёт вместе с прогрессом
        if p > 0:
            fill = QColor(c["primary"])
            fill.setAlphaF(min(1.0, p * 1.3))
            painter.setBrush(fill)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(box, 4, 4)

        if p < 0.98:
            border = QColor(c["onSurfaceVariant"])
            border.setAlphaF(0.7 * (1.0 - p))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(border, 2))
            painter.drawRoundedRect(box.adjusted(1, 1, -1, -1), 3, 3)

        # галочка прорисовывается по мере прогресса
        if p > 0.15:
            path = QPainterPath()
            path.moveTo(box.left() + 4.5, box.center().y())
            path.lineTo(box.left() + 7.5, box.bottom() - 5)
            path.lineTo(box.right() - 4, box.top() + 5.5)
            pen = QPen(QColor(c["onPrimary"]), 2.2, Qt.PenStyle.SolidLine,
                       Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            pen.setDashPattern([1, 0])
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.save()
            painter.setOpacity(min(1.0, (p - 0.15) / 0.85))
            painter.drawPath(path)
            painter.restore()

        painter.setPen(QColor(c["onSurface"]))
        font = painter.font()
        font.setPixelSize(14)
        font.setWeight(400)
        painter.setFont(font)
        painter.drawText(QRectF(30, 0, self.width() - 34, self.height()),
                         int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                         self._text)


class BannerCard(QWidget):
    """Карточка контента: баннер с градиентом вниз, иконка, название, действие."""

    clicked = pyqtSignal(dict)
    action_clicked = pyqtSignal(dict)
    update_clicked = pyqtSignal(dict)

    def __init__(self, item: Dict[str, Any], theme: Theme, parent: Optional[QWidget] = None,
                 *, action: str = "download", update: bool = False):
        super().__init__(parent)
        self.item = item
        self._theme = theme
        self._action = action
        self._banner: Optional[QPixmap] = None
        self._icon: Optional[QPixmap] = None
        self.setObjectName("BannerCard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(184)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self.button = RippleButton("Скачать", self, theme=theme,
                                   variant="tonal", radius=18, icon_name="download")
        self.button.setFixedHeight(36)
        self.button.setIconSize(QSize(16, 16))
        self.button.clicked.connect(lambda: self.action_clicked.emit(self.item))
        self.button.move(16, 136)

        self.update_button = RippleButton("Обновить", self, theme=theme,
                                          variant="filled", radius=18, icon_name="refresh")
        self.update_button.setFixedHeight(36)
        self.update_button.clicked.connect(lambda: self.update_clicked.emit(self.item))
        self.update_button.move(112, 136)
        self.update_button.setVisible(update)

    def set_images(self, banner: Optional[QPixmap], icon: Optional[QPixmap]) -> None:
        self._banner = banner
        self._icon = icon
        self.update()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.button.set_theme(theme)
        self.update_button.set_theme(theme)
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.item)

    def paintEvent(self, event) -> None:  # noqa: N802
        c = self._theme.c
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(rect, 18, 18)
        painter.setClipPath(path)
        painter.fillPath(path, QColor(c["surfaceContainerLow"]))

        # баннер на всю карточку
        if self._banner is not None and not self._banner.isNull():
            scaled = self._banner.scaled(self.width(), self.height(),
                                         Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                         Qt.TransformationMode.SmoothTransformation)
            painter.drawPixmap(int((self.width() - scaled.width()) / 2),
                               int((self.height() - scaled.height()) / 2), scaled)
        else:
            grad = QLinearGradient(0, 0, self.width(), self.height())
            top = QColor(c["primary"])
            top.setAlphaF(0.55)
            bottom = QColor(c["tertiary"])
            bottom.setAlphaF(0.35)
            grad.setColorAt(0.0, top)
            grad.setColorAt(1.0, bottom)
            painter.fillRect(rect, grad)

        # затемнение под текстом, чтобы читалось на светлых баннерах
        scrim = QLinearGradient(0, 0, 0, self.height())
        dark = QColor(0, 0, 0)
        dark.setAlphaF(0.0)
        strong = QColor(0, 0, 0)
        strong.setAlphaF(0.62)
        scrim.setColorAt(0.0, dark)
        scrim.setColorAt(0.35, dark)
        scrim.setColorAt(1.0, strong)
        painter.fillRect(rect, scrim)

        # градиент на всю карточку: сверху видно, снизу — карточный фон (0% непрозрачности)
        fade = QLinearGradient(0, 0, 0, self.height())
        base = QColor(c["surfaceContainerLow"])
        clear = QColor(base)
        clear.setAlphaF(0.0)
        fade.setColorAt(0.0, clear)
        fade.setColorAt(0.70, clear)
        fade.setColorAt(1.0, base)
        painter.fillRect(rect, fade)

        # иконка
        icon_rect = QRectF(16, 62, 52, 52)
        painter.setBrush(QColor(c["surfaceContainerHighest"]))
        painter.setPen(QPen(QColor(c["outlineVariant"]), 1))
        painter.drawRoundedRect(icon_rect, 12, 12)
        painter.setClipPath(path)
        if self._icon is not None and not self._icon.isNull():
            painter.save()
            icon_path = QPainterPath()
            icon_path.addRoundedRect(icon_rect, 12, 12)
            painter.setClipPath(icon_path)
            scaled = self._icon.scaled(int(icon_rect.width()), int(icon_rect.height()),
                                       Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                       Qt.TransformationMode.SmoothTransformation)
            painter.drawPixmap(int(icon_rect.left()), int(icon_rect.top()), scaled)
            painter.restore()

        # тексты
        painter.setPen(QColor(c["onSurface"]))
        font = painter.font()
        font.setPixelSize(15)
        font.setWeight(600)
        painter.setFont(font)
        title = (self.item.get("title") or "")[:40]
        painter.drawText(QRectF(78, 74, self.width() - 200, 20),
                         int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), title)

        painter.setPen(QColor(c["onSurface"]))
        font.setPixelSize(12)
        font.setWeight(400)
        painter.setFont(font)
        desc = (self.item.get("description") or "")[:110]
        painter.drawText(QRectF(78, 95, self.width() - 100, 34),
                         int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop), desc)

        # счётчик скачиваний справа сверху
        downloads = int(self.item.get("downloads") or 0)
        if downloads:
            label = f"{downloads / 1000000:.1f}M" if downloads >= 1000000 else f"{downloads // 1000}K"
            painter.setPen(QColor(c["onSurfaceVariant"]))
            font.setPixelSize(11)
            painter.setFont(font)
            painter.drawText(QRectF(self.width() - 90, 74, 74, 18),
                             int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), label)


class DependencySheet(QWidget):
    """Плашка снизу: какие обязательные зависимости качать."""

    confirmed = pyqtSignal(list)

    def __init__(self, theme: Theme, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self.setObjectName("DepSheet")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        self.title = QLabel("Зависимости")
        self.title.setObjectName("SectionTitle")
        layout.addWidget(self.title)

        self.subtitle = QLabel("Отметьте, что установить вместе с модом")
        self.subtitle.setObjectName("Support")
        layout.addWidget(self.subtitle)

        self.rows: List[Checkbox] = []
        self._items: List[Dict[str, Any]] = []
        self.rows_box = QVBoxLayout()
        self.rows_box.setSpacing(2)
        layout.addLayout(self.rows_box)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.skip_button = RippleButton("Только мод", self, theme=theme, variant="text", radius=18)
        self.skip_button.clicked.connect(lambda: self.confirmed.emit([]))
        buttons.addWidget(self.skip_button)
        self.ok_button = RippleButton("Установить", self, theme=theme, variant="filled",
                                      radius=18, icon_name="download")
        self.ok_button.clicked.connect(self._confirm)
        buttons.addWidget(self.ok_button)
        layout.addLayout(buttons)

    def show_items(self, items: List[Dict[str, Any]]) -> None:
        for row in self.rows:
            row.setParent(None)
            row.deleteLater()
        self.rows = []
        self._items = items
        for item in items:
            box = Checkbox(self._theme, f"{item['title']}", checked=True)
            self.rows_box.addWidget(box)
            self.rows.append(box)
        self.subtitle.setText(
            f"Обязательных зависимостей: {len(items)}" if items
            else "Зависимостей нет")
        self.show()

    def _confirm(self) -> None:
        chosen = [item for item, box in zip(self._items, self.rows) if box.isChecked()]
        self.hide()
        self.confirmed.emit(chosen)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        for box in self.rows:
            box.set_theme(theme)
        self.skip_button.set_theme(theme)
        self.ok_button.set_theme(theme)
