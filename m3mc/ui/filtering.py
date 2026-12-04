"""Чистая логика фильтрации версий (без Qt) — удобно тестировать."""
from __future__ import annotations

from typing import Any, Dict, List


def is_snapshot(item: Dict[str, Any]) -> bool:
    return item.get("type") == "snapshot"


def filter_versions(items: List[Dict[str, Any]], show_snapshots: bool) -> List[Dict[str, Any]]:
    """Скрывает снапшоты, если галка выключена. Порядок сохраняется."""
    if show_snapshots:
        return list(items)
    return [item for item in items if not is_snapshot(item)]
