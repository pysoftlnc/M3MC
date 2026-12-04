"""Замер полной установки версии с нуля: время, скорость, корректность прогресса."""
from __future__ import annotations

import os
import shutil
import sys
import time

from m3mc.core.installer import Installer

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_it_bench")
VERSION = sys.argv[1] if len(sys.argv) > 1 else "1.21.8"
WORKERS = int(sys.argv[2]) if len(sys.argv) > 2 else 16


def main() -> int:
    shutil.rmtree(ROOT, ignore_errors=True)
    events = []
    start = time.time()

    def on_progress(done: int, total: int, label: str) -> None:
        events.append((time.time() - start, done, total, label))

    installer = Installer(ROOT, progress=on_progress, workers=WORKERS)
    data = installer.install(VERSION)
    elapsed = time.time() - start

    monotonic = all(events[i][1] <= events[i + 1][1] + 1 for i in range(len(events) - 1))
    final = events[-1][1] if events else 0
    total = events[-1][2] if events else 1
    downloaded = 0
    for base, _dirs, files in os.walk(ROOT):
        for name in files:
            downloaded += os.path.getsize(os.path.join(base, name))

    print(f"version={VERSION} workers={WORKERS}")
    print(f"elapsed={elapsed:.1f}s size={downloaded / 1048576:.1f} MiB "
          f"speed={downloaded / 1048576 / elapsed:.2f} MiB/s")
    print(f"progress events={len(events)} monotonic={monotonic} final={final}/{total}")
    print(f"classpath={len(data['classpath'])} last_label={events[-1][3] if events else '-'}")
    assert monotonic, "прогресс шёл назад"
    assert abs(final - total) <= 1, (final, total)
    assert all(os.path.isfile(p) for p in data["classpath"]), "не хватает файлов classpath"
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
