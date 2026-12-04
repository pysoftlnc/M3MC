"""UI-проверка: отмена загрузки кнопкой и индикация скорости."""
from __future__ import annotations

import os
import sys
import time

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from m3mc.config import Settings
from m3mc.core import download as dl
from m3mc.ui.main_window import MainWindow

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_shots")


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    app = QApplication(sys.argv)
    settings = Settings()
    settings.set("root", os.path.join(os.path.dirname(OUT), "_ui_cancel_root"), save=False)
    settings.set("workers", 8)
    window = MainWindow(settings)
    window.resize(1180, 760)
    window.show()
    app.processEvents()

    window.version_list.set_versions([
        {"id": "1.21.8", "type": "release", "releaseTime": "2025-07-17T10:00:00+00:00"},
    ])
    window._on_version_selected("1.21.8")
    window.version_list.select("1.21.8")
    app.processEvents()

    # стартуем реальную загрузку, затем отменяем
    window._on_play_version("1.21.8")

    state = {"cancel_sent": False}

    def progress_state() -> None:
        assert window.hero.cancel_button.isVisible(), "кнопка «Отменить» не показана"
        assert not window.hero.play_button.isVisible(), "кнопка «Играть» должна быть скрыта"
        window.grab().save(os.path.join(OUT, "10_downloading_cancel.png"))
        window._cancel_download()
        state["cancel_sent"] = True

    def finish() -> None:
        assert dl.cancelled(), "флаг отмены не выставлен"
        window._switch_page(1)
        app.processEvents()
        window.grab().save(os.path.join(OUT, "11_cancelled_logs.png"))
        text = window.log_view.toPlainText()
        print("cancel button worked:", "Отмена загрузки" in text or "отменена" in text)
        print("hero cancel hidden:", not window.hero.cancel_button.isVisible())
        print("hero play visible:", window.hero.play_button.isVisible())
        print("cancelled flag:", dl.cancelled())
        assert window.hero.play_button.isVisible(), "после отмены кнопка «Играть» не вернулась"
        assert not window.hero.cancel_button.isVisible(), "кнопка «Отменить» осталась висеть"
        window.close()
        app.quit()

    def wait_and_check() -> None:
        progress_state()
        # ждём, пока фоновый поток увидит отмену и пришлёт сигнал в GUI-поток
        QTimer.singleShot(4000, finish)

    # даём загрузке стартовать
    QTimer.singleShot(3000, wait_and_check)
    QTimer.singleShot(20000, app.quit)  # предохранитель
    app.exec()
    dl.reset_cancel()
    return 0


if __name__ == "__main__":
    sys.exit(main())
