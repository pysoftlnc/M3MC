"""Запуск клиента: подготовка java, сборка команды, стрим логов."""
from __future__ import annotations

import os
import re
import subprocess
import threading
from typing import Callable, Dict, List, Optional

from .core import download as dl
from .core.installer import Installer
from .core.java import detect_installs, pick_java
from .core.launch import build_command

_EVENT_RE = re.compile(r"<log4j:Event.*?</log4j:Event>", re.S)
_HEAD_RE = re.compile(r'<log4j:Event logger="([^"]*)"[^>]*?level="([A-Z]+)"[^>]*?thread="([^"]*)"', re.S)
_MESSAGE_RE = re.compile(r"<log4j:Message><!\[CDATA\[(.*?)\]\]></log4j:Message>", re.S)
_THROWABLE_RE = re.compile(r"<log4j:Throwable><!\[CDATA\[(.*?)\]\]></log4j:Throwable>", re.S)


def parse_log_xml(chunk: str) -> List[str]:
    """Блок <log4j:Event> -> читаемые строки."""
    out: List[str] = []
    for event in _EVENT_RE.findall(chunk):
        message = _MESSAGE_RE.search(event)
        if message is None:
            continue
        text = message.group(1).replace("]]]]><![CDATA[>", "")
        head = _HEAD_RE.search(event)
        if head and head.group(2) in ("WARN", "ERROR", "FATAL"):
            text = f"[{head.group(2)}] [{head.group(3)}] {text}"
        out.append(text)
        throwable = _THROWABLE_RE.search(event)
        if throwable:
            out.extend(line for line in throwable.group(1).splitlines() if line.strip())
    return out


class LogDecoder:
    """Собирает многострочные XML-события log4j в одну строку на событие."""

    def __init__(self) -> None:
        self._buffer = ""

    def feed(self, line: str) -> List[str]:
        stripped = line.strip()
        if not stripped:
            return []
        if stripped.startswith("<log4j:Event"):
            self._buffer = stripped
        elif self._buffer:
            self._buffer += "\n" + stripped
        else:
            return [] if stripped.startswith("<") else [line.rstrip()]
        if "</log4j:Event>" in self._buffer:
            chunk, self._buffer = self._buffer, ""
            return parse_log_xml(chunk)
        return []


class LaunchError(RuntimeError):
    pass


class GameProcess:
    """Обёртка над процессом клиента с чтением stdout/stderr."""

    def __init__(self, process: subprocess.Popen, version_id: str):
        self.process = process
        self.version_id = version_id
        self._threads: List[threading.Thread] = []

    @property
    def running(self) -> bool:
        return self.process.poll() is None

    def stream(self, on_line: Callable[[str], None], on_exit: Callable[[int], None]) -> None:
        def reader(pipe, stream_name: str) -> None:
            decoder = LogDecoder()
            try:
                for raw in iter(pipe.readline, b""):
                    line = raw.decode("utf-8", "replace").rstrip()
                    for parsed in decoder.feed(line):
                        on_line(parsed)
            except Exception:  # noqa: BLE001
                pass
            finally:
                try:
                    pipe.close()
                except Exception:  # noqa: BLE001
                    pass

        outs = [a for a in (self.process.stdout, self.process.stderr) if a is not None]

        def waiter() -> None:
            code = self.process.wait()
            on_exit(code)

        for pipe in outs:
            thread = threading.Thread(target=reader, args=(pipe, "out"), daemon=True)
            thread.start()
            self._threads.append(thread)
        threading.Thread(target=waiter, daemon=True).start()

    def stop(self) -> None:
        if self.running:
            try:
                self.process.terminate()
            except Exception:  # noqa: BLE001
                pass


class LaunchService:
    """Полный цикл: установка -> поиск java -> запуск."""

    def __init__(self, root: str, log: Callable[[str], None], workers: int = None):
        self.root = root
        self.log = log
        self.workers = workers if workers is not None else dl.DEFAULT_WORKERS
        self.installer = Installer(root, progress=self._progress, workers=self.workers)
        self._progress_cb: Optional[Callable[[int, int, str], None]] = None
        self._game: Optional[GameProcess] = None

    def _progress(self, done: int, total: int, label: str) -> None:
        if self._progress_cb:
            self._progress_cb(done, total, label)

    def set_progress_callback(self, cb: Optional[Callable[[int, int, str], None]]) -> None:
        self._progress_cb = cb

    def cancel(self) -> None:
        """Прерывает идущую загрузку (файлы удаляются из .part)."""
        self.installer.cancel()
        self.log("Загрузка отменена")

    def ensure_loader(self, game_version: str, loader: str, java: str) -> str:
        """Готовит версию с загрузчиком и возвращает её id."""
        from .core import loaders

        if loader == "fabric":
            self.log(f"Установка Fabric для {game_version}")
            version_id = loaders.install_fabric(self.root, game_version)
            self.log(f"Fabric готов: {version_id}")
            return version_id
        if loader == "forge":
            version_id = loaders.install_forge(self.root, game_version, java, log=self.log)
            return version_id
        return game_version

    def prepare(self, version_id: str, manifest_entry: Optional[Dict] = None,
                game_dir_name: str = "") -> Dict:
        data = self.installer.install(version_id, manifest_entry, game_dir_name=game_dir_name)
        return data

    def start(
        self,
        version_id: str,
        *,
        player: str,
        ram_mb: int,
        manifest_entry: Optional[Dict] = None,
        java_override: str = "",
        loader: str = "vanilla",
        width: Optional[int] = None,
        height: Optional[int] = None,
        extra_jvm: Optional[List[str]] = None,
    ) -> GameProcess:
        installs = detect_installs()

        # java нужна уже для инсталлятора Forge
        base_major = 17
        chosen_base = pick_java(installs, base_major, override=java_override or None)
        if chosen_base is None:
            raise LaunchError("Нужна Java 17+ — не найдена. Укажите путь в настройках.")
        java_hint = str(chosen_base["path"])

        target_id = version_id
        if loader != "vanilla":
            self.log(f"Загрузчик: {loader}")
            target_id = self.ensure_loader(version_id, loader, java_hint)

        data = self.prepare(target_id, manifest_entry, game_dir_name=
                            version_id if loader == "vanilla" else f"{version_id}-{loader}")

        required = int(data.get("java_major") or 8)
        chosen = pick_java(installs, required, override=java_override or None)
        if chosen is None:
            raise LaunchError(
                f"Нужна Java {required}+ — не найдена. Установите JDK и укажите путь в настройках."
            )
        java_path = str(chosen["path"])
        self.log(f"Java: {java_path} (major {chosen['major']})")

        cmd = build_command(
            data["meta"],
            java=java_path,
            classpath=data["classpath"],
            natives_dir=data["natives_dir"],
            game_dir=data["game_dir"],
            assets_dir=data["assets_dir"],
            player=player,
            uuid=offline_uuid(player),
            ram_mb=ram_mb,
            extra_jvm=extra_jvm,
            log_config=data.get("log_config"),
            library_directory=os.path.join(self.root, "libraries"),
            width=width,
            height=height,
        )
        self.log("Команда: " + " ".join(cmd[:6]) + " ...")

        creationflags = 0
        if os.name == "nt":
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        arg_file = None
        try:
            # Windows ограничивает длину командной строки (8191) — длинные команды через @argfile
            if sum(len(part) + 1 for part in cmd) > 7000:
                arg_file = os.path.join(data["game_dir"], "launch_args.txt")
                with open(arg_file, "w", encoding="utf-8") as fh:
                    # в @argfile java обратный слэш — экранирующий, поэтому пути через "/"
                    for part in cmd[1:]:
                        safe = part.replace("\\", "/")
                        fh.write((f'"{safe}"' if " " in safe else safe) + "\n")
                self.log("Команда длинная — использую @argfile")
                process = subprocess.Popen(
                    [cmd[0], "@" + arg_file],
                    cwd=data["game_dir"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    creationflags=creationflags,
                )
            else:
                process = subprocess.Popen(
                    cmd,
                    cwd=data["game_dir"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    creationflags=creationflags,
                )
        except FileNotFoundError as exc:
            raise LaunchError(f"Не удалось запустить java: {exc}") from exc
        self._game = GameProcess(process, version_id)
        return self._game


def offline_uuid(name: str) -> str:
    """UUID офлайн-игрока по схеме 'OfflinePlayer:<name>' (MD5, v3)."""
    import hashlib
    digest = hashlib.md5(("OfflinePlayer:" + name).encode("utf-8")).digest()
    return _uuid_from_bytes(digest, version=3)


def _uuid_from_bytes(raw: bytes, version: int = 3) -> str:
    data = bytearray(raw)
    data[6] = (data[6] & 0x0F) | (version << 4)
    data[8] = (data[8] & 0x3F) | 0x80
    hexed = data.hex()
    return f"{hexed[0:8]}-{hexed[8:12]}-{hexed[12:16]}-{hexed[16:20]}-{hexed[20:32]}"
