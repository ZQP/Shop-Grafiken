"""CLI-Tool zum Kompilieren von Photoshop-PSD-Vorlagen in Template-Pakete."""

from __future__ import annotations

import argparse
from pathlib import Path

from shop_grafiken.paths import get_templates_dir
from shop_grafiken.template_importer import compile_psd_template


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Konvertiert Photoshop-PSD-Mockups in optimierte Template-Pakete."
    )
    parser.add_argument(
        "sources",
        nargs="+",
        type=Path,
        help="PSD-Dateien oder Ordner mit PSD-Vorlagen",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=get_templates_dir(),
        help="Zielordner für kompilierte Vorlagen (Standard: templates/)",
    )
    args = parser.parse_args(argv)

    psd_files: list[Path] = []
    for src in args.sources:
        if src.is_dir():
            psd_files.extend(sorted(src.glob("*.psd")))
        elif src.is_file():
            psd_files.append(src)

    if not psd_files:
        raise SystemExit("Keine PSD-Dateien gefunden.")

    for psd_path in psd_files:
        out_dir = compile_psd_template(psd_path, args.out)
        print(f"OK: {psd_path.name} -> {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
