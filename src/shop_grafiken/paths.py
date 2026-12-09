"""Pfadauflösung für Quellcode-Betrieb und gepackte Windows-Anwendung."""

from __future__ import annotations

import sys
from pathlib import Path


def get_app_root() -> Path:
    """Gibt das Basisverzeichnis der Anwendung zurück."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def _resolve_resource_dir(folder_name: str) -> Path:
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent / folder_name
        if exe_dir.is_dir():
            return exe_dir
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            bundled = Path(meipass) / folder_name
            if bundled.is_dir():
                return bundled
        return exe_dir
    return get_app_root() / folder_name


def get_templates_dir() -> Path:
    """Gibt das Verzeichnis mit den kompilierten Vorlagen-Paketen zurück."""
    return _resolve_resource_dir("templates")


def get_assets_dir() -> Path:
    """Gibt das Verzeichnis mit Anwendungs-Icons und Assets zurück."""
    return _resolve_resource_dir("assets")
