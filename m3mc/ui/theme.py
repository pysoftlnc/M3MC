"""Тема Material 3: токены color/typography/shape/state, QSS собирается из токенов."""
from __future__ import annotations

from typing import Dict

from PyQt6.QtGui import QColor, QFont, QFontDatabase

from .m3color import Scheme, rgb_to_hex

FONT_STACK = ["Inter", "Segoe UI Variable Display", "Segoe UI", "Roboto", "Noto Sans", "Arial"]

# Шкала M3 (size, weight, letter-spacing px, line-height)
TYPE_SCALE = {
    "display": (45, 400, 0, 52),
    "headline": (32, 400, 0, 40),
    "title-lg": (22, 400, 0, 28),
    "title": (16, 500, 0.15, 24),
    "label-lg": (14, 500, 0.1, 20),
    "label": (12, 500, 0.5, 16),
    "body-lg": (16, 400, 0.5, 24),
    "body": (14, 400, 0.25, 20),
}

CLAUDE_SEED = "#D97757"

# Точные цвета темы Claude (светлая)
CLAUDE_LIGHT = {
    "primary": "#D97757",
    "onPrimary": "#FFFFFF",
    "primaryContainer": "#F3DDD2",
    "onPrimaryContainer": "#5C2E1E",
    "secondary": "#C15F3C",
    "onSecondary": "#FFFFFF",
    "secondaryContainer": "#F0EEE6",
    "onSecondaryContainer": "#3D3733",
    "tertiary": "#8B6B4F",
    "onTertiary": "#FFFFFF",
    "tertiaryContainer": "#EFE6DC",
    "onTertiaryContainer": "#3A2E24",
    "surface": "#FAF9F5",
    "onSurface": "#2B2622",
    "surfaceVariant": "#E8E6DC",
    "onSurfaceVariant": "#B0AEA5",
    "surfaceContainerLowest": "#FFFFFF",
    "surfaceContainerLow": "#F0EEE6",
    "surfaceContainer": "#F4F2EA",
    "surfaceContainerHigh": "#EEECE3",
    "surfaceContainerHighest": "#E9E7DE",
    "outline": "#B0AEA5",
    "outlineVariant": "#E8E6DC",
}

# Тёмная версия той же палитры
CLAUDE_DARK = {
    "primary": "#E08B6D",
    "onPrimary": "#2A1A12",
    "primaryContainer": "#5C2E1E",
    "onPrimaryContainer": "#F3DDD2",
    "secondary": "#D97757",
    "onSecondary": "#2A1A12",
    "secondaryContainer": "#3A3430",
    "onSecondaryContainer": "#E8E6DC",
    "tertiary": "#C9A98B",
    "onTertiary": "#2A2018",
    "tertiaryContainer": "#4A3D30",
    "onTertiaryContainer": "#EFE6DC",
    "surface": "#1E1B18",
    "onSurface": "#F0EEE6",
    "surfaceVariant": "#3A3430",
    "onSurfaceVariant": "#B0AEA5",
    "surfaceContainerLowest": "#141210",
    "surfaceContainerLow": "#26221E",
    "surfaceContainer": "#2A2622",
    "surfaceContainerHigh": "#33302B",
    "surfaceContainerHighest": "#3A3430",
    "outline": "#8A857C",
    "outlineVariant": "#3A3430",
}

SHAPE = {"none": 0, "xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 28, "full": 999}


def _rgb(hex_: str, alpha: float = 1.0) -> str:
    r, g, b = (int(hex_[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{alpha:g})"


class Theme:
    """Набор токенов текущей схемы + генерация QSS."""

    def __init__(self, seed: str = "#6750A4", dark: bool = True):
        dark = True  # лаунчер только тёмный
        self.scheme = Scheme(seed)
        self.seed = seed
        self.dark = dark
        self.c: Dict[str, str] = dict(self.scheme.colors(dark))
        if seed.upper() == CLAUDE_SEED:
            # точная палитра Claude вместо сгенерированной
            self.c.update(CLAUDE_DARK if dark else CLAUDE_LIGHT)
            for key in ("error", "onError", "inverseSurface", "inverseOnSurface",
                        "scrim", "shadow", "surfaceTint"):
                self.c.setdefault(key, self.scheme.colors(dark).get(key, "#000000"))
        self.font_family = self._resolve_font()

    @staticmethod
    def _resolve_font() -> str:
        families = set(QFontDatabase.families())
        for name in FONT_STACK:
            if name in families:
                return name
        return "Arial"

    # ---------- типографика ----------
    def font(self, role: str = "body") -> QFont:
        size, weight, spacing, _ = TYPE_SCALE[role]
        font = QFont(self.font_family)
        font.setPixelSize(size)
        font.setWeight(QFont.Weight(weight))
        if spacing:
            font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
        return font

    def qfont_css(self, role: str) -> str:
        size, weight, spacing, _ = TYPE_SCALE[role]
        return (f"font-family:'{self.font_family}';font-size:{size}px;"
                f"font-weight:{weight};letter-spacing:{spacing}px;")

    def set_seed(self, seed: str) -> None:
        self.seed = seed
        self.scheme = Scheme(seed)
        self.c = self.scheme.colors(self.dark)

    def set_dark(self, dark: bool) -> None:
        self.dark = dark
        self.c = self.scheme.colors(dark)

    # ---------- QSS ----------
    def qss(self) -> str:
        c = self.c
        return f"""
QWidget {{
    {self.qfont_css('body')}
    color: {c['onSurface']};
    background: transparent;
}}
QMainWindow, #Root {{
    background: {c['surface']};
}}
#TitleBar {{
    background: {c["surfaceContainerLow"]};
}}
QLabel#TitleBarLogo {{
    background: {c["primaryContainer"]};
    color: {c["onPrimaryContainer"]};
    border-radius: 7px;
    font-size: 13px;
    font-weight: 700;
}}
QLabel#TitleBarText {{
    {self.qfont_css("label")}
    color: {c["onSurfaceVariant"]};
    background: transparent;
}}
QPushButton#TitleBtn_min, QPushButton#TitleBtn_max {{
    background: transparent;
    border: none;
    border-radius: 8px;
    image: none;
}}
QPushButton#TitleBtn_min:hover, QPushButton#TitleBtn_max:hover {{
    background: {_rgb(c["onSurface"], 0.08)};
}}
QPushButton#TitleBtn_close {{
    background: transparent;
    border: none;
    border-radius: 8px;
    image: none;
}}
QPushButton#TitleBtn_close:hover {{
    background: #E5484D;
}}
#NavRail {{
    background: {c['surfaceContainerLow']};
    border: none;
}}
#NavRail QToolButton {{
    background: transparent;
    border: none;
    border-radius: 16px;
    padding: 0px;
    color: {c['onSurfaceVariant']};
}}
#NavRail QToolButton:hover {{
    background: {_rgb(c['onSurface'], 0.08)};
}}
#NavRail QToolButton:checked {{
    background: {c['secondaryContainer']};
    color: {c['onSecondaryContainer']};
}}
#RailFab {{
    background: {c['primaryContainer']};
    color: {c['onPrimaryContainer']};
    border-radius: 16px;
    border: none;
}}
#RailFab:hover {{
    background: {c['primary']};
    color: {c['onPrimary']};
}}
#PageHeader {{
    {self.qfont_css('headline')}
    color: {c['onSurface']};
}}
#SectionTitle {{
    {self.qfont_css('title')}
    color: {c['onSurface']};
}}
#Support, #Caption {{
    {self.qfont_css('body')}
    color: {c['onSurfaceVariant']};
}}
#LabelSmall {{
    {self.qfont_css('label')}
    color: {c['onSurfaceVariant']};
}}
QScrollArea {{
    border: none;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 4px 2px 4px 0px;
}}
QScrollBar::handle:vertical {{
    background: {_rgb(c['onSurfaceVariant'], 0.5)};
    border-radius: 4px;
    min-height: 36px;
}}
QScrollBar::handle:vertical:hover {{
    background: {_rgb(c['onSurfaceVariant'], 0.8)};
}}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    background: none;
    height: 0px;
}}
#VersionRow {{
    background: transparent;
    border: none;
    border-radius: {SHAPE['md']}px;
}}
#VersionRow:hover {{
    background: {_rgb(c['onSurface'], 0.06)};
}}
#VersionRow[selected="true"] {{
    background: {c['secondaryContainer']};
}}
QLabel#RowTitle {{
    {self.qfont_css('title')}
    color: {c['onSurface']};
    background: transparent;
}}
QLabel#RowTitle[selected="true"] {{
    color: {c['onSecondaryContainer']};
}}
QLabel#RowSubtitle {{
    {self.qfont_css('body')}
    color: {c['onSurfaceVariant']};
    background: transparent;
}}
QLabel#RowSubtitle[selected="true"] {{
    color: {c['onSecondaryContainer']};
}}
#Chip {{
    {self.qfont_css('label')}
    color: {c['onSurfaceVariant']};
    background: {_rgb(c['onSurfaceVariant'], 0.10)};
    border-radius: {SHAPE['sm']}px;
    padding: 2px 8px;
}}
#Chip[accent="true"] {{
    color: {c['onTertiaryContainer']};
    background: {c['tertiaryContainer']};
}}
#Card {{
    background: {c['surfaceContainerLow']};
    border-radius: {SHAPE['lg']}px;
    border: 1px solid {_rgb(c['outlineVariant'], 0.6)};
}}
#Hero {{
    background: {c['primaryContainer']};
    border-radius: {SHAPE['xl']}px;
}}
#HeroTitle {{
    {self.qfont_css('display')}
    color: {c['onPrimaryContainer']};
}}
#HeroSub {{
    {self.qfont_css('body-lg')}
    color: {c['onPrimaryContainer']};
}}
#HeroPercent {{
    {self.qfont_css('headline')}
    color: {c['onPrimaryContainer']};
}}
#ProgressTrack {{
    background: {_rgb(c['onPrimaryContainer'], 0.16)};
    border-radius: 3px;
}}
#ProgressFill {{
    background: {c['onPrimaryContainer']};
    border-radius: 3px;
}}
QLineEdit {{
    {self.qfont_css('body-lg')}
    background: {c['surfaceContainerHighest']};
    color: {c['onSurface']};
    border: none;
    border-bottom: 2px solid {_rgb(c['onSurfaceVariant'], 0.55)};
    border-radius: {SHAPE['xs']}px {SHAPE['xs']}px 0px 0px;
    padding: 14px 16px;
    selection-background-color: {c['primary']};
    selection-color: {c['onPrimary']};
}}
QLineEdit:focus {{
    border-bottom: 2px solid {c['primary']};
    background: {c['surfaceContainerHigh']};
}}
QLineEdit::placeholder {{
    color: {c['onSurfaceVariant']};
}}
QComboBox {{
    {self.qfont_css('body-lg')}
    background: {c['surfaceContainerHighest']};
    color: {c['onSurface']};
    border: 1px solid {c['outlineVariant']};
    border-radius: {SHAPE['sm']}px;
    padding: 10px 14px;
    min-height: 22px;
}}
QComboBox:hover {{
    border: 1px solid {c['outline']};
}}
QComboBox::drop-down {{
    border: none;
    width: 28px;
}}
QComboBox QAbstractItemView {{
    background: {c['surfaceContainerHigh']};
    color: {c['onSurface']};
    border: 1px solid {c['outlineVariant']};
    border-radius: {SHAPE['sm']}px;
    padding: 6px;
    outline: none;
    selection-background-color: {c['secondaryContainer']};
    selection-color: {c['onSecondaryContainer']};
}}
QComboBox QAbstractItemView::item {{
    min-height: 30px;
    border-radius: {SHAPE['xs']}px;
    padding-left: 6px;
}}
QCheckBox, QRadioButton {{
    {self.qfont_css('body')}
    color: {c['onSurface']};
    spacing: 10px;
}}
QCheckBox::indicator {{
    width: 18px; height: 18px;
    border-radius: {SHAPE['xs']}px;
    border: 2px solid {c['onSurfaceVariant']};
    background: transparent;
}}
QCheckBox::indicator:checked {{
    background: {c['primary']};
    border: 2px solid {c['primary']};
}}
QSlider::groove:horizontal {{
    height: 4px;
    background: {c['surfaceVariant']};
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {c['primary']};
    border-radius: 2px;
    height: 4px;
}}
QSlider::handle:horizontal {{
    background: {c['primary']};
    width: 18px; height: 18px;
    margin: -7px 0;
    border-radius: 9px;
}}
QSlider::handle:horizontal:hover {{
    background: {c['primary']};
}}
QToolTip {{
    background: {c['inverseSurface']};
    color: {c['inverseOnSurface']};
    border: none;
    border-radius: {SHAPE['xs']}px;
    padding: 8px;
}}
#ListScroll {{
    background: transparent;
}}
QPlainTextEdit, QTextEdit#Log {{
    background: {c['surfaceContainerLowest']};
    color: {c['onSurfaceVariant']};
    border: 1px solid {_rgb(c['outlineVariant'], 0.5)};
    border-radius: {SHAPE['sm']}px;
    font-family: 'Cascadia Mono', 'Consolas', 'JetBrains Mono', monospace;
    font-size: 12px;
    padding: 8px;
    selection-background-color: {c['primary']};
}}
QMenu {{
    background: {c['surfaceContainerHigh']};
    color: {c['onSurface']};
    border: 1px solid {c['outlineVariant']};
    border-radius: {SHAPE['sm']}px;
    padding: 6px;
}}
QMenu::item {{
    padding: 8px 20px;
    border-radius: {SHAPE['xs']}px;
}}
QMenu::item:selected {{
    background: {c['secondaryContainer']};
    color: {c['onSecondaryContainer']};
}}
QTabWidget::pane {{
    border: none;
}}
QTabBar::tab {{
    background: transparent;
    color: {c['onSurfaceVariant']};
    padding: 8px 18px;
    margin-right: 6px;
    border-radius: {SHAPE['md']}px;
    {self.qfont_css('label')}
}}
QTabBar::tab:hover {{
    background: {_rgb(c['onSurface'], 0.06)};
}}
QTabBar::tab:selected {{
    background: {c['secondaryContainer']};
    color: {c['onSecondaryContainer']};
}}
#InstanceTile {{
    background: {c["surfaceContainerLow"]};
    border: 1px solid {_rgb(c["outlineVariant"], 0.4)};
    border-radius: {SHAPE["lg"]}px;
}}
#InstanceTile:hover {{
    background: {c["surfaceContainerHigh"]};
    border: 1px solid {_rgb(c["primary"], 0.7)};
}}
QPushButton#InstancePlay {{
    background: {c["primary"]};
    color: {c["onPrimary"]};
    border: none;
    border-radius: 16px;
    padding: 4px 14px;
    {self.qfont_css("label")}
}}
QPushButton#InstancePlay:hover {{
    background: {c["primary"]};
}}
QPushButton#InstanceAdd {{
    background: {c["secondaryContainer"]};
    color: {c["onSecondaryContainer"]};
    border: 1px dashed {_rgb(c["outline"], 0.8)};
    border-radius: {SHAPE["lg"]}px;
    {self.qfont_css("title")}
}}
QPushButton#InstanceAdd:hover {{
    background: {c["secondaryContainer"]};
    border: 1px solid {c["primary"]};
}}
QListWidget#ScreenshotList {{
    background: {c['surfaceContainerLow']};
    color: {c['onSurface']};
    border: 1px solid {_rgb(c['outlineVariant'], 0.5)};
    border-radius: {SHAPE['sm']}px;
    padding: 6px;
}}
QListWidget#ScreenshotList::item {{
    padding: 8px 10px;
    border-radius: {SHAPE['xs']}px;
}}
QListWidget#ScreenshotList::item:selected {{
    background: {c['secondaryContainer']};
    color: {c['onSecondaryContainer']};
}}
QLabel#ScreenshotPreview {{
    background: {c['surfaceContainerLowest']};
    color: {c['onSurfaceVariant']};
    border: 1px solid {_rgb(c['outlineVariant'], 0.5)};
    border-radius: {SHAPE['md']}px;
}}
"""

    def make_logo(self, size: int = 128):
        """Иконка приложения: скруглённая плитка с пятнами и буквой M.

        Рисуется из кода в цветах текущей темы, поэтому меняется вместе с ней.
        """
        from PyQt6.QtCore import QRectF, Qt
        from PyQt6.QtGui import QColor, QFont, QPainter, QPixmap

        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        radius = size * 0.18
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.c["primaryContainer"]))
        p.drawRoundedRect(QRectF(0, 0, size, size), radius, radius)
        blob = QColor(self.c["primary"])
        blob.setAlphaF(0.35)
        p.setBrush(blob)
        p.drawEllipse(QRectF(size * 0.18, size * 0.05, size * 0.62, size * 0.62))
        blob2 = QColor(self.c["secondary"])
        blob2.setAlphaF(0.30)
        p.setBrush(blob2)
        p.drawEllipse(QRectF(size * 0.05, size * 0.5, size * 0.5, size * 0.5))
        font = QFont(self.font_family)
        font.setPixelSize(int(size * 0.6))
        font.setWeight(QFont.Weight.Bold)
        p.setFont(font)
        p.setPen(QColor(self.c["onPrimaryContainer"]))
        p.drawText(QRectF(0, 0, size, size), int(Qt.AlignmentFlag.AlignCenter), "M")
        p.end()
        return pm

    def make_logo_from_svg(self, svg_path: str, size: int = 128):
        """Совместимость: рисование из готового SVG в цветах темы недоступно,
        поэтому возвращаем сгенерированную иконку."""
        return self.make_logo(size)

    def save_logo(self, path: str, size: int = 128) -> None:
        self.make_logo(size).save(path, "PNG")
