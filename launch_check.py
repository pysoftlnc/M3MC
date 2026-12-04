"""Проверка фактического запуска клиента: старт и остановка через N секунд."""
from __future__ import annotations

import os
import sys
import threading
import time

from m3mc.service import LaunchService

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_it_root")
VERSION = sys.argv[1] if len(sys.argv) > 1 else "1.20.1"
DURATION = int(sys.argv[2]) if len(sys.argv) > 2 else 45


def main() -> int:
    lines = []
    service = LaunchService(ROOT, log=lines.append)
    print(f"starting {VERSION} for {DURATION}s", flush=True)
    game = service.start(VERSION, player="TestPlayer", ram_mb=2048)
    print("pid", game.process.pid, flush=True)

    interesting = ("Setting user", "LWJGL", "OpenAL", "Sound", "Backend library",
                   "Exception", "Error", "error", "Narrator", "Created:", "OpenGL",
                   "Failed", "Minecraft", "Stopping")

    def on_line(line: str) -> None:
        lines.append(line)
        if any(key in line for key in interesting):
            print("  |", line[:200], flush=True)

    exited = {}
    game.stream(on_line, lambda code: exited.setdefault("code", code))

    deadline = time.time() + DURATION
    while time.time() < deadline and "code" not in exited:
        time.sleep(1)
    alive = game.running
    print("still running after", DURATION, "s:", alive, flush=True)
    game.stop()
    time.sleep(3)
    print("exit code:", exited.get("code"), flush=True)
    print("---- last 25 log lines ----", flush=True)
    for line in lines[-25:]:
        print(line[:220], flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
