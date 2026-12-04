"""Установка версии: клиент, библиотеки, нативы, ресурсы, конфиг логов."""
from __future__ import annotations

import json
import os
import shutil
import threading
from typing import Any, Callable, Dict, List, Optional

from . import download as dl
from .version import (client_jar_relative, inherits_merge, library_relative,
                      required_java_major, rules_allow)

LIBRARIES_BASE = "https://libraries.minecraft.net/"
ProgressCb = Optional[Callable[[int, int, str], None]]


def native_classifier(lib: Dict[str, Any], os_name: str = "windows", os_arch: str = "x86_64") -> Optional[str]:
    raw = (lib.get("natives") or {}).get(os_name)
    if not raw:
        return None
    return raw.replace("${arch}", "64" if os_arch == "x86_64" else "32")


def version_json_path(root: str, version_id: str) -> str:
    return os.path.join(root, "versions", version_id, f"{version_id}.json")


def load_local_version(root: str, version_id: str) -> Optional[Dict[str, Any]]:
    path = version_json_path(root, version_id)
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None
    return None


def list_installed(root: str) -> List[str]:
    versions_dir = os.path.join(root, "versions")
    if not os.path.isdir(versions_dir):
        return []
    out = []
    for name in sorted(os.listdir(versions_dir)):
        if os.path.isfile(version_json_path(root, name)):
            out.append(name)
    return out


class Installer:
    """Скачивает и подготавливает ванильную версию к запуску."""

    def __init__(self, root: str, progress: ProgressCb = None, workers: int = dl.DEFAULT_WORKERS,
                 os_name: str = "windows", os_arch: str = "x86_64"):
        self.root = os.path.abspath(root)
        self.progress = progress
        self.workers = workers
        self.os_name = os_name
        self.os_arch = os_arch
        self._cancel = False

    # ---------- пути ----------
    @property
    def libraries_dir(self) -> str:
        return os.path.join(self.root, "libraries")

    @property
    def assets_dir(self) -> str:
        return os.path.join(self.root, "assets")

    @property
    def versions_dir(self) -> str:
        return os.path.join(self.root, "versions")

    def natives_dir(self, version_id: str) -> str:
        return os.path.join(self.root, "natives", version_id)

    def game_dir(self, version_id: str) -> str:
        """Своя папка игры для каждой версии/загрузчика."""
        from .loaders import prepare_game_dir
        path = os.path.join(self.root, "game", version_id)
        return prepare_game_dir(path)

    def cancel(self) -> None:
        self._cancel = True
        dl.close_sessions(abort=True)

    def _check_cancel(self) -> None:
        if self._cancel:
            raise InterruptedError("Установка отменена")

    def _report(self, done: int, total: int, label: str) -> None:
        if self.progress:
            self.progress(done, max(total, 1), label)

    # ---------- метаданные ----------
    def resolve_meta(self, version_id: str, manifest_entry: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if manifest_entry is None:
            local = load_local_version(self.root, version_id)
            if local is not None:
                parent_id = local.get("inheritsFrom")
                if parent_id:
                    return inherits_merge(self._parent_meta(parent_id), local)
                return local
            manifest = dl.load_manifest()
            found = [v for v in manifest.get("versions") or [] if v.get("id") == version_id]
            if not found:
                raise RuntimeError(f"Версия {version_id} не найдена в манифесте")
            manifest_entry = found[0]
        meta = dl.http_get_json(manifest_entry["url"])
        parent_id = meta.get("inheritsFrom")
        if parent_id:
            meta = inherits_merge(self._parent_meta(parent_id), meta)
        return meta

    def _parent_meta(self, parent_id: str) -> Dict[str, Any]:
        """Метаданные родителя берём локально, если есть, иначе из манифеста."""
        local = load_local_version(self.root, parent_id)
        if local is not None:
            return local
        return self.resolve_meta(parent_id)

    # ---------- учёт файлов ----------
    def _library_files(self, meta: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Список {path(relative), url, sha1, size, is_native, extract}."""
        files: List[Dict[str, Any]] = []
        for lib in meta.get("libraries") or []:
            if not rules_allow(lib.get("rules"), os_name=self.os_name, os_arch=self.os_arch):
                continue
            downloads = lib.get("downloads") or {}
            artifact = downloads.get("artifact")
            if artifact and artifact.get("path"):
                files.append({
                    "path": artifact["path"],
                    "url": artifact.get("url") or LIBRARIES_BASE + artifact["path"],
                    "sha1": artifact.get("sha1"),
                    "size": artifact.get("size"),
                    "is_native": False,
                    "extract": None,
                })
            elif lib.get("name"):
                # загрузчики (Fabric) дают только maven-координаты без downloads
                relative = library_relative(lib, self.os_name, self.os_arch)[0]
                base = (lib.get("url") or LIBRARIES_BASE).rstrip("/") + "/"
                files.append({
                    "path": relative,
                    "url": base + relative,
                    "sha1": None,
                    "size": None,
                    "is_native": False,
                    "extract": None,
                })
            classifier = native_classifier(lib, self.os_name, self.os_arch)
            if not classifier:
                continue
            info = (downloads.get("classifiers") or {}).get(classifier)
            if info and info.get("path"):
                files.append({
                    "path": info["path"],
                    "url": info.get("url") or LIBRARIES_BASE + info["path"],
                    "sha1": info.get("sha1"),
                    "size": info.get("size"),
                    "is_native": True,
                    "extract": lib.get("extract") or {},
                })
            else:
                relative = library_relative(lib, self.os_name, self.os_arch)[-1]
                files.append({
                    "path": relative,
                    "url": LIBRARIES_BASE + relative,
                    "sha1": None,
                    "size": None,
                    "is_native": True,
                    "extract": lib.get("extract") or {},
                })
        return files

    # ---------- установка ----------
    def _ensure_root_assets(self, meta: Dict[str, Any], progress: Optional[dl.Progress] = None) -> None:
        """Для версий-загрузчиков ставит базовую ваниль (клиент + ресурсы)."""
        parent_id = meta.get("inheritsFrom")
        if not parent_id:
            return
        jar = os.path.join(self.versions_dir, parent_id, f"{parent_id}.jar")
        if load_local_version(self.root, parent_id) is not None and dl.file_ok(jar, None):
            return
        self._report(0, 1, f"Базовая версия {parent_id}")
        self.install(parent_id)

    def install(self, version_id: str, manifest_entry: Optional[Dict[str, Any]] = None,
                game_dir_name: str = "") -> Dict[str, Any]:
        self._cancel = False
        dl.reset_cancel()
        self._report(0, 1, "Чтение манифеста")
        meta = self.resolve_meta(version_id, manifest_entry)
        self._ensure_root_assets(meta)

        os.makedirs(os.path.join(self.versions_dir, version_id), exist_ok=True)
        # json загрузчика (готовая версия) не перезаписываем — иначе аргументы дублируются
        if manifest_entry is not None or load_local_version(self.root, version_id) is None:
            with open(version_json_path(self.root, version_id), "w", encoding="utf-8") as fh:
                json.dump(meta, fh, ensure_ascii=False, indent=2)

        client = (meta.get("downloads") or {}).get("client") or {}
        client_path = os.path.join(self.versions_dir, *client_jar_relative(meta).split("/"))
        lib_files = self._library_files(meta)

        index = meta.get("assetIndex") or {}
        index_id = index.get("id") or meta.get("assets") or version_id
        index_path = os.path.join(self.assets_dir, "indexes", f"{index_id}.json")
        objects: Dict[str, Any] = {}

        # индекс ресурсов нужен до подсчёта total
        if index.get("url"):
            if dl.file_ok(index_path, index.get("sha1"), index.get("size")):
                try:
                    with open(index_path, "r", encoding="utf-8") as fh:
                        objects = (json.load(fh).get("objects") or {})
                except (OSError, ValueError):
                    objects = {}
            else:
                index_data = dl.http_get_json(index["url"])
                objects = index_data.get("objects") or {}
                os.makedirs(os.path.dirname(index_path), exist_ok=True)
                with open(index_path, "w", encoding="utf-8") as fh:
                    json.dump(index_data, fh)
        self._check_cancel()

        # считаем сколько реально надо скачать (уже лежащее на месте не в счёт)
        def pending(dest: str, sha1: Optional[str], size: Optional[int]) -> int:
            if sha1 and dl.file_ok(dest, sha1, size):
                return 0
            return int(size or 0)

        lib_jobs: List[tuple] = []
        for item in lib_files:
            dest = os.path.join(self.libraries_dir, *item["path"].split("/"))
            lib_jobs.append((item["url"], dest, item["sha1"], item["size"]))

        asset_jobs: List[tuple] = []
        for obj in objects.values():
            hash_ = obj.get("hash")
            if not hash_:
                continue
            dest = os.path.join(self.assets_dir, "objects", hash_[:2], hash_)
            asset_jobs.append((f"{dl.RESOURCES_URL}/{hash_[:2]}/{hash_}", dest, hash_, obj.get("size")))

        client_bytes = pending(client_path, client.get("sha1"), client.get("size")) if client.get("url") else 0
        lib_bytes = sum(pending(d, s, z) for _u, d, s, z in lib_jobs)
        asset_bytes = sum(pending(d, s, z) for _u, d, s, z in asset_jobs)
        total = max(client_bytes + lib_bytes + asset_bytes, 1)

        totalizer = dl.Totalizer(self.progress, total)
        client_stage = totalizer.register("Клиент")
        lib_stage = totalizer.register("Библиотеки")
        asset_stage = totalizer.register("Ресурсы")

        # клиент
        totalizer.emit("Клиент")
        if client.get("url"):
            already = int(client.get("size") or 0) - client_bytes
            if already > 0:
                client_stage.skip(already)
            dl.download(client["url"], client_path, sha1=client.get("sha1"),
                        size=client.get("size"), progress=client_stage.progress())
        self._check_cancel()

        # уже лежащее на диске учитываем сразу, а не в конце
        lib_stage.skip(sum(int(z or 0) for _u, d, s, z in lib_jobs) - lib_bytes)
        asset_stage.skip(sum(int(z or 0) for _u, d, s, z in asset_jobs) - asset_bytes)

        def job(url: str, dest: str, sha1: Optional[str], size: Optional[int], progress: dl.Progress):
            def run() -> None:
                dl.download(url, dest, sha1=sha1, size=size, progress=progress)
            return run

        lib_progress = lib_stage.progress()
        asset_progress = asset_stage.progress()
        tasks: List[Callable[[], None]] = []
        tasks.extend(job(u, d, s, z, lib_progress) for u, d, s, z in lib_jobs)
        tasks.extend(job(u, d, s, z, asset_progress) for u, d, s, z in asset_jobs)
        totalizer.emit("Библиотеки и ресурсы")
        dl.parallel(tasks, workers=self.workers)
        self._check_cancel()

        # нативы
        natives_target = self.natives_dir(version_id)
        if os.path.isdir(natives_target):
            shutil.rmtree(natives_target, ignore_errors=True)
        native_items = [{
            "path": os.path.join(self.libraries_dir, *item["path"].split("/")),
            "exclude": (item["extract"] or {}).get("exclude") or [],
        } for item in lib_files if item["is_native"]]
        dl.extract_natives(native_items, natives_target)

        # конфиг логирования
        log_config = None
        logging_cfg = (meta.get("logging") or {}).get("client") or {}
        info = logging_cfg.get("file") or {}
        if info.get("url"):
            dest = os.path.join(self.assets_dir, "log_configs", info.get("id") or "client.xml")
            try:
                dl.download(info["url"], dest, sha1=info.get("sha1"), size=info.get("size"))
                log_config = dest
            except Exception:  # noqa: BLE001
                log_config = None

        # виртуальные ресурсы для старых версий
        assets_root = self.assets_dir
        if (meta.get("assetIndex") or {}).get("id") and objects:
            try:
                with open(index_path, "r", encoding="utf-8") as fh:
                    virtual = bool(json.load(fh).get("virtual"))
            except (OSError, ValueError):
                virtual = False
            if virtual:
                assets_root = self._materialize_virtual(index_id, objects)

        classpath = [client_path] + [
            os.path.join(self.libraries_dir, *item["path"].split("/"))
            for item in lib_files if not item["is_native"]
        ]
        missing = [p for p in classpath if not os.path.isfile(p)]
        if missing:
            raise RuntimeError("Не хватает файлов: " + ", ".join(os.path.basename(p) for p in missing[:5]))

        self._report(total, total, "Готово")
        return {
            "meta": meta,
            "classpath": classpath,
            "natives_dir": natives_target,
            "game_dir": self.game_dir(game_dir_name or version_id),
            "assets_dir": assets_root,
            "log_config": log_config,
            "java_major": required_java_major(meta),
        }

    def _materialize_virtual(self, index_id: str, objects: Dict[str, Any]) -> str:
        target = os.path.join(self.assets_dir, "virtual", index_id)
        for name, obj in objects.items():
            src = os.path.join(self.assets_dir, "objects", obj["hash"][:2], obj["hash"])
            dest = os.path.join(target, *name.split("/"))
            if os.path.isfile(dest) or not os.path.isfile(src):
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            try:
                os.link(src, dest)
            except OSError:
                shutil.copyfile(src, dest)
        return target
