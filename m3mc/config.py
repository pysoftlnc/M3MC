"""Настройки лаунчера: хранение в JSON рядом с игровыми данными."""
from __future__ import annotations

import json
import os
from typing import Any, Dict

from .paths import default_root


class Settings:
    DEFAULTS: Dict[str, Any] = {
        "root": "",
        "player": "Steve",
        "ram_mb": 2048,
        "seed": "#6750A4",
        "dark": True,
        "java_path": "",
        "workers": 16,
        "show_snapshots": False,
        "animate_blobs": True,
        "last_version": "",
        "width": 1280,
        "height": 720,
    }

    def __init__(self, root: str = None):
        self.root = root or default_root()
        self.path = os.path.join(self.root, "launcher", "settings.json")
        self.data: Dict[str, Any] = dict(self.DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                stored = json.load(fh)
            if isinstance(stored, dict):
                # ключ root в файле не должен перетирать выбранный корень
                self.data.update({k: v for k, v in stored.items()
                                  if k in self.DEFAULTS and k != "root"})
        except (OSError, ValueError):
            pass

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, ensure_ascii=False, indent=2)

    def __getattr__(self, item: str) -> Any:
        if item in self.DEFAULTS:
            data = self.__dict__.get("data")
            if data is None:
                return self.DEFAULTS[item]
            if item == "root":
                return self.__dict__.get("root", "")
            return data.get(item, self.DEFAULTS[item])
        raise AttributeError(item)

    def set(self, key: str, value: Any, *, save: bool = True) -> None:
        if key not in self.DEFAULTS:
            raise KeyError(key)
        self.data[key] = value
        if key == "root" and value:
            # корень меняется вместе с путём к файлу настроек
            self.root = value
            self.path = os.path.join(value, "launcher", "settings.json")
        if save:
            self.save()
