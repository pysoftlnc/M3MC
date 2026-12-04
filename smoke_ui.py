import os
import sys

from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtGui import QColor, QPixmap
from PyQt6.QtWidgets import QApplication

from m3mc.config import Settings
from m3mc.ui.main_window import MainWindow


def wait(ms=350):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_shots")
os.makedirs(OUT, exist_ok=True)
app = QApplication(sys.argv)
s = Settings()
ROOT = os.path.join(os.path.dirname(OUT), "_ui_cancel_root")
s.set("root", ROOT, save=False)
w = MainWindow(s)
w.resize(1180, 760)
w.show()
app.processEvents()
w.version_list.set_versions([
    {"id": "1.21.8", "type": "release", "releaseTime": "2025-07-17T10:00:00+00:00"},
    {"id": "1.21.4", "type": "release", "releaseTime": "2024-12-03T10:00:00+00:00"},
    {"id": "1.20.1", "type": "release", "releaseTime": "2023-06-12T10:00:00+00:00"},
    {"id": "1.19.4", "type": "release", "releaseTime": "2023-03-14T10:00:00+00:00"},
    {"id": "1.16.5", "type": "release", "releaseTime": "2021-01-14T10:00:00+00:00"},
])
app.processEvents()
w._on_version_selected("1.20.1")
wait(300)
w.grab().save(os.path.join(OUT, "20_home.png"))

from m3mc.core import instances
instances.create(s.root, name="Fabulously Optimized", icon="F", mc="1.21.4",
                 loader="fabric", loader_version="0.16.9")
instances.create(s.root, name="Vanilla Plus", icon="V", mc="1.20.1", loader="vanilla")
w.home_page.set_instances(instances.load(s.root))
wait(200)
print("home tiles:", len(w.home_page._tiles))
w.grab().save(os.path.join(OUT, "21_home_instances.png"))

# модпаки (Modrinth)
w._switch_page(3)
wait(400)
w.modpacks_page._on_found([
    {"id": "1", "title": "Fabulously Optimized",
     "description": "Performance modpack for Fabric", "downloads": 12400000,
     "banner": "", "icon": ""},
    {"id": "2", "title": "Better MC [FABRIC]",
     "description": "Adventure modpack", "downloads": 5200000,
     "banner": "", "icon": ""},
])
wait(300)
print("modpacks cards:", len(w.modpacks_page.list.widgets))
w.grab().save(os.path.join(OUT, "22_modpacks.png"))

# скриншоты
game_dir = w._game_dir_for_selected()
shots = os.path.join(game_dir, "screenshots")
os.makedirs(shots, exist_ok=True)
pm = QPixmap(320, 200)
pm.fill(QColor("#6750A4"))
pm.save(os.path.join(shots, "2025-01-01_00.00.00.png"))
w._switch_page(5)
wait(400)
print("screenshots listed:", w.screenshots_page.list.count())
w.grab().save(os.path.join(OUT, "23_screenshots.png"))

# логи: только файлы с диска (без live)
os.makedirs(os.path.join(game_dir, "logs"), exist_ok=True)
with open(os.path.join(game_dir, "logs", "latest.log"), "w", encoding="utf-8") as fh:
    fh.write("[INFO] Minecraft started\n[INFO] Loading 42 mods\n")
os.makedirs(os.path.join(game_dir, "crash-reports"), exist_ok=True)
with open(os.path.join(game_dir, "crash-reports", "crash-1.txt"), "w", encoding="utf-8") as fh:
    fh.write("java.lang.RuntimeException: test crash\n\tat a.b(C.java:1)\n")
w._switch_page(1)
wait(400)
print("crash tab:", w.logs_page.crash_tab.picker.count(),
      "game tab:", w.logs_page.game_tab.picker.count())
w.grab().save(os.path.join(OUT, "24_logs.png"))

# отдельное окно live-лога
w._open_live_window()
wait(150)
w._log("test live line")
wait(100)
print("live window open:", w.live_window is not None,
      "has text:", "test live line" in w.live_window.view.toPlainText())
w.live_window.grab().save(os.path.join(OUT, "25_live.png"))
w.live_window.close()
wait(100)

w._switch_page(6)
wait(350)
print("nav checked:", [(b.isChecked(), b.toolTip()) for b in w.nav_buttons])
w._switch_page(0)
wait(350)
s.data["dark"] = False
w._apply_theme()
wait(200)
w.grab().save(os.path.join(OUT, "26_home_light.png"))
print("done")
