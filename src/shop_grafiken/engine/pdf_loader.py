"""Laden und hochauflösendes Rendern von Cover-Quellen (PDF Seite 1 oder Bilddatei)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageOps

from shop_grafiken.models import PdfInfo

PT_TO_MM = 25.4 / 72.0
MAX_RENDER_LONG_SIDE = 4000
SUPPORTED_IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
)
SUPPORTED_INPUT_EXTENSIONS: frozenset[str] = SUPPORTED_IMAGE_EXTENSIONS | {".pdf"}


def is_supported_input(path: Path) -> bool:
    """Prüft, ob die Dateiendung als PDF- oder Bild-Eingabe unterstützt wird."""
    return Path(path).suffix.lower() in SUPPORTED_INPUT_EXTENSIONS


def is_image_file(path: Path) -> bool:
    """Prüft, ob die Datei eine unterstützte Bilddatei ist."""
    return Path(path).suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS


def _rects_close(a: pymupdf.Rect, b: pymupdf.Rect, tol: float = 1.0) -> bool:
    return (
        abs(a.x0 - b.x0) <= tol
        and abs(a.y0 - b.y0) <= tol
        and abs(a.x1 - b.x1) <= tol
        and abs(a.y1 - b.y1) <= tol
    )


def _resolve_clip_rect(page: pymupdf.Page, use_trimbox: bool) -> tuple[pymupdf.Rect, bool]:
    crop = page.cropbox
    trim = page.trimbox
    has_trim = (
        trim is not None
        and not trim.is_empty
        and trim.width > 10
        and trim.height > 10
        and not _rects_close(trim, crop)
    )
    if use_trimbox and has_trim:
        clipped = trim & page.mediabox
        if not clipped.is_empty and clipped.width > 10 and clipped.height > 10:
            return clipped, True
    return crop, has_trim


def _classify_format(width_mm: float, height_mm: float) -> str:
    w, h = sorted((width_mm, height_mm))
    candidates = (
        (105.0, 210.0, "DIN lang"),
        (99.0, 210.0, "DIN lang"),
        (148.0, 210.0, "DIN A5"),
        (210.0, 297.0, "DIN A4"),
        (297.0, 420.0, "DIN A3"),
    )
    for cw, ch, label in candidates:
        if abs(w - cw) <= 4.0 and abs(h - ch) <= 4.0:
            orient = "Hochformat" if height_mm >= width_mm else "Querformat"
            return f"{label} {orient}"
    if abs(width_mm - height_mm) <= 3.0:
        return f"Quadrat ({width_mm:.0f}×{height_mm:.0f} mm)"
    return f"{width_mm:.0f}×{height_mm:.0f} mm"


def inspect_pdf(
    pdf_path: Path,
    page_index: int = 0,
    use_trimbox: bool = True,
) -> PdfInfo:
    """Liest Seitenanzahl, Format und TrimBox-Informationen aus dem PDF."""
    path = Path(pdf_path)
    with pymupdf.open(path) as doc:
        if doc.page_count == 0:
            raise ValueError(f"Das PDF enthält keine Seiten: {path.name}")
        idx = max(0, min(page_index, doc.page_count - 1))
        page = doc.load_page(idx)
        rect, has_trim = _resolve_clip_rect(page, use_trimbox=use_trimbox)
        width_mm = rect.width * PT_TO_MM
        height_mm = rect.height * PT_TO_MM
        return PdfInfo(
            path=path,
            page_count=doc.page_count,
            width_mm=width_mm,
            height_mm=height_mm,
            format_label=_classify_format(width_mm, height_mm),
            aspect_ratio=rect.width / max(rect.height, 1e-6),
            has_trimbox=has_trim,
        )


def render_pdf_page(
    pdf_path: Path,
    target_min_side: int = 1800,
    page_index: int = 0,
    use_trimbox: bool = True,
) -> np.ndarray:
    """Rendert die gewählte PDF-Seite (Standard: Seite 1) als sRGB-NumPy-Array."""
    path = Path(pdf_path)
    with pymupdf.open(path) as doc:
        if doc.page_count == 0:
            raise ValueError(f"Das PDF enthält keine Seiten: {path.name}")
        idx = max(0, min(page_index, doc.page_count - 1))
        page = doc.load_page(idx)
        clip_rect, _ = _resolve_clip_rect(page, use_trimbox=use_trimbox)

        min_pt = max(min(clip_rect.width, clip_rect.height), 1.0)
        max_pt = max(clip_rect.width, clip_rect.height, 1.0)
        scale = max(target_min_side / min_pt, 2.0)
        if max_pt * scale > MAX_RENDER_LONG_SIDE:
            scale = MAX_RENDER_LONG_SIDE / max_pt

        matrix = pymupdf.Matrix(scale, scale)
        pix = page.get_pixmap(
            matrix=matrix,
            colorspace=pymupdf.csRGB,
            alpha=False,
            clip=clip_rect,
        )
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
            pix.height, pix.width, pix.n
        )
        return np.ascontiguousarray(img[:, :, :3])


def _load_image_rgb(image_path: Path) -> np.ndarray:
    """Lädt eine Bilddatei, korrigiert EXIF-Drehung und legt Transparenz auf Weiß."""
    with Image.open(image_path) as raw_img:
        img = ImageOps.exif_transpose(raw_img)
        has_alpha = img.mode in ("RGBA", "LA") or (
            img.mode == "P" and "transparency" in img.info
        )
        if has_alpha:
            rgba = img.convert("RGBA")
            white_bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            rgb = Image.alpha_composite(white_bg, rgba).convert("RGB")
        else:
            rgb = img.convert("RGB")
        return np.ascontiguousarray(np.asarray(rgb, dtype=np.uint8))


def inspect_cover_source(
    source_path: Path,
    page_index: int = 0,
    use_trimbox: bool = True,
) -> PdfInfo:
    """Liest Metadaten aus einer PDF- oder Bilddatei."""
    path = Path(source_path)
    if is_image_file(path):
        with Image.open(path) as raw_img:
            img = ImageOps.exif_transpose(raw_img)
            w, h = img.size
        dpi_x = 72.0
        dpi_y = 72.0
        dpi = raw_img.info.get("dpi")
        if isinstance(dpi, tuple) and len(dpi) >= 2 and dpi[0] > 0 and dpi[1] > 0:
            dpi_x, dpi_y = float(dpi[0]), float(dpi[1])
        return PdfInfo(
            path=path,
            page_count=1,
            width_mm=(w / dpi_x) * 25.4,
            height_mm=(h / dpi_y) * 25.4,
            format_label=f"Bilddatei ({w}×{h} px)",
            aspect_ratio=w / max(h, 1),
            has_trimbox=False,
            source_kind="image",
            pixel_size=(w, h),
        )
    return inspect_pdf(path, page_index=page_index, use_trimbox=use_trimbox)


def load_cover_source(
    source_path: Path,
    target_min_side: int = 1800,
    page_index: int = 0,
    use_trimbox: bool = True,
) -> np.ndarray:
    """Lädt ein PDF (Seite 1) oder eine Bilddatei als sRGB-NumPy-Array."""
    path = Path(source_path)
    if is_image_file(path):
        return _load_image_rgb(path)
    return render_pdf_page(
        path,
        target_min_side=target_min_side,
        page_index=page_index,
        use_trimbox=use_trimbox,
    )
