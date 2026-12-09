"""Render- und Verarbeitungs-Engine für PDF-Cover und Mockup-Vorlagen."""

from shop_grafiken.engine.compositor import render_cover_image, render_pdf_to_template
from shop_grafiken.engine.cover_scaler import scale_cover
from shop_grafiken.engine.pdf_loader import (
    SUPPORTED_IMAGE_EXTENSIONS,
    SUPPORTED_INPUT_EXTENSIONS,
    inspect_cover_source,
    inspect_pdf,
    is_supported_input,
    load_cover_source,
    render_pdf_page,
)

__all__ = [
    "SUPPORTED_IMAGE_EXTENSIONS",
    "SUPPORTED_INPUT_EXTENSIONS",
    "inspect_cover_source",
    "inspect_pdf",
    "is_supported_input",
    "load_cover_source",
    "render_cover_image",
    "render_pdf_page",
    "render_pdf_to_template",
    "scale_cover",
]
