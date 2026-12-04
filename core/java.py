"""Поиск и разбор локальных установок Java."""
from __future__ import annotations

import glob
import os
import re
import subprocess
from typing import Dict, List, Optional

_VERSION_RE = re.compile(r'version "(?:(\d+)\.)?(\d+)', re.IGNORECASE)


def parse_java_version(output: str) -> Optional[int]:
    """Возвращает major-версию из вывода `java -version` (1.8.0_491 -> 8)."""
    match = _VERSION_RE.search(output or "")
    if not match:
        return None
    first, second = match.group(1), match.group(2)
    if first == "1" or first is None:
        return int(second)
    return int(first)


def java_version_of(java_exe: str) -> Optional[int]:
    try:
        proc = subprocess.run(
            [java_exe, "-version"],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        return None
    return parse_java_version((proc.stderr or "") + (proc.stdout or ""))


def _candidate_dirs() -> List[str]:
    if os.name != "nt":
        return ["/usr/lib/jvm/*", "/Library/Java/JavaVirtualMachines/*/Contents/Home"]
    roots = [
        r"C:\Program Files\Java\*",
        r"C:\Program Files\Eclipse Adoptium\*",
        r"C:\Program Files\Microsoft\*",
        r"C:\Program Files\Amazon Corretto\*",
        r"C:\Program Files\Zulu\*",
        r"C:\Program Files\BellSoft\*",
        r"C:\Program Files (x86)\Java\*",
        r"C:\Program Files (x86)\Eclipse Adoptium\*",
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "*"),
        os.path.join(os.environ.get("APPDATA", ""), ".minecraft", "runtime", "*", "*"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Packages", "*", "LocalState", "runtime", "*", "*"),
    ]
    return roots


def detect_installs() -> List[Dict[str, object]]:
    """Ищет java.exe в стандартных местах. Возвращает список {name, path, major}."""
    found: Dict[str, Dict[str, object]] = {}
    candidates: List[str] = []

    for pattern in _candidate_dirs():
        for base in glob.glob(pattern):
            for exe in (os.path.join(base, "bin", "java.exe"),
                        os.path.join(base, "Contents", "Home", "bin", "java"),
                        os.path.join(base, "bin", "java")):
                if os.path.isfile(exe):
                    candidates.append(exe)

    for exe in candidates:
        key = os.path.normcase(os.path.realpath(exe))
        if key in found:
            continue
        major = java_version_of(exe)
        if major is None:
            continue
        found[key] = {"name": os.path.basename(os.path.dirname(os.path.dirname(exe))), "path": exe, "major": major}

    installs = sorted(found.values(), key=lambda item: (-int(item["major"]), str(item["name"]).lower()))
    return installs


def pick_java(installs: List[Dict[str, object]], required: int, override: Optional[str] = None) -> Optional[Dict[str, object]]:
    """Выбирает java не ниже требуемой версии (ближайшую подходящую)."""
    if override:
        for item in installs:
            if os.path.normcase(item["path"]) == os.path.normcase(override):
                return item
        return {"name": os.path.basename(os.path.dirname(os.path.dirname(override))), "path": override,
                "major": java_version_of(override)}
    suitable = [item for item in installs if int(item["major"]) >= required]
    if not suitable:
        return None
    return min(suitable, key=lambda item: int(item["major"]))
