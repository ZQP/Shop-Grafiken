"""Photoshop-kompatible Ebenen-Verblendung (Porter-Duff + Blend-Modes)."""

from __future__ import annotations

import numpy as np


def _blend_soft_light(dst: np.ndarray, src: np.ndarray) -> np.ndarray:
    """W3C/Adobe Soft-Light-Formel auf [0, 1]."""
    d = np.where(
        dst <= 0.25,
        ((16.0 * dst - 12.0) * dst + 4.0) * dst,
        np.sqrt(np.clip(dst, 0.0, 1.0)),
    )
    return np.where(
        src <= 0.5,
        dst - (1.0 - 2.0 * src) * dst * (1.0 - dst),
        dst + (2.0 * src - 1.0) * (d - dst),
    )


def _apply_blend_formula(dst: np.ndarray, src: np.ndarray, mode: str) -> np.ndarray:
    key = mode.strip().lower()
    if key in ("norm", "normal"):
        return src
    if key in ("mul", "multiply"):
        return dst * src
    if key in ("lbrn", "linear_burn", "linearburn"):
        return np.clip(dst + src - 1.0, 0.0, 1.0)
    if key in ("scrn", "screen"):
        return 1.0 - (1.0 - dst) * (1.0 - src)
    if key in ("over", "overlay"):
        return np.where(
            dst <= 0.5,
            2.0 * dst * src,
            1.0 - 2.0 * (1.0 - dst) * (1.0 - src),
        )
    if key in ("slit", "soft_light", "softlight"):
        return _blend_soft_light(dst, src)
    return src


def composite_layer(
    dst_rgba: np.ndarray,
    src_rgba: np.ndarray,
    blend_mode: str = "norm",
    opacity: float = 1.0,
) -> np.ndarray:
    """Verblendet `src_rgba` über `dst_rgba` (beide Straight-Alpha float32 in [0, 1])."""
    op = float(np.clip(opacity, 0.0, 1.0))
    if op <= 0.0:
        return dst_rgba

    dst_rgb = dst_rgba[:, :, :3]
    dst_a = dst_rgba[:, :, 3:4]
    src_rgb = src_rgba[:, :, :3]
    src_a = src_rgba[:, :, 3:4] * op

    blended_rgb = _apply_blend_formula(dst_rgb, src_rgb, blend_mode)
    out_a = src_a + dst_a * (1.0 - src_a)
    out_premul = (
        (1.0 - src_a) * dst_a * dst_rgb
        + (1.0 - dst_a) * src_a * src_rgb
        + src_a * dst_a * blended_rgb
    )
    out_rgb = np.where(out_a > 1e-6, out_premul / np.maximum(out_a, 1e-6), 0.0)
    return np.concatenate((np.clip(out_rgb, 0.0, 1.0), np.clip(out_a, 0.0, 1.0)), axis=2)
