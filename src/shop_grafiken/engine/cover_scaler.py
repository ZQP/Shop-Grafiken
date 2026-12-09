"""Skalierung des PDF-Covers auf die Zielgröße des Smart Objects (100-%-Füllung)."""

from __future__ import annotations

import cv2
import numpy as np


def _sample_edge_color(cover_rgb: np.ndarray, border_px: int = 4) -> tuple[int, int, int]:
    """Bestimmt die dominante Randfarbe über den Median der äußeren Pixel."""
    h, w = cover_rgb.shape[:2]
    b = max(1, min(border_px, h // 4, w // 4))
    top = cover_rgb[:b, :, :].reshape(-1, 3)
    bottom = cover_rgb[h - b :, :, :].reshape(-1, 3)
    left = cover_rgb[:, :b, :].reshape(-1, 3)
    right = cover_rgb[:, w - b :, :].reshape(-1, 3)
    edges = np.concatenate((top, bottom, left, right), axis=0)
    med = np.median(edges, axis=0)
    return int(round(med[0])), int(round(med[1])), int(round(med[2]))


def _resize_rgb(img: np.ndarray, width: int, height: int) -> np.ndarray:
    src_h, src_w = img.shape[:2]
    if src_w == width and src_h == height:
        return img
    interp = cv2.INTER_AREA if (width < src_w or height < src_h) else cv2.INTER_LANCZOS4
    return cv2.resize(img, (width, height), interpolation=interp)


def scale_cover(
    cover_rgb: np.ndarray,
    target_width: int,
    target_height: int,
    mode: str = "cover",
) -> np.ndarray:
    """Skaliert ein RGB-Cover auf exakt `(target_height, target_width, 3)`.

    Modi:
      - ``cover``: proportional füllen, zentriert zuschneiden (100 % Fläche, kein Rand).
      - ``contain_bg``: proportional einpassen, Ränder mit automatischer Randfarbe füllen.
      - ``stretch``: exakt auf Zielbreite/-höhe strecken.
    """
    src_h, src_w = cover_rgb.shape[:2]
    if target_width <= 0 or target_height <= 0:
        raise ValueError("Zielabmessungen müssen positiv sein.")

    if mode == "stretch":
        return _resize_rgb(cover_rgb, target_width, target_height)

    if mode == "contain_bg":
        scale = min(target_width / src_w, target_height / src_h)
        new_w = max(1, min(target_width, int(round(src_w * scale))))
        new_h = max(1, min(target_height, int(round(src_h * scale))))
        resized = _resize_rgb(cover_rgb, new_w, new_h)
        bg_color = _sample_edge_color(cover_rgb)
        canvas = np.empty((target_height, target_width, 3), dtype=np.uint8)
        canvas[:, :] = bg_color
        x0 = (target_width - new_w) // 2
        y0 = (target_height - new_h) // 2
        canvas[y0 : y0 + new_h, x0 : x0 + new_w] = resized
        return canvas

    if mode == "cover":
        scale = max(target_width / src_w, target_height / src_h)
        new_w = max(target_width, int(round(src_w * scale)))
        new_h = max(target_height, int(round(src_h * scale)))
        resized = _resize_rgb(cover_rgb, new_w, new_h)
        x0 = max(0, (new_w - target_width) // 2)
        y0 = max(0, (new_h - target_height) // 2)
        cropped = resized[y0 : y0 + target_height, x0 : x0 + target_width]
        if cropped.shape[:2] != (target_height, target_width):
            cropped = _resize_rgb(cropped, target_width, target_height)
        return np.ascontiguousarray(cropped)

    raise ValueError(f"Unbekannter Skalierungsmodus: {mode!r}")
