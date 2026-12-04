"""Модпаки Modrinth: поиск и установка .mrpack в отдельную папку версии."""
from __future__ import annotations

import os
import threading
from typing import Any, Dict, List, Optional

from PyQt6 import sip
from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from ..core import download as dl
from ..core import modpack, modrinth
from .content_page import DetailPage, ScrollList, start
from .content_widgets import BannerCard, download_image, to_pixmap
from .theme import Theme
from .widgets import Chip, IconButton


class PackBridge(QObject):
    progress = pyqtSignal(int, int, str)
    installed = pyqtSignal(dict)


class ModpacksPage(QWidget):
    """Поиск модпаков на Modrinth и скачивание в game/<версия>-<загрузчик>."""

    installed = pyqtSignal(dict)

    def __init__(self, theme: Theme, root: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._theme = theme
        self.root = root
        self._job = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("Модпаки")
        title.setObjectName("PageHeader")
        header.addWidget(title)
        header.addStretch(1)
        self.upload_button = IconButton("upload", theme, size=40, variant="tonal")
        self.upload_button.setToolTip("Загрузить свой .mrpack")
        self.upload_button.clicked.connect(self.upload_local)
        header.addWidget(self.upload_button)
        self.chip = Chip("Modrinth", theme)
        header.addWidget(self.chip)
        layout.addLayout(header)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск модпаков на Modrinth")
        self.search.returnPressed.connect(self.reload)
        search_row.addWidget(self.search, 1)
        self.reload_button = IconButton("refresh", theme, size=44)
        self.reload_button.clicked.connect(self.reload)
        search_row.addWidget(self.reload_button)
        layout.addLayout(search_row)

        self.status = QLabel("")
        self.status.setObjectName("Support")

        from .widgets import LinearProgress
        self.progress = LinearProgress(theme, self, height=4)
        self.progress.hide()

        # контейнер списка (обзор), скрывается при открытии страницы модпака
        self.browse = QWidget(self)
        browse_layout = QVBoxLayout(self.browse)
        browse_layout.setContentsMargins(0, 0, 0, 0)
        browse_layout.setSpacing(12)
        browse_layout.addWidget(self.status)
        browse_layout.addWidget(self.progress)
        self.list = ScrollList(theme)
        browse_layout.addWidget(self.list, 1)
        layout.addWidget(self.browse, 1)

        # страница модпака (как у модов): баннер, описание, версии
        self.detail = DetailPage(theme, compact=True)
        self.detail.back_clicked.connect(self.show_browse)
        self.detail.install_clicked.connect(self._install_specific)
        self.detail.hide()
        layout.addWidget(self.detail, 1)

        self._current_pack: Dict[str, Any] = {}
        self._offset = 0
        self.list.near_bottom.connect(self._on_near_bottom)

    def upload_local(self) -> None:
        """Загрузить свой .mrpack и установить его в новую папку версии."""
        from PyQt6.QtWidgets import QFileDialog
        if self._job is not None:
            self.status.setText("Дождитесь окончания текущей установки")
            return
        path, _ = QFileDialog.getOpenFileName(self, "Выберите модпак", "",
                                              "Modrinth pack (*.mrpack)")
        if not path:
            return
        self.progress.set_indeterminate(True)
        self.progress.show()
        bridge = PackBridge(self)
        self._job = bridge
        bridge.progress.connect(self._on_progress)
        bridge.installed.connect(self._on_installed)

        def work() -> None:
            try:
                deps = modpack.dependencies(modpack.read_index(path))
                mc = deps["minecraft"]
                loader = ("fabric" if deps["fabric"]
                          else "forge" if deps["forge"] else "vanilla")
                game_dir = os.path.join(self.root, "game",
                                        mc if loader == "vanilla" else f"{mc}-{loader}")
                os.makedirs(game_dir, exist_ok=True)
                size = max(1, modpack.plan(modpack.read_index(path)))

                def sink(done, label):
                    if not sip.isdeleted(bridge):
                        bridge.progress.emit(int(done), size, label)

                modpack.install(path, game_dir,
                                progress=dl.Progress(sink, size, "Модпак"))
            except Exception as exc:  # noqa: BLE001
                self._job = None
                self._fail(str(exc))
                return
            self._job = None
            if not sip.isdeleted(bridge):
                bridge.installed.emit({
                    "version": mc, "loader": loader, "game_dir": game_dir,
                    "title": os.path.splitext(os.path.basename(path))[0],
                    "project_id": ""})

        threading.Thread(target=work, daemon=True).start()

    # ---------- загрузка списка ----------
    def reload(self) -> None:
        self.status.setText("Загрузка...")
        self.list.clear()
        self._offset = 0
        self._load_more(reset=True)

    def _load_more(self, reset: bool = False) -> None:
        query = self.search.text().strip()
        offset = 0 if reset else self._offset
        self.list.set_loading(True)
        start(self, lambda: modrinth.search(query, "", 30, offset, "modpack"),
              lambda packs: self._on_found(packs, reset),
              self._on_load_failed)

    def _on_load_failed(self, message: str) -> None:
        self.list.set_loading(False)
        self.status.setText("Ошибка: " + message)

    def _on_found(self, packs: List[Dict[str, Any]], reset: bool = False) -> None:
        if reset:
            self.list.clear()
            self._offset = 0
        self._offset += len(packs)
        self.status.setText(f"Найдено: {self._offset}")
        cards = []
        for pack in packs:
            item = {**pack, "description": (pack.get("description") or "")[:160]}
            card = BannerCard(item, self._theme, action="install")
            card.action_clicked.connect(self.install)
            card.clicked.connect(self._open_detail)
            self.list.add(card, 184)
            cards.append((card, pack))
        self.list.set_loading(False)
        self._load_images(cards)

    def _on_near_bottom(self) -> None:
        if self.detail.isHidden():
            self._load_more()
        else:
            self.list.set_loading(False)

    # ---------- страница модпака ----------
    def show_browse(self) -> None:
        self.detail.hide()
        self.browse.show()

    def _open_detail(self, pack: Dict[str, Any]) -> None:
        self._current_pack = pack
        self.browse.hide()
        self.detail.show()
        self.detail.set_context("", "")
        self.detail.show_project(pack, [])
        start(self, lambda: self._detail_data(pack),
              lambda data: self._fill_detail(data),
              lambda err: self.detail.info.setText("Ошибка: " + err))

    def _detail_data(self, pack: Dict[str, Any]) -> Dict[str, Any]:
        project = modrinth.project(pack["id"]) or pack
        versions = modrinth.versions(pack["id"], "")
        return {"project": project, "versions": versions}

    def _fill_detail(self, data: Dict[str, Any]) -> None:
        project = data["project"]
        self.detail.show_project(project, data["versions"])
        gallery = project.get("gallery") or []
        banner = ""
        if gallery:
            banner = gallery[0].get("raw_url") or gallery[0].get("url") or ""
        icon = project.get("icon_url") or ""

        def work():
            if banner:
                download_image(banner)
            if icon:
                download_image(icon)
            return True

        def apply(_ok):
            self.detail.set_images(to_pixmap(banner, 400) if banner else None,
                                   to_pixmap(icon, 52) if icon else None)

        start(self, work, apply)

    def _install_specific(self, project: Dict[str, Any], version: Dict[str, Any]) -> None:
        self.install(project, version=version)

    def _load_images(self, cards, index: int = 0, batch: int = 8) -> None:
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
                try:
                    banner = pack.get("banner") or ""
                    icon = pack.get("icon") or ""
                    card.set_images(to_pixmap(banner, 320) if banner else None,
                                    to_pixmap(icon, 72) if icon else None)
                except RuntimeError:
                    continue
            self._load_images(cards, index + batch, batch)
        start(self, work, apply)

    # ---------- установка ----------
    def install(self, pack: Dict[str, Any],
                version: Optional[Dict[str, Any]] = None) -> None:
        if self._job is not None:
            self.status.setText("Дождитесь окончания текущей установки")
            return
        self.status.setText("Установка: " + str(pack.get("title", "")))
        self.progress.set_indeterminate(True)
        self.progress.show()

        bridge = PackBridge(self)
        self._job = bridge
        bridge.progress.connect(self._on_progress)
        bridge.installed.connect(self._on_installed)

        def work() -> None:
            try:
                data = self._do_install(pack, bridge, version)
            except Exception as exc:  # noqa: BLE001
                self._job = None
                self._fail(str(exc))
                return
            self._job = None
            if not sip.isdeleted(bridge):
                bridge.installed.emit(data)

        threading.Thread(target=work, daemon=True).start()

    def _do_install(self, pack: Dict[str, Any], bridge: PackBridge,
                    version: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if version is None:
            version = modrinth.latest_version(pack["id"], "")
        if not version:
            raise RuntimeError("Не найдено версии модпака")
        file_info = modrinth.pick_file(version)
        if not file_info:
            raise RuntimeError("В версии нет файла модпака")
        tmp_dir = os.path.join(self.root, "launcher", "tmp")
        os.makedirs(tmp_dir, exist_ok=True)
        local = os.path.join(tmp_dir, file_info.get("filename") or "pack.mrpack")
        total = int(file_info.get("size") or 1)

        def sink(done: int, label: str) -> None:
            if not sip.isdeleted(bridge):
                bridge.progress.emit(int(done), max(total, 1), label)

        dl.download(file_info["url"], local,
                    sha1=(file_info.get("hashes") or {}).get("sha1"),
                    size=file_info.get("size"),
                    progress=dl.Progress(sink, total, "Модпак"))

        deps = modpack.dependencies(modpack.read_index(local))
        mc = deps["minecraft"]
        loader = "fabric" if deps["fabric"] else "forge" if deps["forge"] else "vanilla"
        game_dir = os.path.join(self.root, "game",
                                mc if loader == "vanilla" else f"{mc}-{loader}")
        os.makedirs(game_dir, exist_ok=True)

        pack_size = max(1, modpack.plan(modpack.read_index(local)))

        def sink2(done: int, label: str) -> None:
            if not sip.isdeleted(bridge):
                bridge.progress.emit(int(done), pack_size, label)

        progress = dl.Progress(sink2, pack_size, "Модпак")
        modpack.install(local, game_dir, progress=progress)
        try:
            os.remove(local)
        except OSError:
            pass
        return {"version": mc, "loader": loader, "game_dir": game_dir,
                "title": pack.get("title", ""), "project_id": pack["id"]}

    def _on_progress(self, done: int, total: int, label: str) -> None:
        ratio = min(1.0, done / max(1, total))
        self.progress.set_indeterminate(ratio <= 0.01)
        if ratio > 0.01:
            self.progress.set_value(ratio)
        self.status.setText(f"{label} {int(ratio * 100)}%")

    def _on_installed(self, data: Dict[str, Any]) -> None:
        self.progress.hide()
        self.status.setText(f"Модпак установлен: {data.get('title', '')} "
                            f"({data.get('version', '')}, {data.get('loader', '')})")
        self.show_browse()
        self.installed.emit(data)

    def _fail(self, message: str) -> None:
        self.progress.hide()
        self.status.setText("Ошибка: " + message)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.reload_button.set_theme(theme)
        self.upload_button.set_theme(theme)
        self.chip.set_theme(theme)
        self.progress.set_theme(theme)
        self.detail.set_theme(theme)
        for widget in self.list.widgets:
            if hasattr(widget, "set_theme"):
                widget.set_theme(theme)
