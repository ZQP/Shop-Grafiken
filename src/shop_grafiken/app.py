"""Einstiegspunkt der Windows-Desktopanwendung ZQP Shop-Grafiken."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from shop_grafiken.models import discover_templates
from shop_grafiken.paths import get_templates_dir
from shop_grafiken.ui.main_window import MainWindow


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--cli" in args:
        from shop_grafiken.cli import main as cli_main

        cli_args = [a for a in args if a != "--cli"]
        return cli_main(cli_args)

    smoke_test = "--smoke-test" in args
    qt_args = [sys.argv[0], *[a for a in args if a != "--smoke-test"]]
    app = QApplication(qt_args)
    app.setApplicationName("ZQP Shop-Grafiken")

    templates_dir = get_templates_dir()
    templates = discover_templates(templates_dir)
    window = MainWindow(templates_dir=templates_dir)

    if smoke_test:
        print(f"SMOKE_OK templates={len(templates)} dir={templates_dir}")
        window.close()
        return 0 if templates else 1

    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
