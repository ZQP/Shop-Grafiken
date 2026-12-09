"""Mathematische und visuelle Genauigkeitsprüfung gegen Photoshop-Komposite."""

from __future__ import annotations

import argparse
import io
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageOps
from psd_tools import PSDImage

from shop_grafiken.engine.compositor import render_cover_image
from shop_grafiken.engine.pdf_loader import load_cover_source
from shop_grafiken.models import RenderOptions, discover_templates
from shop_grafiken.paths import get_templates_dir
from shop_grafiken.template_importer import derive_template_id


def _extract_embedded_cover_rgb(psd: PSDImage) -> np.ndarray:
    for layer in psd.descendants():
        if not layer.is_group() and layer.visible and layer.kind == "smartobject":
            if "cover" in layer.name.lower():
                so = layer.smart_object
                data = so.data
                ftype = (so.filetype or "").lower()
                if ftype in ("8bps", "8bpb", "psd", "psb"):
                    sub = PSDImage.open(io.BytesIO(data))
                    img = sub.topil()
                elif ftype == "pdf":
                    with pymupdf.open(stream=data, filetype="pdf") as doc:
                        pix = doc.load_page(0).get_pixmap(
                            matrix=pymupdf.Matrix(2, 2),
                            colorspace=pymupdf.csRGB,
                            alpha=False,
                        )
                        return np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                            pix.height, pix.width, 3
                        )
                else:
                    img = Image.open(io.BytesIO(data))
                    img = ImageOps.exif_transpose(img)

                if img.mode in ("RGBA", "LA"):
                    bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
                    rgb = Image.alpha_composite(bg, img.convert("RGBA")).convert("RGB")
                else:
                    rgb = img.convert("RGB")
                return np.asarray(rgb, dtype=np.uint8)
    raise ValueError("Kein Cover-Smart-Object gefunden.")


def _compare_rgba(ref: Image.Image, test: Image.Image) -> tuple[float, float, float]:
    a = np.asarray(ref.convert("RGBA"), dtype=np.float32)
    b = np.asarray(test.convert("RGBA"), dtype=np.float32)
    a_w = a[:, :, :3] * (a[:, :, 3:4] / 255.0) + 255.0 * (1.0 - a[:, :, 3:4] / 255.0)
    b_w = b[:, :, :3] * (b[:, :, 3:4] / 255.0) + 255.0 * (1.0 - b[:, :, 3:4] / 255.0)
    mae_w = float(np.mean(np.abs(a_w - b_w)))
    mae_a = float(np.mean(np.abs(a[:, :, 3] - b[:, :, 3])))
    mse = float(np.mean((a_w - b_w) ** 2))
    psnr = 99.99 if mse < 1e-8 else float(10.0 * np.log10((255.0**2) / mse))
    return mae_w, mae_a, psnr


def _save_side_by_side(ref: Image.Image, test: Image.Image, out_path: Path) -> None:
    a = np.asarray(ref.convert("RGBA"), dtype=np.float32)
    b = np.asarray(test.convert("RGBA"), dtype=np.float32)
    a_w = a[:, :, :3] * (a[:, :, 3:4] / 255.0) + 255.0 * (1.0 - a[:, :, 3:4] / 255.0)
    b_w = b[:, :, :3] * (b[:, :, 3:4] / 255.0) + 255.0 * (1.0 - b[:, :, 3:4] / 255.0)
    diff_vis = np.clip(np.abs(a_w - b_w) * 5.0, 0, 255).astype(np.uint8)
    diff_img = Image.fromarray(diff_vis, mode="RGB").convert("RGBA")

    canvas = Image.new("RGBA", (1024 * 3, 1024), (255, 255, 255, 255))
    canvas.paste(ref.convert("RGBA"), (0, 0), ref.convert("RGBA"))
    canvas.paste(test.convert("RGBA"), (1024, 0), test.convert("RGBA"))
    canvas.paste(diff_img, (2048, 0))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Prüft die Render-Genauigkeit kompilierter Vorlagen gegen Photoshop-PSDs."
    )
    parser.add_argument(
        "--psd-dir",
        type=Path,
        required=True,
        help="Ordner mit den Original-PSD-Vorlagen (mockup-*.psd)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("output/fidelity_check"),
        help="Ausgabeordner für Vergleichsbilder",
    )
    parser.add_argument("--medikation-psd", type=Path, default=None)
    parser.add_argument("--medikation-png", type=Path, default=None)
    parser.add_argument("--diskurs-psd", type=Path, default=None)
    parser.add_argument("--sample-cover", type=Path, default=None)
    args = parser.parse_args(argv)

    templates = {t.id: t for t in discover_templates(get_templates_dir())}
    psd_dir = args.psd_dir
    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    worst_mae = 0.0
    for psd_path in sorted(psd_dir.glob("mockup-*.psd")):
        tpl_id = derive_template_id(psd_path)
        tpl = templates[tpl_id]
        psd = PSDImage.open(psd_path)
        ref = psd.topil().convert("RGBA")
        cover_rgb = _extract_embedded_cover_rgb(psd)
        ours = render_cover_image(
            cover_rgb,
            tpl,
            RenderOptions(scale_mode="stretch", background_color=None),
        )
        mae_w, mae_a, psnr = _compare_rgba(ref, ours)
        worst_mae = max(worst_mae, mae_w)
        print(
            f"{tpl_id:24s} | MAE_white={mae_w:5.2f}/255 | "
            f"MAE_alpha={mae_a:5.2f}/255 | PSNR={psnr:5.2f} dB"
        )
        _save_side_by_side(ref, ours, out_dir / f"{tpl_id}_compare.png")

    prod_cases = [
        ("REAL Medikation Export", args.medikation_psd, args.medikation_png, "REAL_Medikation_compare.png"),
        ("REAL Diskurs PSD", args.diskurs_psd, None, "REAL_Diskurs_compare.png"),
    ]
    for label, psd_p, png_p, out_name in prod_cases:
        if psd_p is None or not psd_p.is_file():
            continue
        p_obj = PSDImage.open(psd_p)
        p_cover = _extract_embedded_cover_rgb(p_obj)
        p_ours = render_cover_image(
            p_cover,
            templates["mockup-hand-magazin"],
            RenderOptions(scale_mode="stretch", background_color=None),
        )
        if png_p is not None and png_p.is_file():
            with Image.open(png_p) as ref_img:
                mae_w, mae_a, psnr = _compare_rgba(ref_img, p_ours)
                print(
                    f"{label:24s} | MAE_white={mae_w:5.2f}/255 | "
                    f"MAE_alpha={mae_a:5.2f}/255 | PSNR={psnr:5.2f} dB"
                )
                _save_side_by_side(ref_img, p_ours, out_dir / out_name)
        else:
            ref_img = p_obj.topil().convert("RGBA")
            mae_w, mae_a, psnr = _compare_rgba(ref_img, p_ours)
            print(
                f"{label:24s} | MAE_white={mae_w:5.2f}/255 | "
                f"MAE_alpha={mae_a:5.2f}/255 | PSNR={psnr:5.2f} dB"
            )
            _save_side_by_side(ref_img, p_ours, out_dir / out_name)

    if args.sample_cover is not None and args.sample_cover.is_file():
        cover_rgb = load_cover_source(args.sample_cover)
        for tid in ("mockup-hand-magazin", "mockup-magazin", "mockup-tablet", "mockup-hand-tablet"):
            rendered = render_cover_image(
                cover_rgb,
                templates[tid],
                RenderOptions(scale_mode="cover", background_color=None),
            )
            rendered.save(out_dir / f"sample_{tid}.png", format="PNG")
        print("Saved sample renders to", out_dir)

    return 0 if worst_mae < 5.0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
