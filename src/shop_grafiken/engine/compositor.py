"""Zusammensetzen (Compositing) von PDF-Cover und Mockup-Vorlage zum 1024x1024-PNG."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from shop_grafiken.engine.blend import composite_layer
from shop_grafiken.engine.cover_scaler import scale_cover
from shop_grafiken.engine.pdf_loader import load_cover_source
from shop_grafiken.engine.warp import warp_cover_to_canvas
from shop_grafiken.models import LayerSpec, RenderOptions, TemplateSpec


def _parse_hex_color(hex_color: str) -> tuple[float, float, float]:
    clean = hex_color.strip().lstrip("#")
    if len(clean) != 6:
        raise ValueError(f"Ungültige Hex-Farbe: {hex_color!r}")
    r = int(clean[0:2], 16) / 255.0
    g = int(clean[2:4], 16) / 255.0
    b = int(clean[4:6], 16) / 255.0
    return r, g, b


@lru_cache(maxsize=64)
def _load_rgba_layer(path_str: str) -> np.ndarray:
    with Image.open(path_str) as img:
        rgba = img.convert("RGBA")
        return np.asarray(rgba, dtype=np.float32) / 255.0


@lru_cache(maxsize=16)
def _load_mask_layer(path_str: str) -> np.ndarray:
    with Image.open(path_str) as img:
        gray = img.convert("L")
        return np.asarray(gray, dtype=np.float32) / 255.0


def _apply_static_layers(
    canvas: np.ndarray,
    layers: list[LayerSpec],
    root_dir: Path,
) -> np.ndarray:
    for layer in layers:
        layer_arr = _load_rgba_layer(str((root_dir / layer.file).resolve()))
        canvas = composite_layer(
            canvas,
            layer_arr,
            blend_mode=layer.blend_mode,
            opacity=layer.opacity,
        )
    return canvas


def render_cover_image(
    cover_rgb: np.ndarray,
    template: TemplateSpec,
    options: RenderOptions | None = None,
) -> Image.Image:
    """Rendert ein RGB-Cover-Array in eine Vorlage und gibt ein RGBA-PIL-Image zurück."""
    opts = options or RenderOptions()
    w, h = template.canvas_width, template.canvas_height

    if opts.background_color:
        r, g, b = _parse_hex_color(opts.background_color)
        canvas = np.empty((h, w, 4), dtype=np.float32)
        canvas[:, :, 0] = r
        canvas[:, :, 1] = g
        canvas[:, :, 2] = b
        canvas[:, :, 3] = 1.0
    else:
        canvas = np.zeros((h, w, 4), dtype=np.float32)

    canvas = _apply_static_layers(canvas, template.below_layers, template.root_dir)

    so = template.smart_object
    scaled = scale_cover(
        cover_rgb,
        target_width=so.width,
        target_height=so.height,
        mode=opts.scale_mode,
    )
    warped = warp_cover_to_canvas(scaled, so, canvas_w=w, canvas_h=h, supersample=2)

    if so.mask_file:
        mask = _load_mask_layer(str((template.root_dir / so.mask_file).resolve()))
        warped = warped.copy()
        warped[:, :, 3] *= mask

    canvas = composite_layer(
        canvas,
        warped,
        blend_mode=so.blend_mode,
        opacity=so.opacity,
    )
    canvas = _apply_static_layers(canvas, template.above_layers, template.root_dir)

    out_u8 = np.clip(np.rint(canvas * 255.0), 0, 255).astype(np.uint8)
    result = Image.fromarray(out_u8, mode="RGBA")
    if result.size != (opts.output_size, opts.output_size):
        result = result.resize(
            (opts.output_size, opts.output_size),
            resample=Image.Resampling.LANCZOS,
        )
    return result


def render_pdf_to_template(
    pdf_path: Path,
    template: TemplateSpec,
    options: RenderOptions | None = None,
    cached_cover: np.ndarray | None = None,
) -> Image.Image:
    """Rendert ein PDF (Seite 1) oder eine Bilddatei direkt in die angegebene Vorlage."""
    opts = options or RenderOptions()
    cover = (
        cached_cover
        if cached_cover is not None
        else load_cover_source(
            pdf_path,
            page_index=opts.page_index,
            use_trimbox=opts.use_trimbox,
        )
    )
    return render_cover_image(cover, template, opts)
