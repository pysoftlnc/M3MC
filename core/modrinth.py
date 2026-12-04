"""Modrinth API: поиск и скачивание ресурспаков (текстур-паков)."""
from __future__ import annotations

import os
from typing import Any, Callable, Dict, List, Optional

from . import download as dl

API = "https://api.modrinth.com/v2"
USER_AGENT = "M3MC/1.2 (github.com/m3mc)"


def _get(url: str, params: Optional[Dict[str, Any]] = None) -> Any:
    import requests

    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    resp = requests.get(url, params=params, headers=headers, timeout=25)
    try:
        resp.raise_for_status()
        return resp.json()
    finally:
        resp.close()


def search_resourcepacks(query: str = "", game_version: str = "", limit: int = 20,
                         offset: int = 0) -> List[Dict[str, Any]]:
    """Ищет ресурспаки. game_version вида '1.20.1' или '' для всех."""
    facets = [["project_type:resourcepack"]]
    if game_version:
        facets.append([f"versions:{game_version}"])
    data = _get(f"{API}/search", {
        "query": query, "limit": limit, "offset": offset,
        "facets": __import__("json").dumps(facets),
        "index": "downloads",
    })
    hits = []
    for hit in data.get("hits") or []:
        hits.append({
            "id": hit.get("project_id") or hit.get("slug"),
            "slug": hit.get("slug", ""),
            "title": hit.get("title", ""),
            "description": hit.get("description", ""),
            "downloads": int(hit.get("downloads") or 0),
            "icon": hit.get("icon_url") or "",
            "versions": hit.get("versions") or [],
        })
    return hits


def project(project_id: str) -> Dict[str, Any]:
    """Полная карточка проекта: иконка, галерея, лоадеры, версии игры."""
    return _get(f"{API}/project/{project_id}") or {}


def search(query: str = "", game_version: str = "", limit: int = 20,
           offset: int = 0, project_type: str = "mod", loader: str = "") -> List[Dict[str, Any]]:
    """Поиск модов или ресурспаков с иконками и баннерами."""
    facets = [[f"project_type:{project_type}"]]
    if game_version:
        facets.append([f"versions:{game_version}"])
    if loader and loader != "vanilla":
        facets.append([f"categories:{loader}"])
    data = _get(f"{API}/search", {
        "query": query, "limit": limit, "offset": offset,
        "facets": __import__("json").dumps(facets), "index": "downloads",
    })
    hits = []
    for hit in data.get("hits") or []:
        gallery = hit.get("gallery") or []
        hits.append({
            "id": hit.get("project_id") or hit.get("slug"),
            "slug": hit.get("slug", ""),
            "title": hit.get("title", ""),
            "description": hit.get("description", ""),
            "downloads": int(hit.get("downloads") or 0),
            "icon": hit.get("icon_url") or "",
            "banner": (gallery[0] if gallery else "") or hit.get("icon_url") or "",
            "versions": hit.get("versions") or [],
            "type": project_type,
        })
    return hits


def versions(project_id: str, game_version: str = "", loader: str = "") -> List[Dict[str, Any]]:
    """Версии проекта с фильтром по версии игры и загрузчику."""
    import json as _json
    params: Dict[str, Any] = {}
    if game_version:
        params["game_versions"] = _json.dumps([game_version])
    if loader and loader != "vanilla":
        params["loaders"] = _json.dumps([loader])
    return _get(f"{API}/project/{project_id}/version", params or None) or []


def dependency_ids(version: Dict[str, Any]) -> List[str]:
    """id проектов, от которых зависит версия (только required)."""
    out = []
    for dep in version.get("dependencies") or []:
        if dep.get("dependency_type") != "required":
            continue
        pid = dep.get("project_id")
        if pid and pid not in out:
            out.append(pid)
    return out


def resolve_dependencies(version: Dict[str, Any], game_version: str,
                         loader: str) -> List[Dict[str, Any]]:
    """Подбирает конкретные файлы обязательных зависимостей."""
    result = []
    for pid in dependency_ids(version):
        try:
            options = versions(pid, game_version, loader)
            info = project(pid)
        except Exception:  # noqa: BLE001
            continue
        if not options:
            continue
        result.append({
            "id": pid,
            "title": info.get("title", pid),
            "icon": info.get("icon_url") or "",
            "description": (info.get("description") or "")[:120],
            "version": options[0],
        })
    return result


def install_version(version: Dict[str, Any], target_dir: str,
                    progress: Optional[dl.Progress] = None) -> str:
    """Скачивает конкретный файл версии в папку (mods/resourcepacks)."""
    file_info = pick_file(version)
    if not file_info:
        raise RuntimeError("У версии нет файлов")
    os.makedirs(target_dir, exist_ok=True)
    filename = file_info.get("filename") or "download.zip"
    dest = os.path.join(target_dir, filename)
    hashes = file_info.get("hashes") or {}
    dl.download(file_info["url"], dest, sha1=hashes.get("sha1"),
                size=file_info.get("size"), progress=progress)
    return dest


def latest_version(project_id: str, game_version: str = "", loader: str = "",
                   channel: str = "any") -> Optional[Dict[str, Any]]:
    """Самая свежая подходящая версия."""
    options = versions(project_id, game_version, loader)
    if channel == "release":
        releases = [v for v in options if v.get("version_type") == "release"]
        options = releases or options
    return options[0] if options else None


def project_versions(project_id: str, game_version: str = "") -> List[Dict[str, Any]]:
    return versions(project_id, game_version)


def pick_file(version: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Выбирает основной .zip файл версии."""
    files = version.get("files") or []
    primary = [f for f in files if f.get("primary")]
    candidates = primary or files
    for item in candidates:
        name = (item.get("filename") or "").lower()
        if name.endswith(".zip"):
            return item
    return candidates[0] if candidates else None


def install(project: Dict[str, Any], game_dir: str, game_version: str = "",
            progress: Optional[dl.Progress] = None) -> str:
    """Скачивает ресурспак в <game_dir>/resourcepacks. Возвращает путь."""
    target_dir = os.path.join(game_dir, "resourcepacks")
    os.makedirs(target_dir, exist_ok=True)

    versions = project_versions(project["id"], game_version)
    if not versions:
        raise RuntimeError(f"Нет файлов для {project.get('title', project['id'])}")
    chosen = versions[0]
    file_info = pick_file(chosen)
    if not file_info:
        raise RuntimeError("У версии нет файлов")

    filename = file_info.get("filename") or f"{project.get('slug') or project['id']}.zip"
    dest = os.path.join(target_dir, filename)
    hashes = file_info.get("hashes") or {}
    dl.download(file_info["url"], dest, sha1=hashes.get("sha1"),
                size=file_info.get("size"), progress=progress)
    return dest
