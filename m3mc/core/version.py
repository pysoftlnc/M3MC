"""Разбор version metadata: правила, библиотеки, наследование, java-требования."""
from __future__ import annotations

import os
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

MAVEN_RE = re.compile(r"^\[?[\w.\-]+:[\w.\-]+(?::[\w.\-]+)?:[\w.\-${}]+(?::\w[\w.\-]+)?\]?$")


def rules_allow(
    rules: Optional[Sequence[Dict[str, Any]]],
    *,
    os_name: str = None,
    os_arch: str = None,
    os_version: str = "",
    features: Optional[Dict[str, bool]] = None,
) -> bool:
    """Возвращает True, если набор правил пускает текущую платформу (по умолчанию Windows)."""
    if os_name is None:
        os_name = "windows" if os.name == "nt" else "osx" if os.uname().sysname == "Darwin" else "linux"
    if os_arch is None:
        os_arch = "x86_64" if os.environ.get("PROCESSOR_ARCHITECTURE", "AMD64").endswith("64") else "x86"
    features = features or {}
    if not rules:
        return True

    # Классическая семантика: по умолчанию запрещено, правила применяются по порядку.
    allowed = False
    for rule in rules:
        action = rule.get("action", "allow")
        rule_os = rule.get("os") or {}
        rule_features = rule.get("features") or {}
        match = True
        if "name" in rule_os and rule_os["name"] != os_name:
            match = False
        if match and "arch" in rule_os:
            arch = rule_os["arch"]
            if arch == "x86":
                match = os_arch == "x86"
            elif arch == "arm64":
                match = os_arch == "arm64"
            else:
                match = True
        if match and "version" in rule_os:
            match = bool(re.search(rule_os["version"], os_version))
        if match:
            for feature, expected in rule_features.items():
                if bool(features.get(feature)) is not bool(expected):
                    match = False
                    break
        if match:
            allowed = action == "allow"
    return allowed


def maven_path(name: str) -> str:
    """org.lwjgl:lwjgl:3.3.1[:classifier] -> путь в maven-репозитории."""
    parts = name.split(":")
    group, artifact, version = parts[0], parts[1], parts[2]
    classifier = parts[3] if len(parts) > 3 else None
    file_name = f"{artifact}-{version}"
    if classifier:
        file_name += f"-{classifier}"
    return "/".join([*group.split("."), artifact, version, file_name + ".jar"])


def natives_classifier(lib: Dict[str, Any], os_name: str, os_arch: str) -> Optional[str]:
    natives = lib.get("natives") or {}
    raw = natives.get(os_name)
    if not raw:
        return None
    bits = "64" if os_arch == "x86_64" else "32"
    return raw.replace("${arch}", bits)


def collect_libraries(
    version: Dict[str, Any],
    libraries_root: str,
    *,
    os_name: str = "windows",
    os_arch: str = "x86_64",
    features: Optional[Dict[str, bool]] = None,
) -> Tuple[List[str], List[Dict[str, Any]]]:
    """Возвращает (список jar-файлов для classpath, список нативных библиотек)."""
    classpath: List[str] = []
    natives: List[Dict[str, Any]] = []
    seen = set()

    for lib in version.get("libraries") or []:
        if not rules_allow(lib.get("rules"), os_name=os_name, os_arch=os_arch, features=features):
            continue
        downloads = lib.get("downloads") or {}
        artifact = downloads.get("artifact") or {}
        path = artifact.get("path") or maven_path(lib["name"])
        full = os.path.join(libraries_root, *path.split("/"))
        if full not in seen:
            seen.add(full)
            classpath.append(full)

        classifier = natives_classifier(lib, os_name, os_arch)
        if classifier:
            classifiers = downloads.get("classifiers") or {}
            npath = classifiers[classifier].get("path")
            if not npath:
                npath = maven_path(lib["name"].rsplit(":", 1)[0] + ":" + classifier)
            natives.append({
                "path": os.path.join(libraries_root, *npath.split("/")),
                "name": lib["name"],
                "classifier": classifier,
                "exclude": (lib.get("extract") or {}).get("exclude") or [],
            })
    return classpath, natives


def inherits_merge(parent: Dict[str, Any], child: Dict[str, Any]) -> Dict[str, Any]:
    """Склеивает metadata родителя и наследника (Forge/OptiFine-подобные версии)."""
    out = dict(parent)
    out.update({k: v for k, v in child.items() if k != "arguments"})

    libs = list(parent.get("libraries") or []) + list(child.get("libraries") or [])
    if libs:
        # ключ включает классификатор нативов: иначе основной jar затирается нативом
        by_key: Dict[str, Dict[str, Any]] = {}
        order: List[str] = []
        for lib in libs:
            name = lib.get("name", "")
            natives = lib.get("natives") or {}
            key = name + "|" + ",".join(f"{k}={v}" for k, v in sorted(natives.items()))
            if key not in by_key:
                order.append(key)
            by_key[key] = lib
        out["libraries"] = [by_key[k] for k in order]

    p_args = parent.get("arguments") or {}
    c_args = child.get("arguments") or {}
    if p_args or c_args:
        out["arguments"] = {
            "game": list(p_args.get("game") or []) + list(c_args.get("game") or []),
            "jvm": list(p_args.get("jvm") or []) + list(c_args.get("jvm") or []),
        }
    return out


def required_java_major(version: Dict[str, Any]) -> int:
    return int((version.get("javaVersion") or {}).get("majorVersion") or 8)


def flatten_arguments(raw: Iterable[Any], **rule_kwargs) -> List[str]:
    """Разворачивает список аргументов, отбрасывая неприменимые правила."""
    out: List[str] = []
    for item in raw:
        if isinstance(item, str):
            out.append(item)
        elif isinstance(item, dict):
            if rules_allow(item.get("rules"), **rule_kwargs):
                value = item.get("value")
                if isinstance(value, str):
                    out.append(value)
                elif isinstance(value, list):
                    out.extend(value)
    return out


def substitute(text: str, mapping: Dict[str, str]) -> str:
    def repl(match: "re.Match[str]") -> str:
        key = match.group(1)
        return mapping.get(key, match.group(0))

    return re.sub(r"\$\{([^}]+)\}", repl, text)


def client_jar_relative(version: Dict[str, Any]) -> str:
    downloads = version.get("downloads") or {}
    client = downloads.get("client") or {}
    return client.get("path") or f"{version.get('id')}/{version.get('id')}.jar"


def library_relative(lib: Dict[str, Any], os_name: str = "windows", os_arch: str = "x86_64") -> List[str]:
    """Пути (относительно libraries/) для jar-ов библиотеки, включая нативы."""
    paths: List[str] = []
    downloads = lib.get("downloads") or {}
    artifact = downloads.get("artifact") or {}
    paths.append(artifact.get("path") or maven_path(lib["name"]))
    classifier = natives_classifier(lib, os_name, os_arch)
    if classifier:
        classifiers = downloads.get("classifiers") or {}
        if classifier in classifiers:
            paths.append(classifiers[classifier].get("path"))
        else:
            paths.append(maven_path(lib["name"].rsplit(":", 1)[0] + ":" + classifier))
    return [p for p in paths if p]
