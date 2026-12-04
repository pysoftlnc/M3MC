"""Страница настроек: игрок, память, Java, тема, папка данных."""
from __future__ import annotations

import os
from typing import Callable, List, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                             QScrollArea, QSlider, QVBoxLayout, QWidget)

from ..config import Settings
from ..ui.theme import Theme
from ..ui.widgets import (Chip, IconButton, RippleButton, Slider, Switch,
                          divider)


SEEDS = [
    ("Claude", "#D97757"),
    ("Фиолетовый (по умолчанию)", "#6750A4"),
    ("Изумрудный", "#006A60"),
    ("Лазурный", "#00639B"),
    ("Янтарный", "#8B5000"),
    ("Розовый", "#8E4585"),
    ("Графит", "#4A5C5C"),
]


class SettingRow(QWidget):
    def __init__(self, title: str, subtitle: str, control: QWidget, theme: Theme,
                 parent: Optional[QWidget] = None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(16)

        texts = QVBoxLayout()
        texts.setSpacing(2)
        label = QLabel(title)
        label.setObjectName("RowTitle")
        label.setStyleSheet(f"background: transparent; color: {theme.c['onSurface']};")
        self.subtitle = QLabel(subtitle)
        self.subtitle.setObjectName("RowSubtitle")
        self.subtitle.setWordWrap(True)
        self.subtitle.setStyleSheet(f"background: transparent; color: {theme.c['onSurfaceVariant']};")
        texts.addWidget(label)
        texts.addWidget(self.subtitle)
        layout.addLayout(texts, 1)
        layout.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)


class SettingsPage(QWidget):
    theme_changed = pyqtSignal(bool, str)   # dark, seed
    player_changed = pyqtSignal(str)
    ram_changed = pyqtSignal(int)
    java_changed = pyqtSignal(str)
    workers_changed = pyqtSignal(int)
    blobs_changed = pyqtSignal(bool)
    root_changed = pyqtSignal(str)

    def __init__(self, theme: Theme, settings: Settings, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self.settings = settings
        self.setObjectName("Root")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 24, 32, 24)
        outer.setSpacing(16)

        header = QLabel("Настройки")
        header.setObjectName("PageHeader")
        outer.addWidget(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("Root")
        self.body_layout = QVBoxLayout(body)
        self.body_layout.setContentsMargins(0, 0, 8, 0)
        self.body_layout.setSpacing(16)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        # --- профиль ---
        self.body_layout.addWidget(self._section_title("Профиль игрока"))
        card = self._card()
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.setSpacing(0)

        self.name_edit = QLineEdit(settings.player)
        self.name_edit.setPlaceholderText("Ник")
        self.name_edit.setFixedWidth(240)
        self.name_edit.textChanged.connect(lambda text: self.player_changed.emit(text.strip() or "Steve"))
        card_layout.addWidget(SettingRow("Ник", "Используется для офлайн-запуска", self.name_edit, theme))

        card_layout.addWidget(divider(theme))

        self.mem_slider = Slider(theme, 512, 65536, int(settings.ram_mb))
        self.mem_slider.setFixedWidth(220)
        self.mem_edit = QLineEdit(str(int(settings.ram_mb)))
        self.mem_edit.setFixedWidth(84)
        self.mem_edit.setToolTip("Можно ввести вручную, МБ")
        self.mem_edit.editingFinished.connect(self._on_ram_text)
        self.mem_label = QLabel("МБ")
        self.mem_label.setObjectName("RowSubtitle")
        self.mem_label.setStyleSheet(f"color: {theme.c['onSurfaceVariant']}; background: transparent;")
        mem_box = QWidget()
        mem_layout = QHBoxLayout(mem_box)
        mem_layout.setContentsMargins(0, 0, 0, 0)
        mem_layout.setSpacing(8)
        mem_layout.addWidget(self.mem_slider)
        mem_layout.addWidget(self.mem_edit)
        mem_layout.addWidget(self.mem_label)
        self.mem_slider.valueChanged.connect(self._on_ram)
        card_layout.addWidget(SettingRow("Оперативная память",
                                         "Слайдер или ручной ввод, МБ", mem_box, theme))
        self.body_layout.addWidget(card)

        # --- тема ---
        self.body_layout.addWidget(self._section_title("Оформление"))
        theme_card = self._card()
        theme_layout = QVBoxLayout(theme_card)
        theme_layout.setContentsMargins(0, 0, 0, 0)
        theme_layout.setSpacing(0)

        self.seed_combo = QComboBox()
        for name, value in SEEDS:
            self.seed_combo.addItem(name, value)
        index = max(0, [value for _, value in SEEDS].index(settings.seed) if settings.seed in [v for _, v in SEEDS] else 0)
        self.seed_combo.setCurrentIndex(index)
        self.seed_combo.setFixedWidth(240)
        self.seed_combo.currentIndexChanged.connect(self._on_seed)
        theme_layout.addWidget(SettingRow("Цветовая схема", "Seed-цвет для динамической палитры M3",
                                          self.seed_combo, theme))
        theme_layout.addWidget(divider(theme))

        self.blob_switch = Switch(theme)
        self.blob_switch.setChecked(bool(settings.animate_blobs))
        self.blob_switch.toggled.connect(self.blobs_changed.emit)
        theme_layout.addWidget(SettingRow(
            "Движение фона", "Круги на главной плавно и случайно перемещаются",
            self.blob_switch, theme))
        self.body_layout.addWidget(theme_card)

        # --- java и папки ---
        self.body_layout.addWidget(self._section_title("Java и файлы"))
        java_card = self._card()
        java_layout = QVBoxLayout(java_card)
        java_layout.setContentsMargins(0, 0, 0, 0)
        java_layout.setSpacing(0)

        self.java_edit = QLineEdit(settings.java_path)
        self.java_edit.setPlaceholderText("Авто (поиск установленных JDK)")
        self.java_edit.setFixedWidth(300)
        self.java_edit.textChanged.connect(self.java_changed.emit)
        java_box = QWidget()
        java_box_layout = QHBoxLayout(java_box)
        java_box_layout.setContentsMargins(0, 0, 0, 0)
        java_box_layout.setSpacing(8)
        java_box_layout.addWidget(self.java_edit)
        browse_java = IconButton("folder", theme, size=36)
        browse_java.setToolTip("Выбрать java.exe")
        browse_java.clicked.connect(self._browse_java)
        java_box_layout.addWidget(browse_java)
        java_layout.addWidget(SettingRow("Путь к Java", "Пусто = автоматический подбор по версии",
                                         java_box, theme))
        java_layout.addWidget(divider(theme))

        self.root_edit = QLineEdit(settings.root)
        self.root_edit.setFixedWidth(300)
        root_box = QWidget()
        root_layout = QHBoxLayout(root_box)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(8)
        root_layout.addWidget(self.root_edit)
        browse_root = IconButton("folder", theme, size=36)
        browse_root.setToolTip("Выбрать папку данных")
        browse_root.clicked.connect(self._browse_root)
        root_layout.addWidget(browse_root)
        java_layout.addWidget(SettingRow("Папка данных", "Версии, библиотеки, ресурсы и миры",
                                         root_box, theme))
        java_layout.addWidget(divider(theme))

        self.workers_slider = Slider(theme, 1, 32, int(settings.workers))
        self.workers_slider.setFixedWidth(220)
        self.workers_label = QLabel(f"{int(settings.workers)} потоков")
        self.workers_label.setObjectName("RowSubtitle")
        self.workers_label.setFixedWidth(80)
        self.workers_label.setStyleSheet(f"color: {theme.c['onSurfaceVariant']}; background: transparent;")
        workers_box = QWidget()
        workers_layout = QHBoxLayout(workers_box)
        workers_layout.setContentsMargins(0, 0, 0, 0)
        workers_layout.setSpacing(8)
        workers_layout.addWidget(self.workers_slider)
        workers_layout.addWidget(self.workers_label)
        self.workers_slider.valueChanged.connect(self._on_workers)
        java_layout.addWidget(SettingRow(
            "Потоков загрузки",
            "Больше — быстрее, но 8–16 обычно уже упирается в канал",
            workers_box, theme))
        self.body_layout.addWidget(java_card)

        self.body_layout.addWidget(self._section_title("О лаунчере"))
        about_card = self._card()
        about_layout = QVBoxLayout(about_card)
        about_layout.setContentsMargins(0, 0, 0, 0)
        about_layout.setSpacing(0)

        version_label = QLabel("Open βeta 0.3")
        version_label.setObjectName("RowSubtitle")
        version_label.setStyleSheet(
            f"color: {theme.c['onSurfaceVariant']}; background: transparent;")
        about_layout.addWidget(SettingRow("Версия", "Текущая сборка лаунчера",
                                          version_label, theme))
        about_layout.addWidget(divider(theme))
        build_label = QLabel("18")
        build_label.setObjectName("RowSubtitle")
        build_label.setStyleSheet(
            f"color: {theme.c['onSurfaceVariant']}; background: transparent;")
        about_layout.addWidget(SettingRow("Билд", "Номер сборки",
                                          build_label, theme))
        self.body_layout.addWidget(about_card)

        self.body_layout.addStretch(1)

        save_row = QHBoxLayout()
        save_row.addStretch(1)
        self.save_button = RippleButton("Сохранить", self, theme=theme, variant="filled")
        self.save_button.setFixedHeight(44)
        self.save_button.clicked.connect(self._save)
        save_row.addWidget(self.save_button)
        outer.addLayout(save_row)

    # ---------- helpers ----------
    def _section_title(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("SectionTitle")
        return label

    def _card(self) -> QWidget:
        card = QWidget()
        card.setObjectName("Card")
        return card

    def _on_ram(self, value: int) -> None:
        if self.mem_edit.text().strip() != str(value):
            self.mem_edit.setText(str(value))
        self.ram_changed.emit(value)

    def _on_ram_text(self) -> None:
        text = "".join(ch for ch in self.mem_edit.text() if ch.isdigit())
        if not text:
            self.mem_edit.setText(str(self.mem_slider.value()))
            return
        value = max(512, min(131072, int(text)))
        self.mem_edit.setText(str(value))
        self.mem_slider.setValue(value)
        self.ram_changed.emit(value)

    def _on_workers(self, value: int) -> None:
        self.workers_label.setText(f"{value} потоков")
        self.workers_changed.emit(value)

    def _on_seed(self, index: int) -> None:
        seed = self.seed_combo.itemData(index)
        if seed:
            self.theme_changed.emit(True, seed)

    def _browse_java(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Выберите java.exe", "", "Java (*.exe java)")
        if path:
            self.java_edit.setText(path)
            self.java_changed.emit(path)

    def _browse_root(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Папка данных", self.root_edit.text())
        if path:
            self.root_edit.setText(path)

    def _save(self) -> None:
        self.settings.set("player", self.name_edit.text().strip() or "Steve")
        self.settings.set("ram_mb", int(self.mem_slider.value()))
        self.settings.set("seed", self.seed_combo.currentData())
        self.settings.set("dark", True)
        self.settings.set("java_path", self.java_edit.text().strip())
        self.settings.set("workers", int(self.workers_slider.value()))
        self.settings.set("animate_blobs", self.blob_switch.isChecked())
        self.root_changed.emit(self.root_edit.text().strip())
        self.save_button.setText("Сохранено")
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(1600, lambda: self.save_button.setText("Сохранить"))

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.workers_label.setStyleSheet(f"color: {theme.c['onSurfaceVariant']};")
        self.mem_label.setStyleSheet(f"color: {theme.c['onSurfaceVariant']};")
        self.save_button.set_theme(theme)
        self.blob_switch.set_theme(theme)
