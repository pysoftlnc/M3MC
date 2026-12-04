"""Чтение файлов логов и краш-репортов (без GUI)."""
from __future__ import annotations

import os
from typing import Dict, List, Tuple

MAX_BYTES = 1_500_000


def list_logs(game_dir: str) -> List[Tuple[str, str]]:
    """Список (метка, путь) свежих логов игры: logs/*.log, новые сверху."""
    folder = os.path.join(game_dir, "logs")
    result = []
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            if os.path.isfile(path) and name.lower().endswith(".log"):
                result.append((name, path))
    result.sort(key=lambda item: os.path.getmtime(item[1]), reverse=True)
    return result


def list_crashes(game_dir: str) -> List[Tuple[str, str]]:
    """Список (метка, путь) краш-репортов: crash-reports/*.txt, новые сверху."""
    folder = os.path.join(game_dir, "crash-reports")
    result = []
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            if os.path.isfile(path) and name.lower().endswith((".txt", ".log")):
                result.append((name, path))
    result.sort(key=lambda item: os.path.getmtime(item[1]), reverse=True)
    return result


def read_text(path: str, limit: int = MAX_BYTES) -> str:
    """Читает текстовый файл, обрезая до последних limit байт."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            if size > limit:
                fh.seek(size - limit)
                data = fh.read()
                prefix = "... (начало файла обрезано)\n"
            else:
                data = fh.read()
                prefix = ""
        return prefix + data.decode("utf-8", "replace")
    except OSError:
        return ""
