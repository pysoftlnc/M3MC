"""Сеть: манифест версий, скачивание файлов, установка версии и ресурсы.

Скачивание идёт в пуле потоков, каждый поток переиспользует своё HTTP-соединение
(keep-alive), SHA-1 считается на лету, прогресс троттлится.
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import shutil
import threading
import time
import zipfile
from typing import Any, Callable, Dict, Iterable, List, Optional

import requests
from requests.adapters import HTTPAdapter

MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
RESOURCES_URL = "https://resources.download.minecraft.net"
CHUNK = 128 * 1024
USER_AGENT = "M3MC/1.1 (PyQt6 launcher)"

# Сколько потоков скачивания по умолчанию (ассеты и библиотеки качаются параллельно).
DEFAULT_WORKERS = 32
MAX_WORKERS = 64
PROGRESS_INTERVAL = 0.05  # не чаще 20 раз в секунду

_local = threading.local()
_sessions_lock = threading.Lock()
_sessions: List[requests.Session] = []
_cancel = threading.Event()


class DownloadCancelled(InterruptedError):
    """Загрузка прервана пользователем."""


def request_cancel() -> None:
    _cancel.set()


def reset_cancel() -> None:
    _cancel.clear()


def cancelled() -> bool:
    return _cancel.is_set()


class Progress:
    """Потокобезопасный счётчик одного этапа: отдаёт накопленный объём в sink."""

    def __init__(self, sink: Optional[Callable[[int, str], None]], total: int, label: str,
                 interval: float = PROGRESS_INTERVAL):
        self.sink = sink
        self.total = max(total, 1)
        self.label = label
        self.interval = interval
        self.done = 0
        self._lock = threading.Lock()
        self._last_emit = 0.0

    def add(self, size: int) -> None:
        with self._lock:
            self.done += size
            done = self.done
            now = time.monotonic()
            if self.sink is None or now - self._last_emit < self.interval:
                return
            self._last_emit = now
        self.sink(done, self.label)

    def emit(self) -> None:
        if self.sink:
            self.sink(self.done, self.label)


class Totalizer:
    """Склеивает несколько этапов в один общий прогресс (0..total)."""

    def __init__(self, callback: Optional[Callable[[int, int, str], None]], total: int,
                 interval: float = PROGRESS_INTERVAL):
        self.callback = callback
        self.total = max(total, 1)
        self.interval = interval
        self._lock = threading.Lock()
        self._stages: Dict[str, int] = {}
        self._last_emit = 0.0

    def register(self, name: str) -> "Stage":
        self._stages.setdefault(name, 0)
        return Stage(name, self)

    def set(self, name: str, value: int) -> None:
        with self._lock:
            self._stages[name] = value
            done = min(sum(self._stages.values()), self.total)
            now = time.monotonic()
            if self.callback is None or now - self._last_emit < self.interval:
                return
            self._last_emit = now
        self.callback(done, self.total, name)

    def emit(self, label: str) -> None:
        if self.callback:
            with self._lock:
                self._last_emit = time.monotonic()
                done = min(sum(self._stages.values()), self.total)
            self.callback(done, self.total, label)


class Stage:
    """Один этап: свой бюджет байт, вклад в общий прогресс."""

    def __init__(self, name: str, totalizer: Totalizer):
        self.name = name
        self.totalizer = totalizer
        self.done = 0
        self._lock = threading.Lock()

    def set(self, value: int) -> None:
        with self._lock:
            self.done = value
        self.totalizer.set(self.name, value)

    def skip(self, amount: int) -> None:
        """Файлы, которые уже лежат на диске."""
        if not amount:
            return
        with self._lock:
            self.done += amount
            value = self.done
        self.totalizer.set(self.name, value)

    def progress(self) -> Progress:
        """Прогресс скачивания, продолжающий уже накопленное значение этапа."""
        with self._lock:
            base = self.done
        return Progress(lambda value, _label: self.set(base + value), max(base, 1), self.name)


def _adapter(pool_size: int) -> HTTPAdapter:
    return HTTPAdapter(
        pool_connections=pool_size,
        pool_maxsize=pool_size,
        max_retries=0,
        pool_block=True,
    )


def session() -> requests.Session:
    """Соединение, привязанное к текущему потоку (keep-alive между файлами)."""
    sess = getattr(_local, "session", None)
    if sess is None:
        sess = requests.Session()
        sess.headers["User-Agent"] = USER_AGENT
        sess.headers["Accept-Encoding"] = "identity"
        sess.mount("https://", _adapter(MAX_WORKERS))
        sess.mount("http://", _adapter(MAX_WORKERS))
        _local.session = sess
        with _sessions_lock:
            _sessions.append(sess)
    return sess


def close_sessions(abort: bool = False) -> None:
    """Сбрасывает соединения пула (при отмене/закрытии лаунчера)."""
    global _local
    if abort:
        request_cancel()
    with _sessions_lock:
        for sess in _sessions:
            try:
                sess.close()
            except Exception:  # noqa: BLE001
                pass
        _sessions.clear()
    _local = threading.local()


def http_get_json(url: str, timeout: int = 30) -> Dict[str, Any]:
    resp = session().get(url, timeout=timeout)
    try:
        resp.raise_for_status()
        return resp.json()
    finally:
        resp.close()


def load_manifest() -> Dict[str, Any]:
    return http_get_json(MANIFEST_URL)


def sha1_of(path: str) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def file_ok(path: str, sha1: Optional[str], size: Optional[int] = None) -> bool:
    if not os.path.isfile(path):
        return False
    if size is not None and os.path.getsize(path) != int(size):
        return False
    if sha1:
        try:
            return sha1_of(path) == sha1
        except OSError:
            return False
    return True


def _fetch_into_tmp(url: str, tmp: str, *, sha1: Optional[str], size: Optional[int],
                    progress: Optional[Progress]) -> None:
    """Одна попытка скачивания: пишет во временный файл и сверяет SHA-1 на лету."""
    if cancelled():
        raise DownloadCancelled("Загрузка отменена")
    digest = hashlib.sha1() if sha1 else None
    written = 0
    resp = session().get(url, stream=True, timeout=(10, 30))
    try:
        resp.raise_for_status()
        with open(tmp, "wb") as fh:
            for chunk in resp.iter_content(CHUNK):
                if cancelled():
                    raise DownloadCancelled("Загрузка отменена")
                if not chunk:
                    continue
                fh.write(chunk)
                written += len(chunk)
                if digest is not None:
                    digest.update(chunk)
                if progress:
                    progress.add(len(chunk))
    finally:
        resp.close()

    if size is not None and written != int(size):
        raise IOError(f"Размер не совпал: {written} != {size} ({url})")
    if digest is not None and digest.hexdigest() != sha1:
        raise IOError(f"Контрольная сумма не совпала: {url}")


def download(url: str, dest: str, *, sha1: Optional[str] = None, size: Optional[int] = None,
             progress: Optional[Progress] = None, retries: int = 3) -> bool:
    """Скачивает файл; True, если файл был скачан, False если уже лежал на месте."""
    if cancelled():
        raise DownloadCancelled("Загрузка отменена")
    if file_ok(dest, sha1, size):
        if progress:
            progress.add(os.path.getsize(dest))
        return False

    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    tmp = dest + ".part"
    last_error: Optional[Exception] = None
    for attempt in range(retries):
        try:
            _fetch_into_tmp(url, tmp, sha1=sha1, size=size, progress=progress)
            os.replace(tmp, dest)
            return True
        except DownloadCancelled:
            try:
                if os.path.isfile(tmp):
                    os.remove(tmp)
            except OSError:
                pass
            raise
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            try:
                if os.path.isfile(tmp):
                    os.remove(tmp)
            except OSError:
                pass
            if attempt < retries - 1:
                time.sleep(0.25 * (attempt + 1))
    raise IOError(f"Не удалось скачать {url}: {last_error}")


def parallel(tasks: Iterable[Callable[[], None]], workers: int = DEFAULT_WORKERS,
             on_error: Optional[Callable[[BaseException], None]] = None) -> None:
    """Выполняет задачи в пуле потоков; при отмене новые задачи не стартуют."""
    task_list = list(tasks)
    if not task_list:
        return
    workers = max(1, min(workers, len(task_list)))
    errors: List[BaseException] = []

    def guarded(task: Callable[[], None]) -> None:
        if cancelled():
            raise DownloadCancelled("Загрузка отменена")
        task()

    pool = concurrent.futures.ThreadPoolExecutor(max_workers=workers)
    try:
        futures = [pool.submit(guarded, task) for task in task_list]
        for future in concurrent.futures.as_completed(futures):
            exc = future.exception()
            if exc is not None:
                errors.append(exc)
                if on_error:
                    on_error(exc)
                for pending in futures:
                    pending.cancel()
                break
    finally:
        # отмена должна быть быстрой: не ждём медленные задачи
        pool.shutdown(wait=not errors)
    if errors:
        raise errors[0]


def extract_natives(natives: List[Dict[str, Any]], target_dir: str) -> None:
    """Распаковывает нативные библиотеки, отбрасывая лишние файлы."""
    os.makedirs(target_dir, exist_ok=True)
    for item in natives:
        jar = item["path"]
        if not os.path.isfile(jar):
            continue
        exclusions = item.get("exclude") or []
        with zipfile.ZipFile(jar) as zf:
            for member in zf.namelist():
                if member.endswith("/") or any(part in member for part in exclusions):
                    continue
                destination = os.path.join(target_dir, *member.split("/"))
                os.makedirs(os.path.dirname(destination), exist_ok=True)
                with zf.open(member) as src, open(destination, "wb") as dst:
                    shutil.copyfileobj(src, dst)
