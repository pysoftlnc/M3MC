"""Точка входа для portable-сборки (без консоли)."""
import sys


def main() -> int:
    from m3mc.__main__ import main as run

    return run()


if __name__ == "__main__":
    sys.exit(main())
