"""Загрузчики модов: Fabric и Forge (настоящая установка)."""
from __future__ import annotations

import json
import os
import subprocess
from typing import Any, Callable, Dict, List, Optional

import requests

from . import download as dl

FABRIC_META = "https://meta.fabricmc.net/v2"
FORGE_PROMOS = "https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json"
FORGE_MAVEN = "https://maven.minecraftforge.net/net/minecraftforge/forge"
UA = "M3MC/1.3 (Minecraft launcher)"


def _json(url: str, timeout: int = 25) -> Any:
    resp = requests.get(url, headers={"User-Agent": UA}, timeout=timeout)
    try:
        resp.raise_for_status()
        return resp.json()
    finally:
        resp.close()


# ---------- Fabric ----------
def fabric_loader_version(game_version: str) -> Optional[str]:
    for item in _json(f"{FABRIC_META}/versions/loader/{game_version}") or []:
        if item.get("loader", {}).get("stable"):
            return item["loader"]["version"]
    return None


def loader_versions(game_version: str, loader: str) -> List[str]:
    """Список доступных версий загрузчика (для выбора в UI). Пусто — не удалось."""
    try:
        if loader == "fabric":
            data = _json(f"{FABRIC_META}/versions/loader/{game_version}") or []
            return [item.get("loader", {}).get("version") for item in data
                    if item.get("loader", {}).get("version")]
        if loader == "forge":
            promos = _json(FORGE_PROMOS).get("promos") or {}
            out = []
            for key in (f"{game_version}-recommended", f"{game_version}-latest"):
                value = promos.get(key)
                if value and value not in out:
                    out.append(value)
            return out
    except Exception:  # noqa: BLE001
        return []
    return []


def fabric_meta(game_version: str, loader_version: Optional[str] = None) -> Dict[str, Any]:
    loader = loader_version or fabric_loader_version(game_version)
    if not loader:
        raise RuntimeError(f"Fabric не поддерживает {game_version}")
    meta = _json(f"{FABRIC_META}/versions/loader/{game_version}/{loader}/profile/json")
    if not meta.get("id"):
        raise RuntimeError("Пустой профиль Fabric")
    return meta


def install_fabric(root: str, game_version: str, loader_version: Optional[str] = None) -> str:
    """Пишет профиль Fabric в versions/<id>. Возвращает id версии."""
    meta = fabric_meta(game_version, loader_version)
    version_id = meta["id"]
    target = os.path.join(root, "versions", version_id)
    os.makedirs(target, exist_ok=True)
    with open(os.path.join(target, f"{version_id}.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)
    return version_id


# ---------- Forge ----------
def forge_version(game_version: str) -> Optional[str]:
    promos = _json(FORGE_PROMOS).get("promos") or {}
    return promos.get(f"{game_version}-recommended") or promos.get(f"{game_version}-latest")


def forge_version_id(game_version: str, forge_ver: str) -> str:
    return f"{game_version}-forge-{forge_ver}"


def ensure_profiles(root: str) -> None:
    """Forge-инсталлятор требует наличия launcher_profiles.json."""
    os.makedirs(root, exist_ok=True)
    path = os.path.join(root, "launcher_profiles.json")
    if not os.path.isfile(path):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"profiles": {}, "settings": {}, "version": 3, "clientToken": ""}, fh)


def install_forge(root: str, game_version: str, java: str, forge_ver: Optional[str] = None,
                  log: Optional[Callable[[str], None]] = None,
                  progress: Optional[dl.Progress] = None) -> str:
    """Скачивает installer.jar и ставит Forge в root. Возвращает id версии."""
    ver = forge_ver or forge_version(game_version)
    if not ver:
        raise RuntimeError(f"Forge не поддерживает {game_version}")
    version_id = forge_version_id(game_version, ver)
    target_json = os.path.join(root, "versions", version_id, f"{version_id}.json")
    if os.path.isfile(target_json):
        return version_id

    ensure_profiles(root)
    cache = os.path.join(root, "launcher", "installers")
    os.makedirs(cache, exist_ok=True)
    jar = os.path.join(cache, f"forge-{game_version}-{ver}-installer.jar")
    url = f"{FORGE_MAVEN}/{game_version}-{ver}/forge-{game_version}-{ver}-installer.jar"
    if log:
        log(f"Загрузка Forge {ver} для {game_version}")
    dl.download(url, jar, progress=progress)

    if log:
        log("Запуск инсталлятора Forge (может занять минуту)")
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    proc = subprocess.run(
        [java, "-jar", jar, "--installClient", root],
        capture_output=True, text=True, timeout=1800, creationflags=creationflags,
    )
    if proc.returncode != 0 or not os.path.isfile(target_json):
        tail = ((proc.stdout or "") + (proc.stderr or "")).strip().splitlines()[-6:]
        raise RuntimeError("Forge не установился: " + " | ".join(tail))
    if log:
        log(f"Forge {ver} установлен")
    return version_id


# ---------- общее ----------
LOADERS = [
    {"label": "Vanilla (без модов)", "value": "vanilla"},
    {"label": "Fabric", "value": "fabric"},
    {"label": "Forge", "value": "forge"},
]


def game_subdirs() -> List[str]:
    """Стандартные папки, которые игрок ожидает увидеть."""
    return ["mods", "logs", "resourcepacks", "shaderpacks", "saves", "config", "screenshots", "crash-reports"]


def prepare_game_dir(path: str) -> str:
    """Создаёт папку игры со стандартными подпапками."""
    os.makedirs(path, exist_ok=True)
    for name in game_subdirs():
        os.makedirs(os.path.join(path, name), exist_ok=True)
    options = os.path.join(path, "options.txt")
    if not os.path.isfile(options):
        with open(options, "w", encoding="utf-8") as fh:
            fh.write("version:19133\nlang:ru_ru\n")
    return path
