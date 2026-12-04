"""Базовые M3-компоненты: ripple, кнопки, switch, прогресс, чипы, карточки."""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import (QEasingCurve, QPointF, QPropertyAnimation, QRect, QRectF, QSize,
                          Qt, QTimer, pyqtProperty, pyqtSignal)
from PyQt6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (QAbstractButton, QButtonGroup, QFrame, QHBoxLayout, QLabel,
                             QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from .icons import icon as svg_icon
from .m3color import rgb_to_hex
from .theme import SHAPE, Theme


class Ripple(QWidget):
    """Круговой ripple поверх виджета (без влияния на раскладку)."""

    def __init__(self, parent: QWidget, color_hex: str):
        super().__init__(parent)
        self._color = QColor(color_hex)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self._radius = 0.0
        self._center = QPointF()
        self._alpha = 0.0
        self._anim_r = QPropertyAnimation(self, b"radius", self)
        self._anim_a = QPropertyAnimation(self, b"alpha", self)
        self._anim_r.setDuration(260)
        self._anim_r.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.hide()

    def get_radius(self) -> float:
        return self._radius

    def set_radius(self, value: float) -> None:
        self._radius = value
        self.update()

    radius = pyqtProperty(float, fget=get_radius, fset=set_radius)

    def get_alpha(self) -> float:
        return self._alpha

    def set_alpha(self, value: float) -> None:
        self._alpha = value
        self.update()

    alpha = pyqtProperty(float, fget=get_alpha, fset=set_alpha)

    def paintEvent(self, event) -> None:  # noqa: N802
        if self._radius <= 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = QColor(self._color)
        color.setAlphaF(max(0.0, min(1.0, self._alpha)))
        painter.setBrush(color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(self._center, self._radius, self._radius)

    def start(self, pos: QPointF) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        self.setGeometry(parent.rect())
        self._center = pos
        radius = max((pos - QPointF(0, 0)).manhattanLength(), 1) * 1.2
        self._anim_r.stop()
        self._anim_r.setStartValue(0.0)
        self._anim_r.setEndValue(radius)
        self._anim_a.stop()
        self._anim_a.setStartValue(0.18)
        self._anim_a.setEndValue(0.0)
        self._anim_a.setDuration(520)
        self.show()
        self._anim_r.start()
        self._anim_a.start()
        QTimer.singleShot(600, self.hide)


class RippleButton(QPushButton):
    """Кнопка с ripple-эффектом и настраиваемой формой."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None,
                 *, theme: Optional[Theme] = None, variant: str = "filled",
                 radius: int = 20, icon_name: Optional[str] = None, ripple_color: Optional[str] = None):
        super().__init__(text, parent)
        self.variant = variant
        self._theme = theme
        self._icon_name = icon_name
        self._radius = radius
        self._ripple: Optional[Ripple] = None
        if ripple_color is None and theme:
            ripple_color = theme.c["primary"] if variant in ("text", "tonal") else theme.c["onPrimary"]
        if ripple_color:
            self._ripple = Ripple(self, ripple_color)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setIconSize(QSize(18, 18))
        self._apply(theme)

    def _apply(self, theme: Optional[Theme]) -> None:
        if theme is None:
            return
        c = theme.c
        palette = {
            "filled": (c["primary"], c["onPrimary"], c["onPrimary"], c["onPrimary"]),
            "tonal": (c["secondaryContainer"], c["onSecondaryContainer"],
                      c["onPrimaryContainer"], c["primaryContainer"]),
            "outlined": ("transparent", c["onSurface"], c["onSurface"], c["onPrimary"]),
            "text": ("transparent", c["primary"], c["primary"], c["primaryContainer"]),
            "danger": (c["errorContainer"], c["onErrorContainer"], c["onError"], c["errorContainer"]),
        }[self.variant]
        bg, fg, hover_fg, hover_bg = palette
        if self.variant == "outlined":
            border = f"1px solid {c['outline']}"
        else:
            border = "none"
        hover_bg = {
            "filled": c["primary"],
            "tonal": c["primaryContainer"],
            "outlined": c["surfaceContainerHighest"],
            "text": c["surfaceContainerHighest"],
            "danger": c["error"],
        }[self.variant]
        if self.variant in ("outlined", "text"):
            hover_fg = c["onSurface"] if self.variant == "outlined" else c["primary"]
        else:
            hover_fg = c["onPrimary"] if self.variant in ("filled",) else c["onSurface"]
        self.setStyleSheet(f"""
        QPushButton {{
            background: {bg};
            color: {fg};
            border: {border};
            border-radius: {self._radius}px;
            padding: 10px 22px;
            {theme.qfont_css('label-lg')}
        }}
        QPushButton:hover {{ background: {hover_bg}; color: {hover_fg}; }}
        QPushButton:pressed {{ background: {hover_bg}; }}
        QPushButton:disabled {{
            background: {c['onSurface'] + '1f' if False else 'rgba(128,128,128,0.12)'};
            color: rgba(128,128,128,0.6);
            border: none;
        }}
        """)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self._apply(theme)
        if self._icon_name:
            self.setIcon(svg_icon(self._icon_name, theme.c["onPrimary"] if self.variant == "filled" else theme.c["primary"], 18))

    def set_icon_name(self, name: str) -> None:
        self._icon_name = name
        if self._theme:
            color = self._theme.c["onPrimary"] if self.variant == "filled" else self._theme.c["primary"]
            self.setIcon(svg_icon(name, color, 18))

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._ripple is not None and event.button() == Qt.MouseButton.LeftButton:
            self._ripple.start(QPointF(event.position()))
        super().mousePressEvent(event)


class IconButton(QAbstractButton):
    """Квадратная icon-button с тональной заливкой и ripple."""

    def __init__(self, name: str, theme: Theme, parent: Optional[QWidget] = None,
                 *, size: int = 40, variant: str = "standard", checkable: bool = False):
        super().__init__(parent)
        self._name = name
        self._size = size
        self.variant = variant
        self.setCheckable(checkable)
        self.setFixedSize(size, size)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._ripple = Ripple(self, theme.c["primary"])
        self._theme = theme
        self._apply()
        self.toggled.connect(lambda _state: self._apply())

    def _apply(self) -> None:
        c = self._theme.c
        if self.variant == "filled":
            bg = c["primary"]
            self._fg = c["onPrimary"]
        elif self.variant == "tonal":
            bg = c["secondaryContainer"]
            self._fg = c["onSecondaryContainer"]
        else:
            bg = "transparent"
            self._fg = c["onSurfaceVariant"]
            if self.isChecked():
                bg = c["secondaryContainer"]
                self._fg = c["onSecondaryContainer"]
        self._bg = bg
        self.setIcon(svg_icon(self._name, self._fg, int(self._size * 0.55)))
        self.setIconSize(QSize(int(self._size * 0.55), int(self._size * 0.55)))

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self._apply()
        self.update()

    def set_icon_name(self, name: str) -> None:
        self._name = name
        self._apply()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self._bg != "transparent":
            painter.setBrush(QColor(self._bg))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(QRectF(0, 0, self.width(), self.height()),
                                    self._size / 2, self._size / 2)
        pad = (self._size - int(self._size * 0.55)) // 2
        # вписываем квадрат по меньшей стороне, чтобы иконка не съезжала
        side = min(self.width(), self.height()) - 2 * pad
        left = (self.width() - side) // 2
        top = (self.height() - side) // 2
        self.icon().paint(painter, QRect(left, top, side, side))

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._ripple.start(QPointF(event.position()))
        super().mousePressEvent(event)


class Switch(QAbstractButton):
    """Тумблер: серый трек с кружком выкл, фиолетовый с галочкой вкл."""

    def __init__(self, theme: Theme, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self.setCheckable(True)
        self.setFixedSize(56, 32)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._pos = 0.0
        self._anim = QPropertyAnimation(self, b"pos", self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)

    def _animate(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def get_pos(self) -> float:
        return self._pos

    def set_pos(self, value: float) -> None:
        self._pos = value
        self.update()

    pos = pyqtProperty(float, fget=get_pos, fset=set_pos)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        c = self._theme.c
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = 56, 32
        p = self._pos

        # трек выключен: светлый с серой обводкой; включён: акцентный
        off = QColor(c["surfaceContainerHighest"])
        on = QColor(c["primary"])
        track = _mix(off, on, p)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(0, 0, w, h), h / 2, h / 2)

        if p < 0.5:
            border = QColor(c["outline"])
            border.setAlphaF(1.0 - p * 2)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(border)
            painter.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), (h - 2) / 2, (h - 2) / 2)

        # белый кружок-ручка, растёт при включении
        thumb = 24 + 2 * p
        margin = 4
        x = margin + (w - thumb - margin * 2) * p
        y = (h - thumb) / 2
        painter.setPen(Qt.PenStyle.NoPen)
        if p < 0.5:
            handle = QColor(c["outline"])
            handle.setAlphaF(1.0)
            painter.setBrush(_mix(handle, QColor("#FFFFFF"), p * 2))
        else:
            painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(QRectF(x, y, thumb, thumb))

        # галочка внутри ручки при включении
        if p > 0.55:
            pen = QColor(c["primary"])
            pen.setAlphaF(min(1.0, (p - 0.55) / 0.45))
            path = QPainterPath()
            cx, cy = x + thumb / 2, y + thumb / 2
            path.moveTo(cx - 5, cy)
            path.lineTo(cx - 1.4, cy + 3.6)
            path.lineTo(cx + 5, cy - 3.2)
            pn = QPen(pen, 2.2, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pn)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)


def _mix(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(int(a.red() + (b.red() - a.red()) * t),
                  int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t))


class Slider(QWidget):
    """Кастомный слайдер: полоса с закруглением и бегунком."""

    valueChanged = pyqtSignal(int)

    def __init__(self, theme: Theme, minimum: int = 0, maximum: int = 100,
                 value: int = 0, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self._min = minimum
        self._max = max(maximum, minimum + 1)
        self._value = max(minimum, min(maximum, value))
        self._dragging = False
        self.setFixedHeight(28)
        self.setMinimumWidth(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def value(self) -> int:
        return self._value

    def setValue(self, value: int) -> None:  # noqa: N802
        value = max(self._min, min(self._max, int(value)))
        if value == self._value:
            return
        self._value = value
        self.valueChanged.emit(value)
        self.update()

    def setRange(self, minimum: int, maximum: int) -> None:  # noqa: N802
        self._min = minimum
        self._max = max(maximum, minimum + 1)
        self._value = max(minimum, min(self._max, self._value))
        self.update()

    def _ratio(self) -> float:
        return (self._value - self._min) / max(1, self._max - self._min)

    def _set_from_pos(self, x: float) -> None:
        r = max(0.0, min(1.0, x / max(1, self.width())))
        self.setValue(round(self._min + r * (self._max - self._min)))

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._set_from_pos(event.position().x())

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._dragging:
            self._set_from_pos(event.position().x())

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._dragging = False

    def paintEvent(self, event) -> None:  # noqa: N802
        c = self._theme.c
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        h = 10
        y = (self.height() - h) / 2
        radius = h / 2
        # фон-трек
        painter.setPen(Qt.PenStyle.NoPen)
        track = QColor(c["surfaceContainerHighest"])
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(0, y, self.width(), h), radius, radius)
        # заполненная часть
        fill = QColor(c["primary"])
        painter.setBrush(fill)
        fill_w = max(h, self.width() * self._ratio())
        painter.drawRoundedRect(QRectF(0, y, fill_w, h), radius, radius)
        # бегунок
        thumb = 18
        x = fill_w - thumb / 2
        x = max(0, min(self.width() - thumb, x))
        painter.setBrush(QColor(c["primary"]))
        painter.drawRoundedRect(QRectF(x, (self.height() - thumb) / 2, thumb, thumb),
                                thumb / 2, thumb / 2)
        border = QColor(c["surface"])
        pn = QPen(border, 2)
        painter.setPen(pn)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(x, (self.height() - thumb) / 2, thumb, thumb),
                                thumb / 2, thumb / 2)


class LinearProgress(QWidget):
    """M3 Linear progress (determinate + indeterminate)."""

    def __init__(self, theme: Theme, parent: Optional[QWidget] = None, height: int = 4):
        super().__init__(parent)
        self._theme = theme
        self._value = 0.0
        self._indeterminate = False
        self._phase = 0.0
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.setInterval(16)

    def _tick(self) -> None:
        self._phase = (self._phase + 0.012) % 1.0
        self.update()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def set_value(self, value: float) -> None:
        self._value = max(0.0, min(1.0, value))
        self.update()

    def set_indeterminate(self, on: bool) -> None:
        self._indeterminate = on
        if on:
            self._timer.start()
        else:
            self._timer.stop()
            self._phase = 0.0
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        c = self._theme.c
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        h = self.height()
        r = h / 2
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(c["onPrimary"]))
        track = QColor(c["onPrimary"])
        track.setAlphaF(0.20)
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(0, 0, self.width(), h), r, r)

        fill = QColor(c["onPrimary"])
        painter.setBrush(fill)
        if self._indeterminate:
            width = self.width() * 0.35
            x = (self.width() + width) * self._phase - width
            painter.drawRoundedRect(QRectF(x, 0, width, h), r, r)
        else:
            painter.drawRoundedRect(QRectF(0, 0, self.width() * self._value, h), r, r)


class Chip(QLabel):
    """Assist/status chip."""

    def __init__(self, text: str, theme: Theme, parent: Optional[QWidget] = None, accent: bool = False,
                 variant: str = "secondary"):
        super().__init__(text, parent)
        self.setObjectName("Chip")
        self.variant = variant
        self.setProperty("accent", accent)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.set_theme(theme)

    def set_theme(self, theme: Theme) -> None:
        c = theme.c
        accent = bool(self.property("accent"))
        if self.variant == "tertiary":
            bg, fg = c["tertiaryContainer"], c["onTertiaryContainer"]
        elif accent:
            bg, fg = c["secondaryContainer"], c["onSecondaryContainer"]
        else:
            bg, fg = "rgba(128,128,128,0.14)", c["onSurfaceVariant"]
        self.setStyleSheet(f"""
        QLabel {{
            color: {fg};
            background: {bg};
            border-radius: 8px;
            padding: 3px 9px;
            {theme.qfont_css('label')}
        }}
        """)


def divider(theme: Theme) -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background: {theme.c['outlineVariant']};")
    return line


def hline_spacer(height: int = 8) -> QWidget:
    widget = QWidget()
    widget.setFixedHeight(height)
    return widget
