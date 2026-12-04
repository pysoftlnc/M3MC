"""Страницы контента: моды и ресурспаки (поиск, установленное, детали)."""
from __future__ import annotations

import os
import threading
from typing import Any, Dict, List, Optional

from PyQt6 import sip
from PyQt6.QtCore import QObject, QPoint, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPixmap
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QScrollArea, QStackedWidget,
                             QVBoxLayout, QWidget)

from ..core import content, modrinth
from .content_widgets import (BannerCard, Checkbox, DependencySheet, download_image,
                              to_pixmap)
from .theme import Theme
from .widgets import Chip, IconButton, RippleButton


class Bridge(QObject):
    """Сигналы для передачи из потока в GUI."""

    result = pyqtSignal(object)
    failed = pyqtSignal(str)
    progress = pyqtSignal(int, int, str)


def start(owner: QObject, fn, on_result, on_fail=None, on_progress=None) -> None:
    """Выполняет fn в потоке, результат приходит в GUI-поток через bridge."""
    bridge = Bridge(owner)
    bridge.result.connect(on_result)
    if on_fail:
        bridge.failed.connect(on_fail)
    if on_progress:
        bridge.progress.connect(on_progress)

    def run() -> None:
        try:
            value = fn()
        except Exception as exc:  # noqa: BLE001
            if not sip.isdeleted(bridge):
                bridge.failed.emit(str(exc))
            return
        if not sip.isdeleted(bridge):
            bridge.result.emit(value)

    threading.Thread(target=run, daemon=True).start()
    return bridge


class ScrollList(QWidget):
    """Вертикальный список карточек во всю ширину."""

    def __init__(self, theme: Theme, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.container = QWidget()
        self.container.setObjectName("ListScroll")
        self.container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.box = QVBoxLayout(self.container)
        self.box.setContentsMargins(0, 0, 8, 0)
        self.box.setSpacing(10)
        self.box.addStretch(1)
        self.scroll.setWidget(self.container)
        layout.addWidget(self.scroll)
        self.widgets: List[QWidget] = []
        self._loading = False
        self.scroll.verticalScrollBar().valueChanged.connect(self._check_bottom)

    near_bottom = pyqtSignal()

    def set_loading(self, loading: bool) -> None:
        self._loading = loading

    def _check_bottom(self, value: int) -> None:
        if self._loading or not self.widgets:
            return
        bar = self.scroll.verticalScrollBar()
        if bar.maximum() - value <= 200:
            self._loading = True
            self.near_bottom.emit()

    def clear(self) -> None:
        for widget in self.widgets:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
        self.widgets = []
        self.container.setMinimumHeight(0)

    def add(self, widget: QWidget, height: int) -> None:
        index = len(self.widgets)
        self.box.insertWidget(self.box.count() - 1, widget)
        self.widgets.append(widget)
        total = sum(w.height() for w in self.widgets) + 10 * max(0, len(self.widgets) - 1)
        self.container.setMinimumHeight(total)
        self.box.activate()
        self.container.updateGeometry()
        self._animate_in(widget, index)

    def _animate_in(self, widget: QWidget, index: int) -> None:
        """Появление: только затухание. Позицию не трогаем — ею владеет layout."""
        from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QTimer
        from PyQt6.QtWidgets import QGraphicsOpacityEffect

        if index > 12:
            return
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)
        effect.setOpacity(0.0)

        fade = QPropertyAnimation(effect, b"opacity", widget)
        fade.setDuration(200)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)

        def cleanup() -> None:
            if not sip.isdeleted(widget):
                widget.setGraphicsEffect(None)

        fade.finished.connect(cleanup)

        def begin() -> None:
            if sip.isdeleted(widget):
                return
            fade.start()

        starter = QTimer(widget)
        starter.setSingleShot(True)
        starter.timeout.connect(begin)
        starter.start(max(0, min(index, 8) * 28))

class VersionRow(QWidget):
    """Компактная строка версии для страницы проекта (модпаки: их сотни)."""

    install_clicked = pyqtSignal(dict)

    def __init__(self, version: Dict[str, Any], theme: Theme,
                 parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self._version = version
        self.setObjectName("VersionRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(64)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 10, 8)
        layout.setSpacing(12)

        texts = QVBoxLayout()
        texts.setSpacing(2)
        title = QLabel(str(version.get("version_number") or version.get("name") or ""))
        title.setObjectName("RowTitle")
        texts.addWidget(title)
        loaders = ", ".join(version.get("loaders") or [])
        games = ", ".join((version.get("game_versions") or [])[:3])
        subtitle = QLabel(" · ".join(p for p in (loaders, games) if p))
        subtitle.setObjectName("RowSubtitle")
        texts.addWidget(subtitle)
        layout.addLayout(texts, 1)

        self.button = IconButton("download", theme, size=36, variant="tonal")
        self.button.setToolTip("Скачать эту версию")
        self.button.clicked.connect(lambda: self.install_clicked.emit(self._version))
        layout.addWidget(self.button)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.install_clicked.emit(self._version)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.button.set_theme(theme)


class DetailPage(QWidget):
    """Кастомная страница мода: баннер, версии с галками фильтров."""

    back_clicked = pyqtSignal()
    install_clicked = pyqtSignal(dict, dict)

    def __init__(self, theme: Theme, parent: Optional[QWidget] = None,
                 *, compact: bool = False):
        super().__init__(parent)
        self._theme = theme
        self.compact = compact
        self.project: Dict[str, Any] = {}
        self._all_versions: List[Dict[str, Any]] = []
        self._banner: Optional[QPixmap] = None
        self._icon: Optional[QPixmap] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        top = QHBoxLayout()
        self.back = IconButton("chevron_left", theme, size=40)
        self.back.setToolTip("Назад")
        self.back.clicked.connect(self.back_clicked.emit)
        top.addWidget(self.back)
        top.addStretch(1)
        layout.addLayout(top)

        self.header = QWidget()
        self.header.setFixedHeight(150)
        layout.addWidget(self.header)

        self._title = QLabel("")
        self._title.setObjectName("HeroTitle")
        self._title.setParent(self.header)
        self._title.setGeometry(82, 60, 760, 40)

        filters = QHBoxLayout()
        filters.setSpacing(16)
        self.only_version = Checkbox(theme, "Только моя версия", checked=True)
        self.only_loader = Checkbox(theme, "Только мой загрузчик", checked=True)
        self.only_version.toggled.connect(self._refilter)
        self.only_loader.toggled.connect(self._refilter)
        filters.addWidget(self.only_version)
        filters.addWidget(self.only_loader)
        filters.addStretch(1)
        self.filters = filters
        layout.addLayout(filters)
        if compact:
            # у модпака нет выбранной версии/загрузчика игры — фильтры не нужны
            self.only_version.hide()
            self.only_loader.hide()

        self.info = QLabel("")
        self.info.setObjectName("Support")
        layout.addWidget(self.info)

        self.list = ScrollList(theme)
        layout.addWidget(self.list, 1)

    def set_context(self, game_version: str, loader: str) -> None:
        self.game_version = game_version
        self.loader = loader

    def show_project(self, project: Dict[str, Any], versions: List[Dict[str, Any]]) -> None:
        self.project = project
        self._all_versions = versions
        self._title.setText((project.get("title") or "")[:48])
        self._refilter()

    def set_images(self, banner, icon) -> None:
        self._banner = banner
        self._icon = icon
        self.header.update()

    def _refilter(self) -> None:
        self.list.clear()
        shown = 0
        for version in self._all_versions:
            if self.only_version.isChecked() and self.game_version:
                if self.game_version not in (version.get("game_versions") or []):
                    continue
            if self.only_loader.isChecked() and self.loader not in ("", "vanilla"):
                if self.loader not in (version.get("loaders") or []):
                    continue
            item = {
                "title": f"{version.get('version_number') or version.get('name')}",
                "description": ", ".join(version.get("loaders") or []) + " · " +
                               ", ".join((version.get("game_versions") or [])[:3]),
                "downloads": version.get("downloads") or 0,
                "icon": self.project.get("icon_url") or "",
                "_version": version,
            }
            if self.compact:
                row = VersionRow(version, self._theme)
                row.install_clicked.connect(
                    lambda v: self.install_clicked.emit(self.project, v))
                self.list.add(row, 64)
            else:
                card = BannerCard(item, self._theme, action="install")
                card.set_images(self._banner, self._icon)
                card.action_clicked.connect(lambda it: self.install_clicked.emit(self.project, it["_version"]))
                card.clicked.connect(lambda it: self.install_clicked.emit(self.project, it["_version"]))
                self.list.add(card, 184)
            shown += 1
        self.info.setText(f"Версий: {shown} из {len(self._all_versions)}")

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.back.set_theme(theme)
        self.only_version.set_theme(theme)
        self.only_loader.set_theme(theme)
        for widget in self.list.widgets:
            if hasattr(widget, "set_theme"):
                widget.set_theme(theme)
        self.header.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        """Баннер проекта с градиентом вниз (сверху видно, снизу 0% непрозрачности)."""
        super().paintEvent(event)
        c = self._theme.c
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.header.geometry())
        path = QPainterPath()
        path.addRoundedRect(rect, 18, 18)
        painter.setClipPath(path)

        if self._banner is not None and not self._banner.isNull():
            scaled = self._banner.scaled(int(rect.width()), int(rect.height()),
                                         Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                         Qt.TransformationMode.SmoothTransformation)
            painter.drawPixmap(int(rect.left()), int(rect.top()), scaled)
        else:
            grad = QLinearGradient(rect.topLeft(), rect.topRight())
            top = QColor(c["primary"])
            top.setAlphaF(0.55)
            bottom = QColor(c["tertiary"])
            bottom.setAlphaF(0.35)
            grad.setColorAt(0.0, top)
            grad.setColorAt(1.0, bottom)
            painter.fillRect(rect, grad)

        fade = QLinearGradient(0, rect.top() + 20, 0, rect.bottom())
        base = QColor(c["surface"])
        clear = QColor(base)
        clear.setAlphaF(0.0)
        fade.setColorAt(0.0, clear)
        fade.setColorAt(1.0, base)
        painter.fillRect(rect, fade)

        if self._icon is not None and not self._icon.isNull():
            icon_rect = QRectF(rect.left() + 16, rect.bottom() - 72, 52, 52)
            painter.setBrush(QColor(c["surfaceContainerHighest"]))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(icon_rect, 12, 12)
            painter.save()
            painter.setClipRect(icon_rect)
            painter.drawPixmap(int(icon_rect.left()), int(icon_rect.top()), self._icon)
            painter.restore()


class ContentPage(QWidget):
    """Одна вкладка контента: поиск + установленное (моды или ресурспаки)."""

    def __init__(self, theme: Theme, kind: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self.kind = kind  # "mod" | "resourcepack"
        self.game_dir = ""
        self.game_version = ""
        self.loader = "vanilla"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(12)

        header = QHBoxLayout()
        self.title = QLabel("Моды" if kind == "mod" else "Текстур-паки")
        self.title.setObjectName("PageHeader")
        header.addWidget(self.title)
        header.addStretch(1)
        self.update_all_button = RippleButton("Обновить всё", self, theme=theme,
                                              variant="tonal", radius=18, icon_name="refresh")
        self.update_all_button.setFixedHeight(40)
        self.update_all_button.clicked.connect(self.update_all)
        self.update_all_button.hide()
        header.addWidget(self.update_all_button)
        self.download_button = RippleButton("Скачать", self, theme=theme,
                                            variant="filled", radius=18, icon_name="download")
        self.download_button.setFixedHeight(40)
        self.download_button.clicked.connect(self.open_browser)
        header.addWidget(self.download_button)
        self.upload_button = RippleButton("Своё", self, theme=theme,
                                          variant="tonal", radius=18, icon_name="upload")
        self.upload_button.setFixedHeight(40)
        self.upload_button.setToolTip("Загрузить свой файл")
        self.upload_button.clicked.connect(self.upload_local)
        header.addWidget(self.upload_button)
        layout.addLayout(header)

        self.search_row = QWidget()
        row = QHBoxLayout(self.search_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск на Modrinth")
        self.search.returnPressed.connect(self._search)
        row.addWidget(self.search, 1)
        self.back_to_installed = IconButton("chevron_left", theme, size=44)
        self.back_to_installed.setToolTip("К установленному")
        self.back_to_installed.clicked.connect(self.show_installed)
        self.back_to_installed.hide()
        row.addWidget(self.back_to_installed)
        layout.addWidget(self.search_row)

        self.status = QLabel("")
        self.status.setObjectName("Support")
        layout.addWidget(self.status)

        from .widgets import LinearProgress
        self.progress = LinearProgress(theme, self, height=4)
        self.progress.hide()
        layout.addWidget(self.progress)

        self.list = ScrollList(theme)
        layout.addWidget(self.list, 1)

        self.detail = DetailPage(theme)
        self.detail.back_clicked.connect(self.show_installed)
        self.detail.install_clicked.connect(self._install_specific)
        self.detail.hide()
        # деталь занимает место списка, а не добавляется вторым скроллом
        layout.addWidget(self.detail, 1)

        self.mode = "installed"
        self._offset = 0
        self._cards: list = []
        self.list.near_bottom.connect(self._on_near_bottom)

    def _on_near_bottom(self) -> None:
        if self.mode == "search":
            self._search_more()
        else:
            self.list.set_loading(False)

    # ---------- контекст ----------
    def set_context(self, game_dir: str, game_version: str, loader: str) -> None:
        self.game_dir = game_dir
        self.game_version = game_version
        self.loader = loader
        self.detail.set_context(game_version, loader)

    # ---------- режимы ----------
    def show_installed(self) -> None:
        self.mode = "installed"
        self.detail.hide()
        self.list.show()
        self.search_row.show()
        self.back_to_installed.hide()
        self._refresh_installed()

    def open_browser(self) -> None:
        self.mode = "search"
        self.detail.hide()
        self.list.show()
        self.search_row.show()
        self.back_to_installed.show()
        self._search()

    def _search(self) -> None:
        self.status.setText("Поиск...")
        self.list.clear()
        self._offset = 0
        self._cards: list = []
        self._search_more(reset=True)

    def _search_more(self, reset: bool = False) -> None:
        query = self.search.text().strip()
        loader = "" if self.kind == "resourcepack" else self.loader
        offset = 0 if reset else self._offset
        self.list.set_loading(True)

        def work():
            return modrinth.search(query, self.game_version, 30, offset, self.kind, loader)

        def done(packs):
            self._on_search(packs, reset)

        start(self, work, done, lambda e: self._search_failed(e))

    def _search_failed(self, message: str) -> None:
        self.list.set_loading(False)
        self.status.setText("Ошибка: " + message)

    def _on_search(self, packs: List[Dict[str, Any]], reset: bool = False) -> None:
        if reset:
            self.list.clear()
            self._cards = []
            self._offset = 0
        self._offset += len(packs)
        self.status.setText(f"Найдено: {self._offset}")
        cards = []
        for pack in packs:
            card = BannerCard(pack, self._theme)
            card.action_clicked.connect(self._start_install)
            card.clicked.connect(self._open_detail)
            self.list.add(card, 184)
            cards.append((card, pack))
        self._cards.extend(cards)
        self.list.set_loading(False)
        self._load_images_batch(cards)

    def _load_images_batch(self, cards, index: int = 0, batch: int = 8) -> None:
        if index >= len(cards):
            return
        chunk = cards[index:index + batch]

        def work():
            for _card, pack in chunk:
                for url in (pack.get("banner"), pack.get("icon")):
                    if url:
                        download_image(url)
            return True

        def apply(_ok) -> None:
            for card, pack in chunk:
                if sip.isdeleted(card):
                    continue
                banner_url = pack.get("banner") or ""
                icon_url = pack.get("icon") or ""
                try:
                    card.set_images(to_pixmap(banner_url, 320) if banner_url else None,
                                    to_pixmap(icon_url, 72) if icon_url else None)
                except RuntimeError:
                    continue
            self._load_images_batch(cards, index + batch, batch)

        start(self, work, apply)

    # ---------- установленное ----------
    def _refresh_installed(self) -> None:
        self.list.clear()
        items = content.list_installed(self.game_dir, self.kind) if self.game_dir else []
        self.status.setText(f"Установлено: {len(items)}" if items else "Пока ничего не установлено")
        for item in items:
            card = InstalledCard(item, self._theme)
            card.toggle_changed.connect(self._on_toggle)
            card.delete_clicked.connect(self._on_delete)
            card.update_clicked.connect(self._on_update)
            self.list.add(card, 84)
        if items:
            start(self, lambda: content.outdated(self.game_dir, self.kind,
                                                   self.game_version, self.loader),
                  self._on_outdated)

    def _on_outdated(self, found: List[Dict[str, Any]]) -> None:
        names = {item["filename"] for item in found}
        for widget in self.list.widgets:
            if isinstance(widget, InstalledCard) and widget.item["filename"] in names:
                widget.set_update({
                    **widget.item,
                    **next(i for i in found if i["filename"] == widget.item["filename"]),
                })
        if found:
            self.update_all_button.show()
            self.status.setText(f"Доступно обновлений: {len(found)}")

    def _on_toggle(self, item: Dict[str, Any], enabled: bool) -> None:
        content.toggle(self.game_dir, self.kind, item["filename"], enabled)

    def _on_delete(self, item: Dict[str, Any]) -> None:
        content.delete(self.game_dir, self.kind, item["filename"])
        self._refresh_installed()

    def _on_update(self, item: Dict[str, Any]) -> None:
        start(self, lambda: content.update_item, self.game_dir, self.kind, item, lambda _r: self._refresh_installed(), lambda e: self.status.setText(e))

    def update_all(self) -> None:
        for widget in list(self.list.widgets):
            if isinstance(widget, InstalledCard) and widget.has_update:
                self._on_update(widget.item)
        self.update_all_button.hide()

    # ---------- установка ----------
    def upload_local(self) -> None:
        """Загрузить свой .jar (мод) или .zip (текстур-пак) в папку сборки."""
        from PyQt6.QtWidgets import QFileDialog
        import shutil

        if not self.game_dir:
            self.status.setText("Сначала откройте сборку")
            return
        if self.kind == "resourcepack":
            filt = "Текстур-паки (*.zip)"
        else:
            filt = "Моды (*.jar)"
        path, _ = QFileDialog.getOpenFileName(self, "Выберите файл", "", filt)
        if not path:
            return
        folder = content.kind_dir(self.game_dir, self.kind)
        os.makedirs(folder, exist_ok=True)
        dest = os.path.join(folder, os.path.basename(path))
        try:
            shutil.copyfile(path, dest)
        except OSError as exc:
            self.status.setText("Ошибка: " + str(exc))
            return
        content.remember(self.game_dir, os.path.basename(dest),
                         project_id="", title=os.path.splitext(os.path.basename(dest))[0],
                         game_version=self.game_version, loader=self.loader, kind=self.kind)
        self.status.setText("Добавлено: " + os.path.basename(dest))
        if self.mode == "installed":
            self._refresh_installed()

    def _start_install(self, pack: Dict[str, Any]) -> None:
        self.status.setText("Проверка зависимостей...")
        start(self, lambda: self._deps_for(pack), lambda deps: self._ask_deps(pack, deps))

    def _deps_for(self, pack: Dict[str, Any]) -> List[Dict[str, Any]]:
        version = modrinth.latest_version(pack["id"], self.game_version, self.loader)
        if not version:
            return []
        return modrinth.resolve_dependencies(version, self.game_version, self.loader)

    def _ask_deps(self, pack: Dict[str, Any], deps: List[Dict[str, Any]]) -> None:
        if not deps:
            self._install(pack, [])
            return
        sheet = DependencySheet(self._theme, self)
        sheet.setGeometry(0, self.height() - 260, self.width(), 260)
        sheet.show_items(deps)

        def done(chosen: List[Dict[str, Any]]) -> None:
            sheet.hide()
            sheet.deleteLater()
            self._install(pack, chosen)

        sheet.confirmed.connect(done)

    # ---------- прогресс скачивания ----------
    def _begin_download(self) -> None:
        self.progress.set_indeterminate(False)
        self.progress.set_value(0)
        self.progress.show()

    def _on_download_progress(self, done: int, total: int, label: str) -> None:
        total = max(int(total), 1)
        ratio = min(1.0, done / total)
        self.progress.show()
        if ratio <= 0.01:
            # реальный размер неизвестен до начала — показываем бегущую полоску
            self.progress.set_indeterminate(True)
        else:
            self.progress.set_indeterminate(False)
            self.progress.set_value(ratio)
        speed = self._speed_text(done)
        self.status.setText(f"{label} {int(ratio * 100)}%" + (f" · {speed}" if speed else ""))
        self._dl_total = total
        self._dl_done = done

    def _speed_text(self, done: int) -> str:
        import time as _t
        now = _t.monotonic()
        self._samples = [s for s in getattr(self, "_samples", []) if now - s[0] <= 2.5]
        self._samples.append((now, done))
        if len(self._samples) < 2:
            return ""
        dt = now - self._samples[0][0]
        if dt <= 0.2:
            return ""
        rate = (done - self._samples[0][1]) / dt
        if rate <= 0:
            return ""
        return f"{rate / 1048576:.1f} МиБ/с" if rate >= 1048576 else f"{rate / 1024:.0f} КиБ/с"

    def _make_progress(self, bridge, total: int = 1):
        from ..core import download as dl

        def report(done, label):
            # dl.Progress отдаёт накопленное значение и метку
            bridge.progress.emit(int(done), max(int(total), 1), label)

        return dl.Progress(report, max(int(total), 1), "Скачивание")

    def _install(self, pack: Dict[str, Any], deps: List[Dict[str, Any]]) -> None:
        self._begin_download()
        self.status.setText("Установка...")
        holder = {}

        def work():
            version = modrinth.latest_version(pack["id"], self.game_version, self.loader)
            if not version:
                raise RuntimeError("Нет подходящей версии")
            target = content.kind_dir(self.game_dir, self.kind)
            progress = holder.get("progress")
            saved = modrinth.install_version(version, target, progress)
            content.remember(self.game_dir, os.path.basename(saved),
                             project_id=pack["id"], title=pack.get("title", ""),
                             game_version=self.game_version, loader=self.loader, kind=self.kind)
            for dep in deps:
                dep_file = modrinth.install_version(dep["version"], target, progress)
                content.remember(self.game_dir, os.path.basename(dep_file),
                                 project_id=dep["id"], title=dep.get("title", ""),
                                 game_version=self.game_version, loader=self.loader, kind=self.kind)
            return saved

        bridge = start(self, work, self._after_install, self._fail_install,
                       self._on_download_progress)
        size = 1
        try:
            version = modrinth.latest_version(pack["id"], self.game_version, self.loader) or {}
            size = int((modrinth.pick_file(version) or {}).get("size") or 1)
        except Exception:  # noqa: BLE001
            size = 1
        holder["progress"] = self._make_progress(bridge, size)

    def _after_install(self, _result) -> None:
        self.progress.hide()
        self.status.setText("Установлено · " + str(_result).split(os.sep)[-1])
        # список установленного обновляем на месте, без выброса из поиска
        if self.mode == "installed":
            self._refresh_installed()

    def _fail_install(self, message: str) -> None:
        self.progress.hide()
        self.status.setText("Ошибка: " + message)

    def _install_specific(self, project: Dict[str, Any], version: Dict[str, Any]) -> None:
        self._begin_download()
        self.status.setText("Установка версии...")
        target = content.kind_dir(self.game_dir, self.kind)

        def work():
            progress = holder["progress"]
            saved = modrinth.install_version(version, target, progress)
            content.remember(self.game_dir, os.path.basename(saved),
                             project_id=project["id"], title=project.get("title", ""),
                             game_version=self.game_version, loader=self.loader, kind=self.kind)
            return saved

        holder = {}
        size = int((modrinth.pick_file(version) or {}).get("size") or 1)
        bridge = start(self, work, self._after_install, self._fail_install,
                       self._on_download_progress)
        holder["progress"] = self._make_progress(bridge, size)

    # ---------- детали ----------
    def _open_detail(self, pack: Dict[str, Any]) -> None:
        self.mode = "detail"
        self.list.hide()
        self.search_row.hide()
        self.detail.show()
        self.detail.set_context(self.game_version, self.loader)
        self.detail.project = pack
        info = QLabel("")
        start(self, lambda: self._detail_data(pack), lambda data: self._fill_detail(pack, data))

    def _detail_data(self, pack: Dict[str, Any]) -> Dict[str, Any]:
        project = modrinth.project(pack["id"])
        options = modrinth.versions(pack["id"], self.game_version, self.loader)
        if not options:
            options = modrinth.versions(pack["id"])
        return {"project": project or pack, "versions": options}

    def _fill_detail(self, pack: Dict[str, Any], data: Dict[str, Any]) -> None:
        project = data["project"]
        self.detail.show_project(project, data["versions"])
        gallery = project.get("gallery") or []
        banner_url = ""
        if gallery:
            banner_url = gallery[0].get("raw_url") or gallery[0].get("url") or ""
        icon_url = project.get("icon_url") or ""

        def work():
            if banner_url:
                download_image(banner_url)
            if icon_url:
                download_image(icon_url)
            return True

        def apply(_ok) -> None:
            self.detail.set_images(to_pixmap(banner_url, 400) if banner_url else None,
                                   to_pixmap(icon_url, 52) if icon_url else None)

        start(self, work, apply)

    # ---------- картинки ----------
    def _banner_for(self, pack: Dict[str, Any]) -> Optional[QPixmap]:
        from .content_widgets import IMAGE_CACHE

        url = pack.get("banner") or pack.get("icon") or ""
        return IMAGE_CACHE.get(url) if url else None

    def _icon_for(self, pack: Dict[str, Any]) -> Optional[QPixmap]:
        from .content_widgets import IMAGE_CACHE

        url = pack.get("icon") or ""
        return IMAGE_CACHE.get(url) if url else None

    def _load_images(self, card: BannerCard, pack: Dict[str, Any]) -> None:
        banner_url = pack.get("banner") or ""
        icon_url = pack.get("icon") or ""
        if not banner_url and not icon_url:
            return

        def work():
            # только байты в потоке; QPixmap создаём в GUI-потоке
            if banner_url:
                download_image(banner_url)
            if icon_url:
                download_image(icon_url)
            return True

        def apply(_ok) -> None:
            banner = to_pixmap(banner_url, 320) if banner_url else None
            icon = to_pixmap(icon_url, 52) if icon_url else None
            # карточку могли уже удалить (клик по ней или смена списка)
            if sip.isdeleted(card):
                return
            try:
                card.set_images(banner, icon)
            except RuntimeError:
                return

        start(self, work, apply)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.download_button.set_theme(theme)
        self.upload_button.set_theme(theme)
        self.update_all_button.set_theme(theme)
        self.back_to_installed.set_theme(theme)
        self.detail.set_theme(theme)
        for widget in self.list.widgets:
            if hasattr(widget, "set_theme"):
                widget.set_theme(theme)


class InstalledCard(QWidget):
    """Строка установленного: галочка, название, обновить, удалить."""

    toggle_changed = pyqtSignal(dict, bool)
    delete_clicked = pyqtSignal(dict)
    update_clicked = pyqtSignal(dict)

    def __init__(self, item: Dict[str, Any], theme: Theme, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.item = item
        self._theme = theme
        self.has_update = False
        self.setObjectName("VersionRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedHeight(84)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 12, 10)
        layout.setSpacing(10)

        self.check = Checkbox(theme, "", checked=item.get("enabled", True))
        self.check.setToolTip("Включить/выключить")
        self.check.toggled.connect(lambda state: self.toggle_changed.emit(self.item, state))
        layout.addWidget(self.check)

        texts = QVBoxLayout()
        texts.setSpacing(2)
        self.title = QLabel(item.get("title") or item["filename"])
        self.title.setObjectName("RowTitle")
        texts.addWidget(self.title)
        size_kb = max(1, int(item.get("size", 0)) // 1024)
        self.subtitle = QLabel(f"{item['filename']} · {size_kb} КБ")
        self.subtitle.setObjectName("RowSubtitle")
        texts.addWidget(self.subtitle)
        layout.addLayout(texts, 1)

        self.update_button = RippleButton("Обновить", self, theme=theme,
                                          variant="tonal", radius=16, icon_name="refresh")
        self.update_button.setFixedHeight(32)
        self.update_button.clicked.connect(lambda: self.update_clicked.emit(self.item))
        self.update_button.hide()
        layout.addWidget(self.update_button)

        self.delete_button = IconButton("trash", theme, size=36)
        self.delete_button.setToolTip("Удалить")
        self.delete_button.clicked.connect(lambda: self.delete_clicked.emit(self.item))
        layout.addWidget(self.delete_button)

    def set_update(self, item: Dict[str, Any]) -> None:
        self.item = item
        self.has_update = True
        self.update_button.show()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.check.set_theme(theme)
        self.update_button.set_theme(theme)
        self.delete_button.set_theme(theme)
