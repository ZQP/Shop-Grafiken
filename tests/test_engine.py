"""Automatisierte Tests für Engine, CLI, Bild/PDF-Import und Windows-GUI."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pymupdf
import pytest
from PIL import Image

from shop_grafiken import cli
from shop_grafiken.engine.blend import composite_layer
from shop_grafiken.engine.compositor import render_cover_image, render_pdf_to_template
from shop_grafiken.engine.cover_scaler import scale_cover
from shop_grafiken.engine.pdf_loader import (
    inspect_cover_source,
    load_cover_source,
    render_pdf_page,
)
from shop_grafiken.engine.warp import warp_cover_to_canvas
from shop_grafiken.models import RenderOptions, SmartObjectSpec, discover_templates
from shop_grafiken.paths import get_templates_dir


def _make_pdf(
    path: Path,
    width_mm: float,
    height_mm: float,
    *,
    with_bleed: bool = False,
) -> Path:
    pt_per_mm = 72.0 / 25.4
    w_pt = width_mm * pt_per_mm
    h_pt = height_mm * pt_per_mm
    bleed = 10.0 * pt_per_mm if with_bleed else 0.0

    doc = pymupdf.open()
    page = doc.new_page(width=w_pt + 2 * bleed, height=h_pt + 2 * bleed)
    if with_bleed:
        # Schwarze Beschnittmarke / Anschnitt außerhalb der TrimBox
        page.draw_rect(
            pymupdf.Rect(0, 0, w_pt + 2 * bleed, h_pt + 2 * bleed),
            color=None,
            fill=(0, 0, 0),
        )
        trim_rect = pymupdf.Rect(bleed, bleed, bleed + w_pt, bleed + h_pt)
        page.draw_rect(trim_rect, color=None, fill=(1, 1, 1))
        page.set_trimbox(trim_rect)
        origin_x, origin_y = bleed, bleed
    else:
        page.draw_rect(pymupdf.Rect(0, 0, w_pt, h_pt), color=None, fill=(1, 1, 1))
        origin_x, origin_y = 0.0, 0.0

    # Kopfzeile + Titel + Illustration
    page.draw_rect(
        pymupdf.Rect(origin_x + 20, origin_y + 20, origin_x + w_pt - 20, origin_y + 50),
        fill=(0.15, 0.4, 0.5),
    )
    page.insert_text(
        pymupdf.Point(origin_x + 30, origin_y + 110),
        "ZQP Test-Ratgeber",
        fontsize=20,
        color=(0.55, 0.1, 0.05),
    )
    page.draw_circle(
        pymupdf.Point(origin_x + w_pt / 2, origin_y + h_pt * 0.65),
        min(w_pt, h_pt) * 0.28,
        color=(0.8, 0.8, 0.8),
        fill=(0.93, 0.96, 0.94),
    )
    doc.save(path)
    doc.close()
    return path


def test_discover_all_seven_templates() -> None:
    templates = discover_templates(get_templates_dir())
    ids = [t.id for t in templates]
    assert ids == [
        "mockup-flyer",
        "mockup-hand-flyer",
        "mockup-magazin",
        "mockup-hand-magazin",
        "mockup-tablet",
        "mockup-hand-tablet",
        "mockup-poster",
    ]
    suffixes = {t.id: t.export_suffix for t in templates}
    assert suffixes["mockup-hand-magazin"] == "Magazin-mit-Hand"
    assert suffixes["mockup-hand-tablet"] == "Tablet-mit-Hand"
    assert suffixes["mockup-flyer"] == "Flyer"

    hand_mag = next(t for t in templates if t.id == "mockup-hand-magazin")
    assert hand_mag.smart_object.mask_file == "cover_mask.png"
    assert hand_mag.smart_object.blend_mode == "lbrn"


def test_bezier_warp_engine() -> None:
    cover = np.full((200, 150, 3), (220, 40, 40), dtype=np.uint8)
    mesh = []
    for r in range(4):
        y = (r / 3.0) * 200.0
        for c in range(4):
            x = (c / 3.0) * 150.0
            dy = -10.0 if r == 0 and c in (1, 2) else 0.0
            mesh.append([x, y + dy])
    so = SmartObjectSpec(
        width=150,
        height=200,
        quad=[[100.0, 100.0], [400.0, 110.0], [390.0, 510.0], [95.0, 500.0]],
        warp_mesh=mesh,
        blend_mode="norm",
        opacity=1.0,
        mask_file=None,
    )
    out = warp_cover_to_canvas(cover, so, canvas_w=600, canvas_h=600, supersample=1)
    assert out.shape == (600, 600, 4)
    assert out[300, 250, 3] > 0.99
    assert out[10, 10, 3] == 0.0


def test_pdf_trimbox_removes_bleed(tmp_path: Path) -> None:
    pdf_path = _make_pdf(tmp_path / "bleed_a4.pdf", 210, 297, with_bleed=True)
    info = inspect_cover_source(pdf_path, use_trimbox=True)
    assert info.source_kind == "pdf"
    assert info.has_trimbox is True
    assert abs(info.width_mm - 210.0) < 1.5
    assert abs(info.height_mm - 297.0) < 1.5

    trimmed = render_pdf_page(pdf_path, target_min_side=600, use_trimbox=True)
    # Innenpixel direkt hinter der TrimBox-Kante müssen weiß (ohne schwarzen Beschnitt) sein
    assert np.all(trimmed[2, 2] > 245)

    untrimmed = render_pdf_page(pdf_path, target_min_side=600, use_trimbox=False)
    assert np.all(untrimmed[2, 2] < 15)


def test_load_image_alpha_and_exif(tmp_path: Path) -> None:
    rgba_path = tmp_path / "alpha_cover.png"
    rgba = Image.new("RGBA", (400, 600), (0, 0, 0, 0))
    for y in range(100, 500):
        for x in range(100, 300):
            rgba.putpixel((x, y), (20, 120, 180, 255))
    rgba.save(rgba_path)

    info = inspect_cover_source(rgba_path)
    assert info.source_kind == "image"
    assert info.pixel_size == (400, 600)
    rgb = load_cover_source(rgba_path)
    assert rgb.shape == (600, 400, 3)
    assert tuple(rgb[0, 0]) == (255, 255, 255)
    assert tuple(rgb[300, 200]) == (20, 120, 180)

    # EXIF Orientation=6 (90 deg CW rotation when displayed)
    exif_path = tmp_path / "rotated.jpg"
    raw = Image.new("RGB", (600, 400), (30, 60, 90))
    exif = Image.Exif()
    exif[0x0112] = 6
    raw.save(exif_path, exif=exif)
    rot_info = inspect_cover_source(exif_path)
    assert rot_info.pixel_size == (400, 600)
    assert load_cover_source(exif_path).shape == (600, 400, 3)


def test_scale_cover_all_modes() -> None:
    src = np.full((1000, 500, 3), (240, 248, 245), dtype=np.uint8)
    src[200:800, 100:400] = (180, 30, 30)

    cov = scale_cover(src, 576, 785, mode="cover")
    assert cov.shape == (785, 576, 3)

    cont = scale_cover(src, 800, 800, mode="contain_bg")
    assert cont.shape == (800, 800, 3)
    assert tuple(cont[10, 10]) == (240, 248, 245)

    strt = scale_cover(src, 600, 700, mode="stretch")
    assert strt.shape == (700, 600, 3)


def test_blend_modes() -> None:
    dst = np.array([[[0.8, 0.5, 0.2, 1.0]]], dtype=np.float32)
    src = np.array([[[0.5, 0.5, 0.5, 1.0]]], dtype=np.float32)
    mul = composite_layer(dst, src, blend_mode="mul ", opacity=1.0)
    assert np.allclose(mul[0, 0, :3], [0.4, 0.25, 0.1], atol=1e-4)

    lbrn = composite_layer(dst, src, blend_mode="lbrn", opacity=1.0)
    assert np.allclose(lbrn[0, 0, :3], [0.3, 0.0, 0.0], atol=1e-4)


def test_render_all_templates_1024(tmp_path: Path) -> None:
    pdf_path = _make_pdf(tmp_path / "ZQP_Kurzratgeber_Test.pdf", 148, 210)
    templates = discover_templates(get_templates_dir())
    cover_rgb = load_cover_source(pdf_path)

    for tpl in templates:
        out_trans = render_cover_image(
            cover_rgb,
            tpl,
            RenderOptions(scale_mode="cover", background_color=None),
        )
        assert out_trans.size == (1024, 1024)
        assert out_trans.mode == "RGBA"
        arr = np.asarray(out_trans)
        # Rechte obere Ecke muss transparent sein (kein harter weißer Kasten)
        assert arr[0, 1023, 3] == 0
        # Bildmitte hat sichtbaren Inhalt
        assert arr[450:550, 450:550, 3].max() > 200

    # Mit optionalem Hintergrund #FCFAF8
    out_bg = render_pdf_to_template(
        pdf_path,
        templates[0],
        RenderOptions(scale_mode="cover", background_color="#FCFAF8"),
    )
    arr_bg = np.asarray(out_bg)
    assert tuple(arr_bg[0, 0]) == (252, 250, 248, 255)


def test_cli_export_pdf_and_image(tmp_path: Path) -> None:
    pdf_path = _make_pdf(tmp_path / "Medikation.pdf", 148, 210)
    out_pdf = tmp_path / "out_pdf"
    rc = cli.main(
        [
            str(pdf_path),
            "--templates",
            "mockup-flyer,mockup-hand-magazin",
            "--out-dir",
            str(out_pdf),
        ]
    )
    assert rc == 0
    assert (out_pdf / "Medikation-Flyer.png").is_file()
    assert (out_pdf / "Medikation-Magazin-mit-Hand.png").is_file()

    img_path = tmp_path / "Diskurs_Titel.jpg"
    Image.new("RGB", (800, 1100), (245, 245, 240)).save(img_path)
    out_img = tmp_path / "out_img"
    rc2 = cli.main(
        [
            str(img_path),
            "--templates",
            "mockup-tablet",
            "--scale-mode",
            "contain_bg",
            "--out-dir",
            str(out_img),
        ]
    )
    assert rc2 == 0
    out_png = out_img / "Diskurs_Titel-Tablet.png"
    assert out_png.is_file()
    with Image.open(out_png) as im:
        assert im.size == (1024, 1024)


def test_gui_offscreen_smoke(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from shop_grafiken.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow(templates_dir=get_templates_dir(), auto_check_updates=False)

    pdf_path = _make_pdf(tmp_path / "Test.pdf", 148, 210)
    win.load_pdf(pdf_path)
    assert win.trimbox_check.isEnabled() is True
    assert win.btn_export.isEnabled() is True

    img_path = tmp_path / "TestBild.png"
    Image.new("RGB", (600, 800), (255, 255, 255)).save(img_path)
    win.load_source(img_path)
    assert win.trimbox_check.isEnabled() is False
    assert "Bilddatei" in win.pdf_meta_label.text()
    win.close()
    app.processEvents()
