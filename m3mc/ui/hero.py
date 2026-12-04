"""Hero-карточка: выбранная версия, прогресс и кнопка запуска."""
from __future__ import annotations

import os
import time
from typing import List, Optional, Tuple

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ..ui.theme import Theme
from ..ui.widgets import LinearProgress, RippleButton


class HeroCard(QWidget):
    """Крупная primary-container карточка с состоянием запуска."""

    play_clicked = pyqtSignal()
    stop_clicked = pyqtSignal()
    cancel_clicked = pyqtSignal()

    def __init__(self, theme: Theme, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self._speed_samples: List[Tuple[float, int]] = []
        self.setObjectName("Hero")
        self.setMinimumHeight(196)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(6)

        self.caption = QLabel("M3MC LAUNCHER")
        self.caption.setObjectName("LabelSmall")
        layout.addWidget(self.caption)

        self.title = QLabel("Выберите версию")
        self.title.setObjectName("HeroTitle")
        self.title.setWordWrap(True)
        layout.addWidget(self.title)

        self.subtitle = QLabel("Загрузка в несколько потоков")
        self.subtitle.setObjectName("HeroSub")
        layout.addWidget(self.subtitle)

        layout.addSpacing(6)
        self.progress = LinearProgress(theme, self, height=6)
        self.progress.hide()
        layout.addWidget(self.progress)

        self.status = QLabel("")
        self.status.setObjectName("HeroSub")
        self.status.hide()
        layout.addWidget(self.status)

        layout.addStretch(1)

        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        self.play_button = RippleButton("Играть", self, theme=theme, variant="filled",
                                        radius=20, icon_name="play")
        self.play_button.setMinimumWidth(150)
        self.play_button.setFixedHeight(44)
        self.play_button.clicked.connect(self._on_click)
        bottom.addWidget(self.play_button)

        self.cancel_button = RippleButton("Отменить", self, theme=theme, variant="tonal",
                                          radius=20, icon_name="close")
        self.cancel_button.setFixedHeight(44)
        self.cancel_button.clicked.connect(self.cancel_clicked.emit)
        self.cancel_button.hide()
        bottom.addWidget(self.cancel_button)
        self.percent = QLabel("")
        self.percent.setObjectName("HeroPercent")
        bottom.addWidget(self.percent)
        bottom.addStretch(1)
        layout.addLayout(bottom)
        self._running = False

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.play_button.set_theme(theme)
        self.cancel_button.set_theme(theme)
        self.progress.set_theme(theme)
        self.update()

    def set_version(self, version_id: Optional[str]) -> None:
        self.title.setText(version_id or "Выберите версию")
        if version_id:
            self.subtitle.setText(f"Ванильный клиент Minecraft {version_id}")
        self.play_button.setEnabled(bool(version_id))

    def set_downloading(self, downloading: bool) -> None:
        """Во время загрузки главная кнопка прячется, вместо неё — «Отменить»."""
        self.play_button.setVisible(not downloading)
        self.cancel_button.setVisible(downloading)
        if not downloading:
            # после отмены/ошибки кнопка должна быть активной и видимой
            self.play_button.setEnabled(True)

    def set_busy(self, busy: bool, label: str = "") -> None:
        self.progress.setVisible(busy)
        self.status.setVisible(busy)
        if busy:
            self.progress.set_indeterminate(True)
            self.status.setText(label or "Подготовка...")
            self.percent.setText("")
        self.play_button.setEnabled(not busy)

    def set_progress(self, done: int, total: int, label: str) -> None:
        self.progress.set_indeterminate(False)
        ratio = min(1.0, done / total) if total else 0.0
        self.progress.set_value(ratio)
        self.percent.setText(f"{int(ratio * 100)}%")
        speed = self._speed(done)
        self.status.setText(f"{label} · {speed}" if speed else label)

    def _speed(self, done: int) -> str:
        """Скорость по скользящему окну — чтобы цифра не дёргалась."""
        now = time.monotonic()
        self._speed_samples.append((now, done))
        window = [s for s in self._speed_samples if now - s[0] <= 3.0]
        self._speed_samples = window[-40:]
        if len(window) < 2:
            return ""
        first_time, first_done = window[0]
        elapsed = now - first_time
        if elapsed <= 0.2:
            return ""
        rate = (done - first_done) / elapsed
        if rate <= 0:
            return ""
        if rate >= 1024 * 1024:
            return f"{rate / 1048576:.1f} МиБ/с"
        return f"{rate / 1024:.0f} КиБ/с"

    def set_running(self, running: bool, version_id: str = "") -> None:
        self._running = running
        self.set_downloading(False)
        if running:
            self.play_button.setText("Остановить")
            self.play_button.set_icon_name("close")
            self.status.setText(f"Запущено: {version_id}")
            self.status.show()
            self.progress.hide()
        else:
            self.play_button.setText("Играть")
            self.play_button.set_icon_name("play")
            self.status.hide()
            self.percent.setText("")

    def _on_click(self) -> None:
        if self._running:
            self.stop_clicked.emit()
        else:
            self.play_clicked.emit()

    def paintEvent(self, event) -> None:  # noqa: N802
        c = self._theme.c
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(rect, 28, 28)
        painter.setClipPath(path)
        painter.fillPath(path, QColor(c["primaryContainer"]))

        # декоративный градиентный круг справа
        glow = QColor(c["primary"])
        glow.setAlphaF(0.35)
        painter.setBrush(glow)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QRectF(self.width() - 150, -70, 260, 260))
        softer = QColor(c["tertiary"])
        softer.setAlphaF(0.22)
        painter.setBrush(softer)
        painter.drawEllipse(QRectF(self.width() - 260, 60, 180, 180))
