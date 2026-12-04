"""Сборки-инстансы: имя, иконка, версия игры, загрузчик и его версия."""
from __future__ import annotations

import json
import os
import time
import uuid
from typing import Any, Dict, List, Optional

FILENAME = "instances.json"


def _path(root: str) -> str:
    return os.path.join(root, "launcher", FILENAME)


def load(root: str) -> List[Dict[str, Any]]:
    try:
        with open(_path(root), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
    except (OSError, ValueError):
        pass
    return []


def _save(root: str, items: List[Dict[str, Any]]) -> None:
    os.makedirs(os.path.join(root, "launcher"), exist_ok=True)
    with open(_path(root), "w", encoding="utf-8") as fh:
        json.dump(items, fh, ensure_ascii=False, indent=2)


def get(root: str, instance_id: str) -> Optional[Dict[str, Any]]:
    for item in load(root):
        if item.get("id") == instance_id:
            return item
    return None


def create(root: str, *, name: str, icon: str, mc: str, loader: str = "vanilla",
           loader_version: str = "") -> Dict[str, Any]:
    name = (name or "").strip()
    if not name:
        raise ValueError("Название сборки не может быть пустым")
    if loader == "vanilla":
        loader_version = ""
    item = {
        "id": uuid.uuid4().hex,
        "name": name,
        "icon": (icon or "").strip()[:8],
        "mc": (mc or "").strip(),
        "loader": loader or "vanilla",
        "loader_version": (loader_version or "").strip(),
        "created": time.time(),
    }
    items = load(root)
    items.append(item)
    _save(root, items)
    return item


def update(root: str, instance_id: str, **fields: Any) -> Optional[Dict[str, Any]]:
    items = load(root)
    for item in items:
        if item.get("id") == instance_id:
            allowed = ("name", "icon", "mc", "loader", "loader_version")
            for key, value in fields.items():
                if key in allowed:
                    item[key] = value
            if item.get("loader") == "vanilla":
                item["loader_version"] = ""
            _save(root, items)
            return item
    return None


def delete(root: str, instance_id: str) -> None:
    items = [item for item in load(root) if item.get("id") != instance_id]
    _save(root, items)


def game_dir_name(instance: Dict[str, Any]) -> str:
    mc = instance.get("mc") or ""
    loader = instance.get("loader") or "vanilla"
    return mc if loader == "vanilla" else f"{mc}-{loader}"
