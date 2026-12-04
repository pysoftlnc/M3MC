"""Замер скорости скачивания: сколько секунд на N объектов ресурсов."""
from __future__ import annotations

import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from m3mc.core import download as dl

TMP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_bench_root")
LIMIT = int(sys.argv[1]) if len(sys.argv) > 1 else 300
WORKERS = int(sys.argv[2]) if len(sys.argv) > 2 else 8


def main() -> int:
    shutil.rmtree(TMP, ignore_errors=True)
    meta = dl.http_get_json(
        "https://piston-meta.mojang.com/v1/packages/b82e1f1630d9b1b250b58a1d646a7953d3897360/5.json"
    )
    objects = list(meta["objects"].values())[:LIMIT]
    total_bytes = sum(obj["size"] for obj in objects)
    print(f"objects={len(objects)} bytes={total_bytes/1048576:.1f} MiB workers={WORKERS}")

    calls = {"n": 0}

    def cb(done: int, total: int, label: str) -> None:
        calls["n"] += 1

    progress = dl.Progress(lambda done, _label: cb(done, total_bytes, "assets"), total_bytes, "assets")
    tasks = []
    for obj in objects:
        hash_ = obj["hash"]
        dest = os.path.join(TMP, hash_[:2], hash_)
        tasks.append(lambda h=hash_, d=dest, o=obj: dl.download(
            f"{dl.RESOURCES_URL}/{h[:2]}/{h}", d, sha1=h, size=o["size"], progress=progress))

    start = time.time()
    dl.parallel(tasks, workers=WORKERS)
    elapsed = time.time() - start
    found = sum(len(files) for _, _, files in os.walk(TMP))
    print(f"files={found} elapsed={elapsed:.1f}s speed={total_bytes/1048576/elapsed:.2f} MiB/s")
    print(f"progress callbacks={calls['n']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
