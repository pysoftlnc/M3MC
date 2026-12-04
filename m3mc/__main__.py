"""Точка входа M3MC."""
from __future__ import annotations

import os
import sys

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QGuiApplication, QIcon
from PyQt6.QtWidgets import QApplication

from .config import Settings
from .ui.main_window import MainWindow


def _resource(name: str) -> str:
    """Ищет ресурс рядом с модулем или во временной папке PyInstaller."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(base, name)
    return path if os.path.isfile(path) else ""


def main() -> int:
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("M3MC")
    app.setApplicationDisplayName("M3MC")
    app.setOrganizationName("M3MC")
    icon_path = _resource("icon_128.png")
    if icon_path:
        app.setWindowIcon(QIcon(icon_path))

    settings = Settings()
    app.setStyleSheet("")  # тема ставится в окне

    window = MainWindow(settings)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
