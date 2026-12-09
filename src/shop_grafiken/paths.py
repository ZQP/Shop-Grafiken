"""Pfadauflösung für Quellcode-Betrieb und gepackte Windows-Anwendung."""

from __future__ import annotations

import sys
from pathlib import Path


def get_app_root() -> Path:
    """Gibt das Basisverzeichnis der Anwendung zurück."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def get_templates_dir() -> Path:
    """Gibt das Verzeichnis mit den kompilierten Vorlagen-Paketen zurück."""
    if getattr(sys, "frozen", False):
        exe_templates = Path(sys.executable).resolve().parent / "templates"
        if exe_templates.is_dir():
            return exe_templates
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            bundled = Path(meipass) / "templates"
            if bundled.is_dir():
                return bundled
        return exe_templates
    return get_app_root() / "templates"
