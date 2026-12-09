"""Kommandozeilen-Interface für automatisierten Stapel-Export."""

from __future__ import annotations

import argparse
from pathlib import Path

from shop_grafiken.engine.compositor import render_cover_image
from shop_grafiken.engine.pdf_loader import load_cover_source
from shop_grafiken.models import RenderOptions, TemplateSpec, discover_templates
from shop_grafiken.paths import get_templates_dir


def build_output_filename(pdf_stem: str, template: TemplateSpec) -> str:
    """Erzeugt den Dateinamen gemäß ZQP-Konvention `<PDF-Name>-<Suffix>.png`."""
    return f"{pdf_stem}-{template.export_suffix}.png"


def export_pdf_batch(
    pdf_path: Path,
    templates: list[TemplateSpec],
    out_dir: Path,
    options: RenderOptions,
) -> list[Path]:
    """Rendert ein PDF (Seite 1) oder eine Bilddatei in alle gewählten Vorlagen."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cover_rgb = load_cover_source(
        pdf_path,
        page_index=options.page_index,
        use_trimbox=options.use_trimbox,
    )
    written: list[Path] = []
    for template in templates:
        image = render_cover_image(cover_rgb, template, options)
        out_path = out_dir / build_output_filename(pdf_path.stem, template)
        image.save(out_path, format="PNG", optimize=True)
        written.append(out_path)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="shop-grafiken-cli",
        description="Erzeugt 1024x1024-PNG-Mockups aus Seite 1 eines PDFs oder einer Bilddatei.",
    )
    parser.add_argument("pdf_path", type=Path, help="Pfad zur PDF- oder Bilddatei")
    parser.add_argument(
        "--templates",
        default="all",
        help="Kommagetrennte Vorlagen-IDs oder 'all' (Standard: all)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Ausgabeordner (Standard: Ordner der PDF-Datei)",
    )
    parser.add_argument(
        "--scale-mode",
        choices=("cover", "contain_bg", "stretch"),
        default="cover",
        help="Skalierungsmodus für das Cover (Standard: cover)",
    )
    parser.add_argument(
        "--bg",
        default="transparent",
        help="Hintergrund: 'transparent' oder Hex-Farbe wie '#FCFAF8'",
    )
    parser.add_argument(
        "--no-trimbox",
        action="store_true",
        help="TrimBox ignorieren und CropBox verwenden",
    )
    args = parser.parse_args(argv)

    all_templates = discover_templates(get_templates_dir())
    if not all_templates:
        raise SystemExit("Keine Vorlagen im templates-Verzeichnis gefunden.")

    if args.templates.strip().lower() == "all":
        selected = all_templates
    else:
        wanted = {t.strip() for t in args.templates.split(",") if t.strip()}
        selected = [t for t in all_templates if t.id in wanted or t.export_suffix in wanted]
        if not selected:
            available = ", ".join(t.id for t in all_templates)
            raise SystemExit(f"Keine passenden Vorlagen gefunden. Verfügbar: {available}")

    bg_color = None if args.bg.strip().lower() == "transparent" else args.bg.strip()
    out_dir = args.out_dir or args.pdf_path.parent
    options = RenderOptions(
        scale_mode=args.scale_mode,
        use_trimbox=not args.no_trimbox,
        background_color=bg_color,
    )
    written = export_pdf_batch(args.pdf_path, selected, out_dir, options)
    for p in written:
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
