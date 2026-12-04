"""Интеграционная проверка: реальная установка версии и сборка команды запуска."""
from __future__ import annotations

import os
import sys

from m3mc.core.installer import list_installed
from m3mc.core.java import detect_installs, pick_java
from m3mc.core.launch import build_command
from m3mc.service import LaunchService, offline_uuid

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_it_root")
VERSION = sys.argv[1] if len(sys.argv) > 1 else "1.20.1"


def main() -> int:
    lines = []
    service = LaunchService(ROOT, log=lines.append)
    last = {"p": -1}

    def progress(done: int, total: int, label: str) -> None:
        pct = int(done / total * 100) if total else 0
        if pct != last["p"] and pct % 20 == 0:
            last["p"] = pct
            print(f"  {pct}% {label}", flush=True)

    service.set_progress_callback(progress)
    print(f"install {VERSION} -> {ROOT}", flush=True)
    data = service.prepare(VERSION)
    print("installed versions:", list_installed(ROOT), flush=True)
    print("client files:", len(data["classpath"]), flush=True)
    print("natives:", len(os.listdir(data["natives_dir"])), flush=True)
    print("assets objects:", len(os.listdir(os.path.join(ROOT, "assets", "objects", "00"))) if os.path.isdir(os.path.join(ROOT, "assets", "objects", "00")) else 0, flush=True)
    print("log config:", data["log_config"], flush=True)
    print("java major:", data["java_major"], flush=True)

    installs = detect_installs()
    print("java installs:", [(i["name"], i["major"]) for i in installs], flush=True)
    chosen = pick_java(installs, int(data["java_major"]))
    print("chosen java:", chosen and chosen["path"], flush=True)
    assert chosen, "java not found"

    cmd = build_command(
        data["meta"], java=str(chosen["path"]), classpath=data["classpath"],
        natives_dir=data["natives_dir"], game_dir=data["game_dir"],
        assets_dir=data["assets_dir"], player="TestPlayer",
        uuid=offline_uuid("TestPlayer"), ram_mb=2048, log_config=data["log_config"],
    )
    print("cmd len:", len(cmd), flush=True)
    print("main:", cmd[cmd.index(data["meta"]["mainClass"])], flush=True)
    print("uuid:", offline_uuid("Notch"), flush=True)
    assert offline_uuid("Notch") == "b50ad385-829d-3141-a216-7e7d7539ba7f", offline_uuid("Notch")
    assert all(os.path.isfile(p) for p in data["classpath"]), "missing classpath files"
    print("OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
