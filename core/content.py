"""Установленные моды и ресурспаки: список, включение, удаление, обновления."""
from __future__ import annotations

import json
import os
import shutil
from typing import Any, Dict, List, Optional

from . import modrinth

DISABLED_SUFFIX = ".disabled"
MANIFEST = ".m3mc_installed.json"


def _manifest_path(game_dir: str) -> str:
    return os.path.join(game_dir, MANIFEST)


def load_manifest(game_dir: str) -> Dict[str, Any]:
    try:
        with open(_manifest_path(game_dir), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_manifest(game_dir: str, data: Dict[str, Any]) -> None:
    os.makedirs(game_dir, exist_ok=True)
    with open(_manifest_path(game_dir), "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


def remember(game_dir: str, filename: str, *, project_id: str, title: str,
             game_version: str, loader: str, kind: str) -> None:
    """Запоминаем происхождение файла, чтобы уметь обновлять."""
    data = load_manifest(game_dir)
    data[filename] = {
        "project_id": project_id, "title": title,
        "game_version": game_version, "loader": loader, "kind": kind,
    }
    save_manifest(game_dir, data)


def kind_dir(game_dir: str, kind: str) -> str:
    return os.path.join(game_dir, "resourcepacks" if kind == "resourcepack" else "mods")


def list_installed(game_dir: str, kind: str) -> List[Dict[str, Any]]:
    """Файлы в mods/ или resourcepacks/ с признаком включённости."""
    folder = kind_dir(game_dir, kind)
    if not os.path.isdir(folder):
        return []
    manifest = load_manifest(game_dir)
    out = []
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            continue
        disabled = name.endswith(DISABLED_SUFFIX)
        clean = name[: -len(DISABLED_SUFFIX)] if disabled else name
        if not clean.lower().endswith((".jar", ".zip")):
            continue
        meta = manifest.get(name) or manifest.get(clean) or {}
        out.append({
            "filename": clean,
            "path": path,
            "enabled": not disabled,
            "size": os.path.getsize(path),
            "project_id": meta.get("project_id", ""),
            "title": meta.get("title") or clean.rsplit(".", 1)[0],
            "kind": kind,
        })
    return out


def toggle(game_dir: str, kind: str, filename: str, enabled: bool) -> str:
    """enabled=True — файл активен, False — переименован в .disabled."""
    folder = kind_dir(game_dir, kind)
    active = os.path.join(folder, filename)
    disabled = os.path.join(folder, filename + DISABLED_SUFFIX)

    if enabled:
        if os.path.isfile(active):
            return active
        if os.path.isfile(disabled):
            os.replace(disabled, active)
            _rename_manifest(game_dir, filename + DISABLED_SUFFIX, filename)
            return active
        return active

    if os.path.isfile(disabled):
        return disabled
    if os.path.isfile(active):
        os.replace(active, disabled)
        _rename_manifest(game_dir, filename, filename + DISABLED_SUFFIX)
        return disabled
    return disabled


def _rename_manifest(game_dir: str, old: str, new: str) -> None:
    manifest = load_manifest(game_dir)
    if old in manifest:
        manifest[new] = manifest.pop(old)
        save_manifest(game_dir, manifest)


def delete(game_dir: str, kind: str, filename: str) -> None:
    folder = kind_dir(game_dir, kind)
    for name in (filename, filename + DISABLED_SUFFIX):
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            try:
                os.remove(path)
            except OSError:
                pass
    manifest = load_manifest(game_dir)
    for name in (filename, filename + DISABLED_SUFFIX):
        manifest.pop(name, None)
    save_manifest(game_dir, manifest)


def outdated(game_dir: str, kind: str, game_version: str, loader: str) -> List[Dict[str, Any]]:
    """Файлы, у которых на Modrinth есть более новая версия под те же параметры."""
    result = []
    for item in list_installed(game_dir, kind):
        pid = item.get("project_id")
        if not pid:
            continue
        try:
            newest = modrinth.latest_version(pid, game_version, loader)
        except Exception:  # noqa: BLE001
            continue
        if not newest:
            continue
        newest_file = modrinth.pick_file(newest) or {}
        newest_name = (newest_file.get("filename") or "").lower()
        if newest_name and newest_name != item["filename"].lower():
            result.append({**item, "new_version": newest, "new_filename": newest_file.get("filename")})
    return result


def update_item(game_dir: str, kind: str, item: Dict[str, Any],
                progress=None) -> str:
    """Скачивает новую версию вместо старой."""
    newest = item.get("new_version")
    if not newest:
        raise RuntimeError("Нет данных об обновлении")
    dest = modrinth.install_version(newest, kind_dir(game_dir, kind), progress)
    delete(game_dir, kind, item["filename"])
    remember(game_dir, os.path.basename(dest),
             project_id=item.get("project_id", ""), title=item.get("title", ""),
             game_version="", loader="", kind=kind)
    return dest
