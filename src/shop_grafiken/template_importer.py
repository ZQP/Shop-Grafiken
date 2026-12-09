"""PSD-Template-Compiler: überführt Photoshop-Vorlagen in schnelle Template-Pakete."""

from __future__ import annotations

import io
import json
import re
from dataclasses import dataclass, replace
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from PIL import Image, ImageOps
from psd_tools import PSDImage
from psd_tools.constants import Tag

from shop_grafiken.engine.cover_scaler import scale_cover
from shop_grafiken.engine.warp import warp_cover_to_canvas
from shop_grafiken.models import LayerSpec, SmartObjectSpec


@dataclass(frozen=True)
class TemplatePresetMeta:
    """Bekannte Metadaten und ZQP-Exportnamen für die Standard-Vorlagen."""

    display_name: str
    export_suffix: str
    format_label: str


KNOWN_TEMPLATES: dict[str, TemplatePresetMeta] = {
    "mockup-flyer": TemplatePresetMeta(
        display_name="Flyer",
        export_suffix="Flyer",
        format_label="DIN lang",
    ),
    "mockup-hand-flyer": TemplatePresetMeta(
        display_name="Flyer (mit Hand)",
        export_suffix="Flyer-mit-Hand",
        format_label="DIN lang",
    ),
    "mockup-magazin": TemplatePresetMeta(
        display_name="Magazin / Ratgeber",
        export_suffix="Magazin",
        format_label="Magazin",
    ),
    "mockup-hand-magazin": TemplatePresetMeta(
        display_name="Magazin / Ratgeber (mit Hand)",
        export_suffix="Magazin-mit-Hand",
        format_label="Magazin",
    ),
    "mockup-poster": TemplatePresetMeta(
        display_name="Poster / A4",
        export_suffix="Poster",
        format_label="DIN A4",
    ),
    "mockup-tablet": TemplatePresetMeta(
        display_name="Tablet",
        export_suffix="Tablet",
        format_label="Magazin / Tablet",
    ),
    "mockup-hand-tablet": TemplatePresetMeta(
        display_name="Tablet (mit Hand)",
        export_suffix="Tablet-mit-Hand",
        format_label="DIN A4",
    ),
}


def derive_template_id(psd_path: Path) -> str:
    """Leitet eine saubere Vorlagen-ID aus dem PSD-Dateinamen ab."""
    stem = psd_path.stem
    stem = re.sub(r"[_-]?1024x1024(?:px)?$", "", stem, flags=re.IGNORECASE)
    return stem.strip("_- ") or psd_path.stem


def _extract_full_mask(layer, canvas_w: int, canvas_h: int) -> Image.Image | None:
    mask = layer.mask
    if mask is None or mask.disabled:
        return None
    mask_pil = mask.topil()
    if mask_pil is None:
        return None
    bg = int(getattr(mask, "background_color", 0))
    full_mask = Image.new("L", (canvas_w, canvas_h), bg)
    full_mask.paste(mask_pil.convert("L"), (int(mask.left), int(mask.top)))
    return full_mask


def _layer_to_canvas_rgba(layer, canvas_w: int, canvas_h: int) -> Image.Image:
    pil_img = layer.topil()
    if pil_img is None:
        return Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    rgba = pil_img.convert("RGBA")
    canvas = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    canvas.paste(rgba, (int(layer.left), int(layer.top)))

    mask_img = _extract_full_mask(layer, canvas_w, canvas_h)
    if mask_img is not None:
        arr = np.asarray(canvas, dtype=np.float32)
        m_arr = np.asarray(mask_img, dtype=np.float32) / 255.0
        arr[:, :, 3] = np.clip(arr[:, :, 3] * m_arr, 0.0, 255.0)
        canvas = Image.fromarray(arr.astype(np.uint8), mode="RGBA")
    return canvas


def _extract_warp_mesh(so) -> list[list[float]] | None:
    warp = getattr(so, "warp", None)
    if not warp:
        return None
    env = warp.get(b"customEnvelopeWarp")
    if not env:
        return None
    mp = env.get(b"meshPoints")
    if not mp or b"Hrzn" not in mp or b"Vrtc" not in mp:
        return None
    xs = [float(v) for v in mp[b"Hrzn"].values]
    ys = [float(v) for v in mp[b"Vrtc"].values]
    if len(xs) != 16 or len(ys) != 16:
        return None
    pts = [[x, y] for x, y in zip(xs, ys)]
    c00, c03, c30, c33 = pts[0], pts[3], pts[12], pts[15]
    max_dev = 0.0
    for r in range(4):
        v = r / 3.0
        for c in range(4):
            u = c / 3.0
            bx = (
                (1 - u) * (1 - v) * c00[0]
                + u * (1 - v) * c03[0]
                + (1 - u) * v * c30[0]
                + u * v * c33[0]
            )
            by = (
                (1 - u) * (1 - v) * c00[1]
                + u * (1 - v) * c03[1]
                + (1 - u) * v * c30[1]
                + u * v * c33[1]
            )
            px, py = pts[r * 4 + c]
            dev = ((px - bx) ** 2 + (py - by) ** 2) ** 0.5
            if dev > max_dev:
                max_dev = dev
    return pts if max_dev > 0.5 else None


def _extract_embedded_cover_from_layer(layer) -> np.ndarray | None:
    so = getattr(layer, "smart_object", None)
    if so is None or not so.data:
        return None
    data = so.data
    ftype = (so.filetype or "").lower()
    if ftype in ("8bps", "8bpb", "psd", "psb"):
        img = PSDImage.open(io.BytesIO(data)).topil()
    elif ftype == "pdf":
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if doc.page_count == 0:
                return None
            pix = doc.load_page(0).get_pixmap(
                matrix=pymupdf.Matrix(2, 2),
                colorspace=pymupdf.csRGB,
                alpha=False,
            )
            return np.ascontiguousarray(
                np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                    pix.height, pix.width, 3
                )
            )
    else:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))

    if img is None:
        return None
    if img.mode in ("RGBA", "LA") or (
        img.mode == "P" and "transparency" in img.info
    ):
        bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
        rgb = Image.alpha_composite(bg, img.convert("RGBA")).convert("RGB")
    else:
        rgb = img.convert("RGB")
    return np.ascontiguousarray(np.asarray(rgb, dtype=np.uint8))


def _calibrate_warped_smart_object(
    layer,
    spec: SmartObjectSpec,
    canvas_w: int,
    canvas_h: int,
    mask_img: Image.Image | None,
) -> SmartObjectSpec:
    """Kalibriert gekrümmte Warp-Vorlagen mittels SIFT+RANSAC gegen das PSD-Layer."""
    if spec.warp_mesh is None:
        return spec
    emb = _extract_embedded_cover_from_layer(layer)
    ct_pil = layer.topil()
    if emb is None or ct_pil is None:
        return spec

    ct_canvas = _layer_to_canvas_rgba(layer, canvas_w, canvas_h)
    ct_arr = np.asarray(ct_canvas, dtype=np.float32) / 255.0
    ct_a = ct_arr[:, :, 3:4]
    ct_white_f = ct_arr[:, :, :3] * ct_a + (1.0 - ct_a)
    ct_white_u8 = np.clip(np.rint(ct_white_f * 255.0), 0, 255).astype(np.uint8)

    sift = cv2.SIFT_create()
    kp1, des1 = sift.detectAndCompute(cv2.cvtColor(emb, cv2.COLOR_RGB2GRAY), None)
    kp2, des2 = sift.detectAndCompute(
        cv2.cvtColor(ct_white_u8, cv2.COLOR_RGB2GRAY), None
    )
    if des1 is None or des2 is None or len(kp1) < 20 or len(kp2) < 20:
        return spec

    matches = cv2.BFMatcher().knnMatch(des1, des2, k=2)
    good = [m for pair in matches if len(pair) == 2 for m, n in [pair] if m.distance < 0.72 * n.distance]
    if len(good) < 20:
        return spec

    src_pts = np.float32([kp1[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst_pts = np.float32([kp2[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    homography, inliers = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 3.0)
    if homography is None or inliers is None or int(inliers.sum()) < 20:
        return spec

    emb_h, emb_w = emb.shape[:2]
    corners = np.float32([[[0.0, 0.0], [emb_w, 0.0], [emb_w, emb_h], [0.0, emb_h]]])
    cal_quad = [
        [float(pt[0]), float(pt[1])]
        for pt in cv2.perspectiveTransform(corners, homography)[0]
    ]
    cal_spec = replace(spec, quad=cal_quad, warp_mesh=None)

    scaled = scale_cover(emb, spec.width, spec.height, mode="stretch")
    mask_arr = (
        np.asarray(mask_img.convert("L"), dtype=np.float32) / 255.0
        if mask_img is not None
        else None
    )

    def _mae_vs_layer(cand_spec: SmartObjectSpec) -> float:
        warped = warp_cover_to_canvas(scaled, cand_spec, canvas_w, canvas_h, supersample=2)
        if mask_arr is not None:
            warped = warped.copy()
            warped[:, :, 3] *= mask_arr
        wa = warped[:, :, 3:4]
        w_white = warped[:, :, :3] * wa + (1.0 - wa)
        return float(np.mean(np.abs(w_white - ct_white_f)))

    if _mae_vs_layer(cal_spec) < _mae_vs_layer(spec):
        return cal_spec
    return spec


def _extract_smart_object_spec(
    layer,
    canvas_w: int,
    canvas_h: int,
    out_dir: Path,
    opacity: float,
) -> SmartObjectSpec:
    so = layer.smart_object
    sold = layer.tagged_blocks.get_data(Tag.SMART_OBJECT_LAYER_DATA1)
    size_dict = sold.data.get(b"Sz  ", {})
    so_w = int(round(float(size_dict.get(b"Wdth", layer.width))))
    so_h = int(round(float(size_dict.get(b"Hght", layer.height))))

    tb = list(so.transform_box)
    quad = [
        [float(tb[0]), float(tb[1])],
        [float(tb[2]), float(tb[3])],
        [float(tb[4]), float(tb[5])],
        [float(tb[6]), float(tb[7])],
    ]
    warp_mesh = _extract_warp_mesh(so)

    mask_file: str | None = None
    mask_img = _extract_full_mask(layer, canvas_w, canvas_h)
    if mask_img is not None:
        mask_file = "cover_mask.png"
        mask_img.save(out_dir / mask_file, format="PNG", optimize=True)

    blend_key = layer.blend_mode.value.decode("ascii", errors="replace")
    spec = SmartObjectSpec(
        width=so_w,
        height=so_h,
        quad=quad,
        warp_mesh=warp_mesh,
        blend_mode=blend_key,
        opacity=opacity,
        mask_file=mask_file,
    )
    return _calibrate_warped_smart_object(layer, spec, canvas_w, canvas_h, mask_img)


def _iter_visible_leaf_layers(container, parent_opacity: float = 1.0):
    for child in container:
        if not child.visible:
            yield child, False, 0.0
            continue
        eff_op = parent_opacity * (float(child.opacity) / 255.0)
        if child.is_group():
            yield from _iter_visible_leaf_layers(child, eff_op)
        else:
            yield child, True, eff_op


def compile_psd_template(psd_path: Path, output_root: Path) -> Path:
    """Kompiliert eine PSD-Mockup-Vorlage in ein eigenständiges Template-Paket."""
    psd = PSDImage.open(psd_path)
    tpl_id = derive_template_id(psd_path)
    out_dir = output_root / tpl_id
    out_dir.mkdir(parents=True, exist_ok=True)

    canvas_w, canvas_h = psd.width, psd.height
    optional_bg_color: str | None = None
    below_layers: list[LayerSpec] = []
    above_layers: list[LayerSpec] = []
    cover_spec: SmartObjectSpec | None = None
    below_idx = 0
    above_idx = 0

    for layer, is_vis, eff_op in _iter_visible_leaf_layers(psd):
        name_clean = layer.name.strip()
        if not is_vis:
            if "fcfaf8" in name_clean.lower():
                optional_bg_color = "#FCFAF8"
            continue

        is_cover = layer.kind == "smartobject" and "cover" in name_clean.lower()
        if is_cover and cover_spec is None:
            cover_spec = _extract_smart_object_spec(
                layer, canvas_w, canvas_h, out_dir, eff_op
            )
            continue

        canvas_img = _layer_to_canvas_rgba(layer, canvas_w, canvas_h)
        blend_key = layer.blend_mode.value.decode("ascii", errors="replace")
        if cover_spec is None:
            below_idx += 1
            fname = f"below_{below_idx:02d}.png"
            below_layers.append(
                LayerSpec(file=fname, name=name_clean, blend_mode=blend_key, opacity=eff_op)
            )
        else:
            above_idx += 1
            fname = f"above_{above_idx:02d}.png"
            above_layers.append(
                LayerSpec(file=fname, name=name_clean, blend_mode=blend_key, opacity=eff_op)
            )
        canvas_img.save(out_dir / fname, format="PNG", optimize=True)

    if cover_spec is None:
        raise ValueError(f"Kein Cover-Smart-Object in {psd_path.name} gefunden.")

    preview = psd.topil().convert("RGBA")
    preview.thumbnail((256, 256), Image.Resampling.LANCZOS)
    preview.save(out_dir / "preview.png", format="PNG", optimize=True)

    preset = KNOWN_TEMPLATES.get(tpl_id)
    display_name = preset.display_name if preset else tpl_id
    export_suffix = preset.export_suffix if preset else tpl_id
    format_label = (
        preset.format_label
        if preset
        else f"{cover_spec.width}×{cover_spec.height}"
    )

    payload = {
        "id": tpl_id,
        "display_name": display_name,
        "export_suffix": export_suffix,
        "format_label": format_label,
        "aspect_ratio": round(cover_spec.width / max(cover_spec.height, 1), 4),
        "canvas_width": canvas_w,
        "canvas_height": canvas_h,
        "preview_file": "preview.png",
        "optional_bg_color": optional_bg_color,
        "smart_object": {
            "width": cover_spec.width,
            "height": cover_spec.height,
            "quad": cover_spec.quad,
            "warp_mesh": cover_spec.warp_mesh,
            "blend_mode": cover_spec.blend_mode,
            "opacity": cover_spec.opacity,
            "mask_file": cover_spec.mask_file,
        },
        "below_layers": [
            {
                "file": lyr.file,
                "name": lyr.name,
                "blend_mode": lyr.blend_mode,
                "opacity": lyr.opacity,
            }
            for lyr in below_layers
        ],
        "above_layers": [
            {
                "file": lyr.file,
                "name": lyr.name,
                "blend_mode": lyr.blend_mode,
                "opacity": lyr.opacity,
            }
            for lyr in above_layers
        ],
    }
    (out_dir / "template.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return out_dir
