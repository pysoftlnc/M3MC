"""Сборка командной строки java для запуска клиента."""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from .version import flatten_arguments, substitute

LAUNCHER_NAME = "M3MC"
LAUNCHER_VERSION = "1.0"


def asset_url(hash_: str) -> "tuple[str, str]":
    """URL объекта ресурса и путь относительно assets/objects."""
    prefix = hash_[:2]
    return f"https://resources.download.minecraft.net/{prefix}/{hash_}", f"{prefix}/{hash_}"


def build_command(
    version: Dict[str, Any],
    *,
    java: str,
    classpath: List[str],
    natives_dir: str,
    game_dir: str,
    assets_dir: str,
    player: str,
    uuid: str,
    ram_mb: int = 2048,
    extra_jvm: Optional[List[str]] = None,
    log_config: Optional[str] = None,
    library_directory: Optional[str] = None,
    os_name: str = "windows",
    os_arch: str = "x86_64",
    features: Optional[Dict[str, bool]] = None,
    width: Optional[int] = None,
    height: Optional[int] = None,
) -> List[str]:
    """Собирает полную команду запуска клиента по metadata версии."""
    version_id = version["id"]
    assets_id = (version.get("assetIndex") or {}).get("id") or version.get("assets") or version_id
    if features is None:
        features = {}
    if width and height:
        features = {**features, "has_custom_resolution": True}

    mapping = {
        "auth_player_name": player,
        "auth_uuid": uuid,
        "auth_access_token": "0",
        "auth_session": f"token:0:{uuid}",
        "user_type": "legacy",
        "user_properties": "{}",
        "version_name": version_id,
        "version_type": version.get("type", "release"),
        "game_directory": game_dir,
        "assets_root": assets_dir,
        "game_assets": assets_dir,
        "assets_index_name": assets_id,
        "natives_directory": natives_dir,
        "launcher_name": LAUNCHER_NAME,
        "launcher_version": LAUNCHER_VERSION,
        "classpath": os.pathsep.join(classpath),
        "classpath_separator": os.pathsep,
        "library_directory": library_directory or os.path.join(game_dir, "libraries"),
        "resolution_width": str(width or 0),
        "resolution_height": str(height or 0),
        "clientid": "",
        "auth_xuid": "",
        "quickPlayPath": "",
    }
    rule_kwargs = {"os_name": os_name, "os_arch": os_arch, "features": features}

    cmd: List[str] = [java, f"-Xmx{int(ram_mb)}M", "-Xms512M"]
    arguments = version.get("arguments") or {}

    # log4j 2 трактует значение как URL: обычный путь "C:\..." даёт
    # "unknown protocol: c", поэтому передаём file:// URI.
    log_arg = None
    if log_config:
        try:
            from pathlib import Path
            log_arg = "-Dlog4j.configurationFile=" + Path(log_config).resolve().as_uri()
        except Exception:  # noqa: BLE001
            log_arg = "-Dlog4j.configurationFile=" + log_config

    jvm_args = flatten_arguments(arguments.get("jvm") or [], **rule_kwargs)
    if jvm_args:
        if log_arg:
            cmd.append(log_arg)
        cmd.extend(substitute(arg, mapping) for arg in jvm_args)
    else:
        if log_arg:
            cmd.append(log_arg)
        cmd.extend([f"-Djava.library.path={natives_dir}", "-cp", mapping["classpath"]])

    if extra_jvm:
        cmd.extend(extra_jvm)

    cmd.append(version["mainClass"])

    game_args = flatten_arguments(arguments.get("game") or [], **rule_kwargs)
    if game_args:
        cmd.extend(substitute(arg, mapping) for arg in game_args)
    else:
        legacy = version.get("minecraftArguments") or ""
        cmd.extend(substitute(arg, mapping) for arg in legacy.split())
    return cmd
