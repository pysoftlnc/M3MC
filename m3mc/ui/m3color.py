"""Цветовая система Material 3: тональные палитры из seed-цвета.

Тона строятся в CIELCh(ab), как в MCU: фиксированная светлота L* и
хрома, урезанная при выходе за охват sRGB.
"""
from __future__ import annotations

import math
from typing import Dict, Tuple

RGB = Tuple[float, float, float]
LAB = Tuple[float, float, float]


# ---------- sRGB <-> линейное <-> XYZ ----------
def _srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _linear_to_srgb(c: float) -> float:
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1 / 2.4)) - 0.055


def hex_to_rgb(value: str) -> RGB:
    value = value.strip().lstrip("#")
    return (int(value[0:2], 16) / 255.0, int(value[2:4], 16) / 255.0, int(value[4:6], 16) / 255.0)


def rgb_to_hex(rgb: RGB) -> str:
    return "#%02X%02X%02X" % tuple(max(0, min(255, round(c * 255))) for c in rgb)


def rgb_to_xyz(rgb: RGB) -> RGB:
    r, g, b = (_srgb_to_linear(c) for c in rgb)
    x = r * 0.4124564 + g * 0.3575761 + b * 0.1804375
    y = r * 0.2126729 + g * 0.7151522 + b * 0.0721750
    z = r * 0.0193339 + g * 0.1191920 + b * 0.9503041
    return x / 0.3457 * 0.3457, y, z


def xyz_to_rgb(xyz: RGB) -> RGB:
    x, y, z = xyz
    r = x * 3.2404542 + y * -1.5371385 + z * -0.4985314
    g = x * -0.9692660 + y * 1.8760108 + z * 0.0415560
    b = x * 0.0556434 + y * -0.2040259 + z * 1.0572252
    return (_linear_to_srgb(r), _linear_to_srgb(g), _linear_to_srgb(b))


_WHITE: RGB = (0.95047, 1.0, 1.08883)


def xyz_to_lab(xyz: RGB) -> LAB:
    def f(t: float) -> float:
        return t ** (1 / 3) if t > 0.008856 else (7.787 * t + 16 / 116)

    fx, fy, fz = (f(xyz[i] / _WHITE[i]) for i in range(3))
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def lab_to_xyz(lab: LAB) -> RGB:
    lightness, a, b = lab
    fy = (lightness + 16) / 116
    fx = fy + a / 500
    fz = fy - b / 200

    def finv(t: float) -> float:
        return t ** 3 if t ** 3 > 0.008856 else (t - 16 / 116) / 7.787

    return (finv(fx) * _WHITE[0], finv(fy) * _WHITE[1], finv(fz) * _WHITE[2])


def lab_to_lch(lab: LAB) -> Tuple[float, float, float]:
    lightness, a, b = lab
    return lightness, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def lch_to_lab(lch: Tuple[float, float, float]) -> LAB:
    lightness, chroma, hue = lch
    rad = math.radians(hue)
    return lightness, chroma * math.cos(rad), chroma * math.sin(rad)


def seed_lch(seed_hex: str) -> Tuple[float, float, float]:
    """Оттенок и насыщенность seed: возвращает (L*, C, h)."""
    return lab_to_lch(xyz_to_lab(rgb_to_xyz(hex_to_rgb(seed_hex))))


def _in_gamut(rgb: RGB, eps: float = 0.0015) -> bool:
    return all(-eps <= c <= 1 + eps for c in rgb)


def tone(hue: float, chroma: float, lightness: float) -> str:
    """Цвет заданной светлоты L* на оттенке hue с максимально возможной хромой."""
    lo, hi = 0.0, max(chroma, 0.0)
    best = lch_to_lab((lightness, 0.0, hue))
    if _in_gamut(xyz_to_rgb(lab_to_xyz(best))):
        for _ in range(18):
            mid = (lo + hi) / 2
            candidate = lch_to_lab((lightness, mid, hue))
            if _in_gamut(xyz_to_rgb(lab_to_xyz(candidate))):
                best, lo = candidate, mid
            else:
                hi = mid
    rgb = xyz_to_rgb(lab_to_xyz(best))
    return rgb_to_hex(tuple(max(0.0, min(1.0, c)) for c in rgb))


class Scheme:
    """Пара светлая/тёмная схемы по одному seed-цвету."""

    def __init__(self, seed: str = "#6750A4"):
        l_, c_, h = seed_lch(seed)
        chroma = max(12.0, min(c_, 48.0))
        self.seed = seed
        self.hue = h
        self.error_hue = 25.0
        self._light = self._build(chroma, dark=False)
        self._dark = self._build(chroma, dark=True)

    def _build(self, chroma: float, dark: bool) -> Dict[str, str]:
        hue = self.hue
        n_hue = hue
        roles: Dict[str, str] = {}

        def pair(name: str, h: float, c: float, t: float, on_t: float, container: float, on_container: float) -> None:
            roles[name] = tone(h, c, t)
            roles["on" + name[0].upper() + name[1:]] = tone(h, c, on_t)
            roles[name + "Container"] = tone(h, c, container)
            roles["on" + name[0].upper() + name[1:] + "Container"] = tone(h, c, on_container)

        if dark:
            pair("primary", hue, chroma, 80, 20, 30, 90)
            pair("secondary", hue, chroma * 0.42, 80, 20, 30, 90)
            pair("tertiary", (hue + 60) % 360, chroma * 0.75, 80, 20, 30, 90)
            roles["error"] = tone(self.error_hue, 55, 80)
            roles["onError"] = tone(self.error_hue, 55, 20)
            roles["errorContainer"] = tone(self.error_hue, 55, 30)
            roles["onErrorContainer"] = tone(self.error_hue, 55, 90)
            roles["surface"] = tone(n_hue, 4, 6)
            roles["onSurface"] = tone(n_hue, 4, 90)
            roles["surfaceVariant"] = tone(n_hue, 8, 30)
            roles["onSurfaceVariant"] = tone(n_hue, 8, 80)
            roles["surfaceDim"] = tone(n_hue, 4, 6)
            roles["surfaceBright"] = tone(n_hue, 4, 24)
            roles["surfaceContainerLowest"] = tone(n_hue, 4, 4)
            roles["surfaceContainerLow"] = tone(n_hue, 4, 10)
            roles["surfaceContainer"] = tone(n_hue, 4, 12)
            roles["surfaceContainerHigh"] = tone(n_hue, 4, 17)
            roles["surfaceContainerHighest"] = tone(n_hue, 4, 22)
            roles["outline"] = tone(n_hue, 8, 60)
            roles["outlineVariant"] = tone(n_hue, 8, 30)
            roles["scrim"] = "#000000"
            roles["shadow"] = "#000000"
            roles["inverseSurface"] = tone(n_hue, 4, 90)
            roles["inverseOnSurface"] = tone(n_hue, 4, 20)
            roles["inversePrimary"] = tone(hue, chroma, 40)
            roles["surfaceTint"] = tone(hue, chroma, 80)
        else:
            pair("primary", hue, chroma, 40, 100, 90, 10)
            pair("secondary", hue, chroma * 0.42, 40, 100, 90, 10)
            pair("tertiary", (hue + 60) % 360, chroma * 0.75, 40, 100, 90, 10)
            roles["error"] = tone(self.error_hue, 55, 40)
            roles["onError"] = tone(self.error_hue, 55, 100)
            roles["errorContainer"] = tone(self.error_hue, 55, 90)
            roles["onErrorContainer"] = tone(self.error_hue, 55, 10)
            roles["surface"] = tone(n_hue, 4, 98)
            roles["onSurface"] = tone(n_hue, 4, 10)
            roles["surfaceVariant"] = tone(n_hue, 8, 90)
            roles["onSurfaceVariant"] = tone(n_hue, 8, 30)
            roles["surfaceDim"] = tone(n_hue, 4, 87)
            roles["surfaceBright"] = tone(n_hue, 4, 98)
            roles["surfaceContainerLowest"] = tone(n_hue, 4, 100)
            roles["surfaceContainerLow"] = tone(n_hue, 4, 96)
            roles["surfaceContainer"] = tone(n_hue, 4, 94)
            roles["surfaceContainerHigh"] = tone(n_hue, 4, 92)
            roles["surfaceContainerHighest"] = tone(n_hue, 4, 90)
            roles["outline"] = tone(n_hue, 8, 50)
            roles["outlineVariant"] = tone(n_hue, 8, 80)
            roles["scrim"] = "#000000"
            roles["shadow"] = "#000000"
            roles["inverseSurface"] = tone(n_hue, 4, 20)
            roles["inverseOnSurface"] = tone(n_hue, 4, 95)
            roles["inversePrimary"] = tone(hue, chroma, 80)
            roles["surfaceTint"] = tone(hue, chroma, 40)
        return roles

    def colors(self, dark: bool = True) -> Dict[str, str]:
        return dict(self._dark if dark else self._light)
