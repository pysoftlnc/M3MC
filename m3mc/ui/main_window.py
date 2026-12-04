"""Главное окно: navigation rail, страницы, запуск игры и логи."""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import (QEasingCurve, QObject, QPoint, QPropertyAnimation,
                          QSize, Qt, QTimer, pyqtProperty, pyqtSignal)
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QHBoxLayout, QLabel,
                             QMainWindow, QPushButton, QStackedWidget, QVBoxLayout,
                             QWidget)

from ..config import Settings
from ..core import download as dl
from ..core import instances
from ..core.installer import list_installed
from ..service import LaunchError, LaunchService
from .home_page import Dropdown, HomePage
from .icons import icon as svg_icon
from .instance_dialog import CreateInstanceDialog
from .instances_page import InstancesPage
from .logs_page import LogsPage
from .modpacks_page import ModpacksPage
from .content_page import ContentPage
from .screenshots import ScreenshotsPage
from .settings_page import SettingsPage
from .theme import Theme
from .version_page import VersionList
from .widgets import IconButton


class Signals(QObject):
    """Единая шина фоновых событий (эмитится только из GUI-потока через QTimer)."""

    progress = pyqtSignal(int, int, str)
    log = pyqtSignal(str)
    installed = pyqtSignal(dict)
    failed = pyqtSignal(str)
    game_exit = pyqtSignal(int)


class TitleButton(QPushButton):
    """Кнопка шапки с плавной анимацией наведения и нажатия."""

    def __init__(self, name: str, theme, close: bool = False,
                 parent=None):
        super().__init__(parent)
        self._name = name
        self._theme = theme
        self._close = close
        self._hover = 0.0
        self._press = 0.0
        self._state = 0.0  # -1 pressed, 0 none, 1 hover
        self.setObjectName(f"TitleBtn_{name}")
        self.setFixedSize(38, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setIcon(svg_icon(name, theme.c["onSurfaceVariant"], 16))
        self._anim = QPropertyAnimation(self, b"state", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def get_state(self) -> float:
        return self._state

    def set_state(self, value: float) -> None:
        self._state = value
        self.update()

    state = pyqtProperty(float, fget=get_state, fset=set_state)

    def _animate_to(self, target: float) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._state)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._animate_to(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._animate_to(0.0)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._animate_to(-1.0)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        super().mouseReleaseEvent(event)
        self._animate_to(1.0 if self.underMouse() else 0.0)

    def paintEvent(self, event) -> None:  # noqa: N802
        from PyQt6.QtGui import QColor, QPainter
        from PyQt6.QtCore import QRectF
        c = self._theme.c
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        level = self._state
        if level < 0:
            alpha = 0.18
            color = "#E5484D" if self._close else c["onSurface"]
        else:
            alpha = 0.10 * level
            color = "#E5484D" if self._close else c["onSurface"]
        if alpha > 0:
            bg = QColor(color)
            bg.setAlphaF(min(0.9, alpha))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 8, 8)
        # иконка
        size = 16
        box = QRectF((self.width() - size) / 2, (self.height() - size) / 2, size, size)
        self.icon().paint(painter, box.toRect())

    def set_theme(self, theme) -> None:
        self._theme = theme
        color = "#E5484D" if (self._close and self._state < 0) else theme.c["onSurfaceVariant"]
        self.setIcon(svg_icon(self._name, color, 16))
        self.update()


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.theme = Theme(settings.seed, bool(settings.dark))
        self.signals = Signals()
        self.service = LaunchService(settings.root, log=self._queue_log,
                                     workers=int(settings.workers))
        self.game = None
        self._cancelled = False
        self._pending: List[str] = []
        self._launching = False
        self._selected_version: Optional[str] = None
        self._selected_instance: Optional[str] = None
        self._manifest: Dict[str, Dict[str, Any]] = {}

        self.setWindowTitle("M3MC — Minecraft Launcher")
        self._apply_window_icon()
        self.resize(1180, 760)
        self.setMinimumSize(940, 620)
        # своя шапка вместо системной
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self._drag_offset = None

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.titlebar = self._build_titlebar()
        root_layout.addWidget(self.titlebar)

        body = QWidget()
        layout = QHBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        root_layout.addWidget(body, 1)

        self.rail = self._build_rail()
        layout.addWidget(self.rail)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)

        self.version_list = VersionList(self.theme, settings.root)
        self.settings_page = SettingsPage(self.theme, settings)
        self.logs_page = LogsPage(self.theme)
        self.home_page = HomePage(self.theme)
        self.mods_page = ContentPage(self.theme, "mod")
        self.packs_page = ContentPage(self.theme, "resourcepack")
        self.modpacks_page = ModpacksPage(self.theme, settings.root)
        self.screenshots_page = ScreenshotsPage(self.theme)
        self.instances_page = InstancesPage(self.theme, settings.root)
        self.live_window = None
        self._live_log: List[str] = []

        self.stack.addWidget(self.home_page)      # 0
        self.stack.addWidget(self.instances_page)  # 1: новая вкладка под главной
        self.stack.addWidget(self.logs_page)       # 2
        self.stack.addWidget(self.modpacks_page)   # 3
        self.stack.addWidget(self.mods_page)       # 4 (не в рейле)
        self.stack.addWidget(self.packs_page)      # 5 (не в рейле)
        self.stack.addWidget(self.screenshots_page)  # 6
        self.stack.addWidget(self.settings_page)   # 7

        self._connect()
        self._apply_theme()
        self.home_page.set_drift_enabled(bool(settings.animate_blobs))
        self.version_list.request_manifest()
        self._log("M3MC запущен. Папка данных: " + settings.root)
        self._log("Установленные версии: " + (", ".join(list_installed(settings.root)) or "нет"))

    # ---------- построение UI ----------
    def _load_rail_logo(self) -> None:
        import os
        import sys
        from PyQt6.QtGui import QPixmap
        base = getattr(sys, "_MEIPASS",
                       os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        for name in ("icon_128.png", "icon_256.png"):
            path = os.path.join(base, name)
            if os.path.isfile(path):
                self.logo_label.setPixmap(QPixmap(path))
                return

    def _apply_window_icon(self) -> None:
        """Иконка окна рисуется из текущей темы — меняется вместе с цветами."""
        from PyQt6.QtGui import QIcon
        self.setWindowIcon(QIcon(self.theme.make_logo(128)))

    def _build_titlebar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("TitleBar")
        bar.setFixedHeight(40)
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        row = QHBoxLayout(bar)
        row.setContentsMargins(14, 0, 8, 0)
        row.setSpacing(8)

        title = QLabel("M3MC — Minecraft Launcher")
        title.setObjectName("TitleBarText")
        row.addWidget(title)
        row.addStretch(1)

        for name, tip, handler in (
            ("min", "Свернуть", self.showMinimized),
            ("max", "Развернуть", self._toggle_maximize),
            ("close", "Закрыть", self.close),
        ):
            button = TitleButton(name, self.theme, close=(name == "close"))
            button.setToolTip(tip)
            button.clicked.connect(handler)
            row.addWidget(button)
            if not hasattr(self, "_title_buttons"):
                self._title_buttons = []
            self._title_buttons.append(button)

        bar.mousePressEvent = self._titlebar_press
        bar.mouseMoveEvent = self._titlebar_move
        bar.mouseReleaseEvent = self._titlebar_release
        bar.mouseDoubleClickEvent = lambda e: self._toggle_maximize()
        return bar

    def _titlebar_press(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = (event.globalPosition().toPoint()
                                 - self.frameGeometry().topLeft())

    def _titlebar_move(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            if self.isMaximized():
                self.showNormal()
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def _titlebar_release(self, event) -> None:
        self._drag_offset = None

    def _toggle_maximize(self) -> None:
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def _build_rail(self) -> QWidget:
        rail = QWidget()
        rail.setObjectName("NavRail")
        rail.setFixedWidth(88)
        layout = QVBoxLayout(rail)
        layout.setContentsMargins(8, 16, 8, 16)
        layout.setSpacing(10)

        logo = QLabel("M3")
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setFixedSize(56, 56)
        layout.addWidget(logo, 0, Qt.AlignmentFlag.AlignHCenter)
        self.logo_label = logo

        layout.addSpacing(12)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: List[IconButton] = []
        # Главная и сразу под ней — Сборки. Моды/Текстур-паки открываются
        # изнутри сборки, поэтому в рейле их нет.
        for page, name, tooltip in [
            (0, "home", "Главная"),
            (1, "grid", "Сборки"),
            (3, "package", "Модпаки"),
            (2, "terminal", "Логи"),
            (6, "camera", "Скриншоты"),
        ]:
            button = IconButton(name, self.theme, size=56, checkable=True)
            button.setToolTip(tooltip)
            button.clicked.connect(lambda _=False, p=page: self._switch_page(p))
            self.nav_group.addButton(button, page)
            layout.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
            self.nav_buttons.append(button)
        self.nav_buttons[0].setChecked(True)

        # контекстные вкладки сборки: показываются только при открытии сборки
        self.context_buttons = []
        for page, name, tooltip in [(4, "bolt", "Моды сборки"),
                                    (5, "palette", "Текстур-паки сборки")]:
            button = IconButton(name, self.theme, size=48, checkable=True)
            button.setToolTip(tooltip)
            button.clicked.connect(lambda _=False, p=page: self._switch_page(p))
            button.hide()
            self.nav_group.addButton(button, page)
            layout.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
            self.context_buttons.append(button)

        layout.addStretch(1)

        # снизу: настройки, затем круглая «+» (создать сборку), затем тема
        self.settings_button = IconButton("settings", self.theme, size=48)
        self.settings_button.setToolTip("Настройки")
        self.settings_button.clicked.connect(lambda: self._switch_page(7))
        layout.addWidget(self.settings_button, 0, Qt.AlignmentFlag.AlignHCenter)

        self.add_button = IconButton("plus", self.theme, size=52, variant="filled")
        self.add_button.setToolTip("Создать сборку")
        self.add_button.clicked.connect(self._create_instance)
        layout.addWidget(self.add_button, 0, Qt.AlignmentFlag.AlignHCenter)

        return rail

    def _build_home_page(self) -> QWidget:
        """Устаревшая обёртка — главная теперь HomePage."""
        return self.home_page

    def _connect(self) -> None:
        self.home_page.play_clicked.connect(lambda: self._on_play_version(self._selected_version))
        self.home_page.stop_clicked.connect(self._stop_game)
        self.home_page.cancel_clicked.connect(self._cancel_download)
        self.home_page.version_changed.connect(self._on_version_selected)
        self.home_page.folder_clicked.connect(self._open_game_folder)
        self.version_list.versions_loaded.connect(self._fill_home_versions)
        self.version_list.versions_loaded.connect(self._restore_last_version)
        self._init_home()
        self.home_page.set_instances(instances.load(self.settings.root))

        self.signals.progress.connect(self._on_progress)
        self.signals.log.connect(self._append_log)
        self.signals.installed.connect(self._on_installed)
        self.signals.failed.connect(self._on_failed)
        self.signals.game_exit.connect(self._on_game_exit)

        self.settings_page.theme_changed.connect(self._on_theme_changed)
        self.settings_page.player_changed.connect(lambda v: self._quiet_set("player", v))
        self.settings_page.ram_changed.connect(lambda v: self._quiet_set("ram_mb", int(v)))
        self.settings_page.java_changed.connect(lambda v: self._quiet_set("java_path", v))
        self.settings_page.workers_changed.connect(self._on_workers_changed)
        self.settings_page.blobs_changed.connect(self._on_blobs_changed)
        self.settings_page.root_changed.connect(self._on_root_changed)

        self.modpacks_page.installed.connect(self._on_modpack_installed)
        self.logs_page.live_clicked.connect(self._open_live_window)

        self.home_page.create_requested.connect(self._create_instance)
        self.home_page.instance_opened.connect(self._open_instance)
        self.home_page.instance_play.connect(self._play_instance)
        self.instances_page.create_requested.connect(self._create_instance)
        self.instances_page.open_requested.connect(self._open_instance)
        self.instances_page.play_requested.connect(self._play_instance)

    # ---------- навигация ----------
    def _init_home(self) -> None:
        """Название загрузчика и сразу видимый список версий в dropdown."""
        self.home_page.set_busy(False)

    def _fill_home_versions(self) -> None:
        """Главная показывает только готовые сборки; список версий больше не нужен."""
        self.home_page.set_instances(instances.load(self.settings.root))

    def _switch_page(self, index: int) -> None:
        target = max(0, min(index, self.stack.count() - 1))
        previous = self.stack.currentIndex()
        if target in (4, 5):
            page = self.mods_page if target == 4 else self.packs_page
            page.set_context(self._game_dir_for_selected(),
                             self._selected_version or "", self.home_page.loader())
            page.show_installed()
        elif target == 3:
            if not self.modpacks_page.list.widgets:
                self.modpacks_page.reload()
        elif target == 1:
            self.instances_page.refresh()
            self.home_page.set_instances(instances.load(self.settings.root))
        elif target == 2:
            self.logs_page.set_game_dir(self._game_dir_for_selected())
        elif target == 6:
            self.screenshots_page.set_game_dir(self._game_dir_for_selected())
        for button in self.nav_buttons:
            button.setChecked(self.nav_group.id(button) == target)
        # контекстные вкладки сборки видны только в контексте сборки
        for button in self.context_buttons:
            button.setVisible(target in (4, 5))
            button.setChecked(target == self.nav_group.id(button))
        if target == previous:
            return
        self._animate_page(target, forward=target > previous)

    def _animate_page(self, target: int, forward: bool = True) -> None:
        """Сдвиг + затухание при смене страницы."""
        from PyQt6.QtCore import QEasingCurve, QPropertyAnimation
        from PyQt6.QtWidgets import QGraphicsOpacityEffect

        page = self.stack.widget(target)
        if page is None:
            return
        if getattr(self, "_page_anim", None) is not None:
            self._page_anim.stop()
            self._page_opacity.stop()

        self.stack.setCurrentIndex(target)
        width = self.stack.width()
        start_x = 40 if forward else -40

        effect = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        move = QPropertyAnimation(page, b"pos")
        move.setDuration(230)
        move.setStartValue(QPoint(start_x, 0))
        move.setEndValue(QPoint(0, 0))
        move.setEasingCurve(QEasingCurve.Type.OutCubic)

        fade = QPropertyAnimation(effect, b"opacity")
        fade.setDuration(230)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)

        def cleanup() -> None:
            page.move(0, 0)
            page.setGraphicsEffect(None)

        move.finished.connect(cleanup)
        self._page_anim = move
        self._page_opacity = fade
        move.start()
        fade.start()

    # ---------- тема ----------
    def _apply_theme(self) -> None:
        self.theme = Theme(self.settings.seed, bool(self.settings.dark))
        app = QApplication.instance()
        if app:
            app.setStyleSheet(self.theme.qss())
        self._refresh_icons()
        for widget in (self.home_page, self.version_list, self.settings_page,
                       self.mods_page, self.packs_page, self.modpacks_page,
                       self.logs_page, self.screenshots_page, self.instances_page):
            if hasattr(widget, "set_theme"):
                widget.set_theme(self.theme)
        self.logo_label.setPixmap(self.theme.make_logo(56))
        self.logo_label.setStyleSheet("background: transparent;")
        self._apply_window_icon()
        self.nav_rail_bg()

    def nav_rail_bg(self) -> None:
        self.rail.setStyleSheet(f"#NavRail {{ background: {self.theme.c['surfaceContainerLow']}; }}")

    def _refresh_icons(self) -> None:
        for button in getattr(self, "_title_buttons", []):
            button.set_theme(self.theme)
        for button, name in zip(self.nav_buttons, ["home", "plus", "package",
                                                   "terminal", "camera"]):
            button.set_theme(self.theme)
            button.set_icon_name(name)
        if hasattr(self, "settings_button"):
            self.settings_button.set_theme(self.theme)
        if hasattr(self, "add_button"):
            self.add_button.set_theme(self.theme)
        for button in getattr(self, "context_buttons", []):
            button.set_theme(self.theme)
        if hasattr(self, "home_page") and self.home_page is not None:
            self.home_page.set_theme(self.theme)
            self.home_page.update()

    def _on_theme_changed(self, dark: bool, seed: str) -> None:
        self.settings.set("dark", bool(dark))
        if seed:
            self.settings.set("seed", seed)
        self._apply_theme()

    def _quiet_set(self, key: str, value: Any) -> None:
        self.settings.set(key, value)

    def _on_root_changed(self, path: str) -> None:
        if not path or os.path.abspath(path) == os.path.abspath(self.settings.root):
            return
        self._quiet_set("root", os.path.abspath(path))
        self.service = LaunchService(self.settings.root, log=self._queue_log,
                                     workers=int(self.settings.workers))
        self.version_list.root = self.settings.root
        self.version_list.refresh_installed()
        self.modpacks_page.root = self.settings.root
        self.instances_page.root = self.settings.root
        self.instances_page.refresh()
        self.home_page.set_instances(instances.load(self.settings.root))
        self._log("Папка данных изменена: " + self.settings.root)

    def _on_workers_changed(self, value: int) -> None:
        self._quiet_set("workers", int(value))
        self.service.workers = int(value)
        self.service.installer.workers = int(value)

    def _on_blobs_changed(self, enabled: bool) -> None:
        self._quiet_set("animate_blobs", bool(enabled))
        self.home_page.set_drift_enabled(bool(enabled))

    # ---------- версии ----------
    def _restore_last_version(self) -> None:
        last = self.settings.last_version
        if not last:
            self._update_installed_chip()
            return
        ids = {row.version_id for row in self.version_list._rows}
        if last in ids:
            self.version_list.select(last)
        self._update_installed_chip()

    def _update_installed_chip(self) -> None:
        installed = list_installed(self.settings.root)
        text = f"установлено: {len(installed)}" if installed else "ничего не установлено"
        self.home_page.installed_chip.setText(text)

    def _on_version_selected(self, version_id: str) -> None:
        self._selected_version = version_id
        self.settings.set("last_version", version_id)
        self.home_page.set_busy(False)

    # ---------- сборки ----------
    def _create_instance(self) -> None:
        versions = ([{"id": v.get("id", ""), "type": v.get("type", "release")}
                     for v in self.version_list._versions]
                    or [{"id": "1.21.4", "type": "release"}])
        dialog = CreateInstanceDialog(self.theme, versions,
                                      ["vanilla", "fabric", "forge"], self)
        if dialog.exec() != dialog.DialogCode.Accepted or not dialog.data:
            return
        data = dialog.data
        try:
            instance = instances.create(self.settings.root, **data)
        except ValueError as exc:
            self._log("Не удалось создать сборку: " + str(exc))
            return
        self._log(f"Сборка создана: {instance['name']}")
        self.home_page.set_instances(instances.load(self.settings.root))
        self.instances_page.refresh()
        self._switch_page(1)

    def _open_instance(self, item: Dict[str, Any]) -> None:
        """Открывает сборку: моды и текстур-паки этой сборки."""
        self._selected_instance = item.get("id", "")
        self._selected_version = item.get("mc") or self._selected_version
        for button in self.context_buttons:
            button.show()
        self._switch_page(4)

    def _play_instance(self, item: Dict[str, Any]) -> None:
        self._selected_instance = item.get("id", "")
        self._selected_version = item.get("mc") or self._selected_version
        self._on_play_version(self._selected_version, instance=item)

    def _on_play_version(self, version_id: Optional[str],
                         instance: Optional[Dict[str, Any]] = None) -> None:
        if instance is not None:
            version_id = instance.get("mc") or version_id
        if not version_id:
            self._log("Сначала выберите версию")
            return
        if self._launching or (self.game is not None):
            self._log("Игра уже запущена или готовится")
            return
        self._selected_version = version_id
        self.version_list.select(version_id)
        self._launching = True
        self._cancelled = False
        self.home_page.set_version(version_id)
        self.home_page.set_busy(True, "Подготовка...")
        self.service.set_progress_callback(self._queue_progress)
        self._log(f"Запуск {version_id} (потоков: {self.service.workers})")
        self._open_live_window()

        settings = self.settings
        loader = (instance or {}).get("loader") or self.home_page.loader()

        def work() -> None:
            try:
                game = self.service.start(
                    version_id,
                    player=settings.player or "Steve",
                    ram_mb=int(settings.ram_mb),
                    java_override=settings.java_path or "",
                    loader=loader,
                    width=settings.width,
                    height=settings.height,
                )
                self.signals.installed.emit({"version": version_id, "game": game})
            except dl.DownloadCancelled:
                self.signals.failed.emit("Загрузка отменена")
            except LaunchError as exc:
                self.signals.failed.emit(str(exc))
            except InterruptedError as exc:
                self.signals.failed.emit(str(exc))
            except Exception as exc:  # noqa: BLE001
                self.signals.failed.emit(f"{type(exc).__name__}: {exc}")

        import threading
        threading.Thread(target=work, daemon=True).start()

    def _on_snapshots_changed(self, enabled: bool) -> None:
        self.settings.set("show_snapshots", bool(enabled))
        self._log("Снапшоты: " + ("показываются" if enabled else "скрыты"))

    def _on_modpack_installed(self, data: Dict[str, Any]) -> None:
        """Модпак лёг в game/ — выбираем версию и загрузчик для запуска."""
        version = data.get("version", "")
        loader = data.get("loader", "vanilla")
        if version:
            self._on_version_selected(version)
            try:
                self.home_page.loader_dd.set_value(loader)
            except Exception:  # noqa: BLE001
                pass
        self._log("Модпак установлен: " + str(data.get("title", ""))
                  + " -> " + str(data.get("game_dir", "")))

    def _game_dir_for_selected(self) -> str:
        """Папка игры выбранной сборки (или версии по умолчанию)."""
        from ..core.loaders import prepare_game_dir
        instance = instances.get(self.settings.root, self._selected_instance or "")
        if instance:
            dirname = instances.game_dir_name(instance)
        elif self._selected_version:
            loader = self.home_page.loader()
            dirname = self._selected_version if loader == "vanilla" else \
                f"{self._selected_version}-{loader}"
        else:
            return ""
        return prepare_game_dir(os.path.join(self.settings.root, "game", dirname))

    def _open_game_folder(self) -> None:
        """Открывает папку игры выбранной версии/загрузчика в проводнике."""
        version_id = self._selected_version
        if not version_id:
            return
        loader = self.home_page.loader()
        dirname = version_id if loader == "vanilla" else f"{version_id}-{loader}"
        from ..core.loaders import prepare_game_dir
        path = prepare_game_dir(os.path.join(self.settings.root, "game", dirname))
        self._log("Открываю папку: " + path)
        try:
            if os.name == "nt":
                os.startfile(path)  # noqa: S606
            else:
                import subprocess
                subprocess.Popen(["open" if os.uname().sysname == "Darwin" else "xdg-open", path])
        except Exception as exc:  # noqa: BLE001
            self._log(f"Не удалось открыть папку: {exc}")

    def _cancel_download(self) -> None:
        if not self._launching:
            return
        self._cancelled = True
        self.service.cancel()
        self._log("Отмена загрузки...")

    def _queue_progress(self, done: int, total: int, label: str) -> None:
        self.signals.progress.emit(int(done), int(total), str(label))

    def _queue_log(self, line: str) -> None:
        self.signals.log.emit(line)

    def _on_progress(self, done: int, total: int, label: str) -> None:
        self.home_page.set_busy(True, label)
        self.home_page.set_progress(done, total, label)

    def _on_installed(self, payload: Dict[str, Any]) -> None:
        game = payload.get("game")
        version_id = payload.get("version", "")
        self._launching = False
        self.game = game
        self.version_list.refresh_installed()
        self._update_installed_chip()
        self.home_page.set_running(True, version_id)
        self._log("Клиент запущен")
        if game is not None:
            game.stream(self._queue_log, lambda code: self.signals.game_exit.emit(int(code)))

    def _on_failed(self, message: str) -> None:
        self._launching = False
        self.home_page.set_busy(False)
        self.home_page.set_running(False)
        self.home_page.set_downloading(False)
        self.home_page.set_version(self._selected_version)
        self._log("[Ошибка] " + message)

    def _on_game_exit(self, code: int) -> None:
        self.game = None
        self.home_page.set_running(False)
        self.home_page.set_version(self._selected_version)
        self._log(f"Клиент завершился с кодом {code}")
        self._refresh_game_views()

    def _refresh_game_views(self) -> None:
        """После игры подтягиваем новые логи и скриншоты выбранной версии."""
        game_dir = self._game_dir_for_selected()
        self.logs_page.set_game_dir(game_dir)
        self.logs_page.reload()
        self.screenshots_page.set_game_dir(game_dir)

    def _stop_game(self) -> None:
        if self.game is not None:
            self.game.stop()
            self._log("Остановка клиента...")

    # ---------- логи ----------
    def _append_log(self, line: str) -> None:
        if self.live_window is not None:
            self.live_window.append(line)
        else:
            self._live_log.append(line)
            if len(self._live_log) > 4000:
                del self._live_log[:1000]

    def _open_live_window(self) -> None:
        from .live_log_window import LiveLogWindow

        if self.live_window is None:
            self.live_window = LiveLogWindow(self.theme, parent=self)
            self.live_window.destroyed.connect(self._on_live_destroyed)
            for line in self._live_log:
                self.live_window.append(line)
            self._live_log.clear()
        self.live_window.show()
        self.live_window.raise_()
        self.live_window.activateWindow()

    def _on_live_destroyed(self, *_args) -> None:
        self.live_window = None

    def _log(self, line: str) -> None:
        self._append_log(line)
