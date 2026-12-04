"""Модпаки Modrinth в формате .mrpack: индекс, файлы, overrides."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import zipfile
from typing import Any, Dict, List, Optional

from . import download as dl
from . import modrinth

INDEX_NAME = "modrinth.index.json"
OVERRIDE_DIRS = ("overrides", "client-overrides")


def read_index(path: str) -> Dict[str, Any]:
    """Читает modrinth.index.json из .mrpack."""
    with zipfile.ZipFile(path) as zf:
        with zf.open(INDEX_NAME) as fh:
            data = json.loads(fh.read().decode("utf-8"))
    if not isinstance(data, dict):
        raise RuntimeError("Некорректный индекс модпака")
    return data


def dependencies(index: Dict[str, Any]) -> Dict[str, str]:
    """Возвращает игру и загрузчик из зависимостей индекса."""
    deps = index.get("dependencies") or {}
    fabric = deps.get("fabric-loader") or ""
    forge = deps.get("forge") or ""
    quilt = deps.get("quilt-loader") or ""
    return {
        "minecraft": deps.get("minecraft") or "",
        "fabric": fabric,
        "forge": forge,
        "quilt": quilt,
    }


def _safe_relpath(path: str) -> bool:
    """Отклоняет абсолютные пути, '..' и буквы диска."""
    if not path or path.startswith(("/", "\\")):
        return False
    if ":" in path.split("/", 1)[0]:
        return False
    parts = path.replace("\\", "/").split("/")
    return all(part not in ("", ".", "..") for part in parts)


def client_files(index: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Файлы, нужные клиенту: есть ссылка, безопасный путь, env.client != unsupported."""
    out = []
    for entry in index.get("files") or []:
        env = entry.get("env") or {}
        if (env.get("client") or "required") == "unsupported":
            continue
        path = entry.get("path") or ""
        if not _safe_relpath(path):
            continue
        downloads = entry.get("downloads") or []
        if not downloads:
            continue
        out.append({
            "path": path,
            "url": downloads[0],
            "sha1": (entry.get("hashes") or {}).get("sha1") or None,
            "size": entry.get("fileSize"),
        })
    return out


def plan(index: Dict[str, Any]) -> int:
    """Суммарный размер клиентских файлов для прогресс-бара."""
    return sum(int(f.get("size") or 0) for f in client_files(index))


def _extract_overrides(pack_path: str, game_dir: str) -> None:
    """Распаковывает overrides/ и client-overrides/ в папку игры."""
    os.makedirs(game_dir, exist_ok=True)
    with zipfile.ZipFile(pack_path) as zf:
        for name in zf.namelist():
            parts = name.replace("\\", "/").split("/", 1)
            if len(parts) != 2 or parts[0] not in OVERRIDE_DIRS:
                continue
            relative = parts[1]
            if not relative or not _safe_relpath(relative):
                continue
            target = os.path.join(game_dir, *relative.split("/"))
            if name.endswith("/"):
                os.makedirs(target, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with zf.open(name) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)


def install(pack_path: str, game_dir: str,
            progress: Optional[dl.Progress] = None,
            log=None) -> Dict[str, str]:
    """Ставит модпак в game_dir: файлы по путям + overrides. Возвращает зависимости."""
    index = read_index(pack_path)
    files = client_files(index)
    os.makedirs(game_dir, exist_ok=True)
    for entry in files:
        dest = os.path.join(game_dir, *entry["path"].split("/"))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if progress is not None:
            progress.label = os.path.basename(entry["path"])
        dl.download(entry["url"], dest, sha1=entry["sha1"],
                    size=entry["size"], progress=progress)
    _extract_overrides(pack_path, game_dir)
    return dependencies(index)


def install_project(project_id: str, game_dir: str, game_version: str = "",
                    progress: Optional[dl.Progress] = None,
                    log=None) -> Dict[str, str]:
    """Скачивает последний .mrpack проекта Modrinth и устанавливает его."""
    version = modrinth.latest_version(project_id, game_version)
    if not version:
        raise RuntimeError("Не найдено версии модпака")
    file_info = modrinth.pick_file(version)
    if not file_info:
        raise RuntimeError("В версии нет файла модпака")
    os.makedirs(game_dir, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="m3mc_pack_")
    try:
        pack_path = os.path.join(tmp, file_info.get("filename") or "pack.mrpack")
        if log:
            log("Загрузка модпака: " + os.path.basename(pack_path))
        dl.download(file_info["url"], pack_path,
                    sha1=(file_info.get("hashes") or {}).get("sha1"),
                    size=file_info.get("size"), progress=progress)
        return install(pack_path, game_dir, progress=progress, log=log)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
