"""Datenmodelle und Laden kompilierter Mockup-Vorlagen."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

PREFERRED_TEMPLATE_ORDER: tuple[str, ...] = (
    "mockup-flyer",
    "mockup-hand-flyer",
    "mockup-magazin",
    "mockup-hand-magazin",
    "mockup-poster",
    "mockup-tablet",
    "mockup-hand-tablet",
)


@dataclass(frozen=True)
class LayerSpec:
    """Beschreibt eine statische Hilfsebene (z. B. Schatten, Korpus, Hand)."""

    file: str
    name: str
    blend_mode: str
    opacity: float


@dataclass(frozen=True)
class SmartObjectSpec:
    """Beschreibt Zielgeometrie, Warp-Gitter, Füllmethode und Maske des Covers."""

    width: int
    height: int
    quad: list[list[float]]
    warp_mesh: list[list[float]] | None
    blend_mode: str
    opacity: float
    mask_file: str | None


@dataclass(frozen=True)
class TemplateSpec:
    """Vollständige Beschreibung eines kompilierten Vorlagen-Pakets."""

    id: str
    display_name: str
    export_suffix: str
    format_label: str
    aspect_ratio: float
    canvas_width: int
    canvas_height: int
    smart_object: SmartObjectSpec
    below_layers: list[LayerSpec]
    above_layers: list[LayerSpec]
    preview_file: str
    optional_bg_color: str | None
    root_dir: Path

    @property
    def preview_path(self) -> Path:
        return self.root_dir / self.preview_file


@dataclass(frozen=True)
class RenderOptions:
    """Optionen für PDF-Import, Skalierung und Export."""

    scale_mode: str = "cover"
    use_trimbox: bool = True
    background_color: str | None = None
    page_index: int = 0
    output_size: int = 1024


@dataclass(frozen=True)
class PdfInfo:
    """Metadaten zur geladenen Cover-Quelle (PDF-Seite 1 oder Bilddatei)."""

    path: Path
    page_count: int
    width_mm: float
    height_mm: float
    format_label: str
    aspect_ratio: float
    has_trimbox: bool
    source_kind: str = "pdf"
    pixel_size: tuple[int, int] | None = None


def _parse_layer(raw: dict) -> LayerSpec:
    return LayerSpec(
        file=str(raw["file"]),
        name=str(raw.get("name", "")),
        blend_mode=str(raw.get("blend_mode", "norm")),
        opacity=float(raw.get("opacity", 1.0)),
    )


def load_template(template_dir: Path) -> TemplateSpec:
    """Lädt eine einzelne Vorlage aus einem Verzeichnis mit `template.json`."""
    meta_path = template_dir / "template.json"
    data = json.loads(meta_path.read_text(encoding="utf-8"))
    so_raw = data["smart_object"]
    smart_object = SmartObjectSpec(
        width=int(round(float(so_raw["width"]))),
        height=int(round(float(so_raw["height"]))),
        quad=[[float(c[0]), float(c[1])] for c in so_raw["quad"]],
        warp_mesh=(
            [[float(p[0]), float(p[1])] for p in so_raw["warp_mesh"]]
            if so_raw.get("warp_mesh")
            else None
        ),
        blend_mode=str(so_raw.get("blend_mode", "norm")),
        opacity=float(so_raw.get("opacity", 1.0)),
        mask_file=so_raw.get("mask_file"),
    )
    return TemplateSpec(
        id=str(data["id"]),
        display_name=str(data["display_name"]),
        export_suffix=str(data.get("export_suffix", data["id"])),
        format_label=str(data.get("format_label", "")),
        aspect_ratio=float(
            data.get(
                "aspect_ratio",
                smart_object.width / max(smart_object.height, 1),
            )
        ),
        canvas_width=int(data.get("canvas_width", 1024)),
        canvas_height=int(data.get("canvas_height", 1024)),
        smart_object=smart_object,
        below_layers=[_parse_layer(item) for item in data.get("below_layers", [])],
        above_layers=[_parse_layer(item) for item in data.get("above_layers", [])],
        preview_file=str(data.get("preview_file", "preview.png")),
        optional_bg_color=data.get("optional_bg_color"),
        root_dir=template_dir,
    )


def _template_sort_key(template: TemplateSpec) -> tuple[int, str]:
    try:
        idx = PREFERRED_TEMPLATE_ORDER.index(template.id)
    except ValueError:
        idx = len(PREFERRED_TEMPLATE_ORDER)
    return (idx, template.display_name.lower())


def discover_templates(templates_dir: Path) -> list[TemplateSpec]:
    """Findet und lädt alle gültigen Vorlagen-Pakete in `templates_dir`."""
    if not templates_dir.is_dir():
        return []
    templates: list[TemplateSpec] = []
    for entry in templates_dir.iterdir():
        if entry.is_dir() and (entry / "template.json").is_file():
            templates.append(load_template(entry))
    templates.sort(key=_template_sort_key)
    return templates
