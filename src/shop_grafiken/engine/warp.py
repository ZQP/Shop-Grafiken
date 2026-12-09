"""Perspektiv- und 4x4-Bézier-Warp-Transformationen für Smart Objects."""

from __future__ import annotations

from functools import lru_cache

import cv2
import numpy as np

from shop_grafiken.models import SmartObjectSpec


def _bernstein_cubic(t: np.ndarray) -> np.ndarray:
    """Berechnet die 4 kubischen Bernstein-Polynome B0..B3."""
    mt = 1.0 - t
    return np.stack(
        (
            mt * mt * mt,
            3.0 * t * mt * mt,
            3.0 * t * t * mt,
            t * t * t,
        ),
        axis=0,
    )


def _bernstein_cubic_deriv(t: np.ndarray) -> np.ndarray:
    """Berechnet die ersten Ableitungen dB0/dt..dB3/dt."""
    mt = 1.0 - t
    return np.stack(
        (
            -3.0 * mt * mt,
            3.0 * mt * mt - 6.0 * t * mt,
            6.0 * t * mt - 3.0 * t * t,
            3.0 * t * t,
        ),
        axis=0,
    )


def _eval_bezier_surface(
    ctrl_x: np.ndarray,
    ctrl_y: np.ndarray,
    u: np.ndarray,
    v: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Wertet die 4x4-Bézier-Fläche und ihre partiellen Ableitungen nach (u, v) aus."""
    bu = _bernstein_cubic(u)
    bv = _bernstein_cubic(v)
    dbu = _bernstein_cubic_deriv(u)
    dbv = _bernstein_cubic_deriv(v)

    # Basis-Gewichte shape (4, 4, N)
    qx = np.zeros_like(u, dtype=np.float64)
    qy = np.zeros_like(u, dtype=np.float64)
    dx_du = np.zeros_like(u, dtype=np.float64)
    dy_du = np.zeros_like(u, dtype=np.float64)
    dx_dv = np.zeros_like(u, dtype=np.float64)
    dy_dv = np.zeros_like(u, dtype=np.float64)

    for r in range(4):
        bvr = bv[r]
        dbvr = dbv[r]
        for c in range(4):
            cx = ctrl_x[r, c]
            cy = ctrl_y[r, c]
            buc = bu[c]
            dbuc = dbu[c]
            w = bvr * buc
            wu = bvr * dbuc
            wv = dbvr * buc
            qx += w * cx
            qy += w * cy
            dx_du += wu * cx
            dy_du += wu * cy
            dx_dv += wv * cx
            dy_dv += wv * cy

    return qx, qy, dx_du, dy_du, dx_dv, dy_dv


@lru_cache(maxsize=16)
def _build_inverse_bezier_map(
    so_w: int,
    so_h: int,
    quad_tuple: tuple[tuple[float, float], ...],
    mesh_tuple: tuple[tuple[float, float], ...],
    canvas_w: int,
    canvas_h: int,
    supersample: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Berechnet und cached die inverse Mapping-Tabelle für einen 4x4-Bézier-Warp."""
    ss_w = canvas_w * supersample
    ss_h = canvas_h * supersample

    src_corners = np.array(
        [[0.0, 0.0], [so_w, 0.0], [so_w, so_h], [0.0, so_h]],
        dtype=np.float64,
    )
    dst_corners = np.array(quad_tuple, dtype=np.float64) * float(supersample)
    h_proj = cv2.getPerspectiveTransform(
        src_corners.astype(np.float32),
        dst_corners.astype(np.float32),
    )
    h_inv = np.linalg.inv(h_proj)

    xs = np.arange(ss_w, dtype=np.float64) + 0.5
    ys = np.arange(ss_h, dtype=np.float64) + 0.5
    grid_x, grid_y = np.meshgrid(xs, ys)

    # Rückprojektion in lokale Smart-Object-Koordinaten
    denom = h_inv[2, 0] * grid_x + h_inv[2, 1] * grid_y + h_inv[2, 2]
    qx_target = (h_inv[0, 0] * grid_x + h_inv[0, 1] * grid_y + h_inv[0, 2]) / denom
    qy_target = (h_inv[1, 0] * grid_x + h_inv[1, 1] * grid_y + h_inv[1, 2]) / denom

    roi = (
        (qx_target >= -0.25 * so_w)
        & (qx_target <= 1.25 * so_w)
        & (qy_target >= -0.25 * so_h)
        & (qy_target <= 1.25 * so_h)
    )

    ctrl = np.array(mesh_tuple, dtype=np.float64).reshape(4, 4, 2)
    ctrl_x = ctrl[:, :, 0]
    ctrl_y = ctrl[:, :, 1]

    u = (qx_target[roi] / float(so_w)).copy()
    v = (qy_target[roi] / float(so_h)).copy()
    tx = qx_target[roi]
    ty = qy_target[roi]

    for _ in range(10):
        px, py, dx_du, dy_du, dx_dv, dy_dv = _eval_bezier_surface(ctrl_x, ctrl_y, u, v)
        ex = px - tx
        ey = py - ty
        det = dx_du * dy_dv - dx_dv * dy_du
        safe_det = np.where(np.abs(det) < 1e-6, 1e-6, det)
        du = (ex * dy_dv - ey * dx_dv) / safe_det
        dv = (dx_du * ey - dy_du * ex) / safe_det
        u -= np.clip(du, -0.25, 0.25)
        v -= np.clip(dv, -0.25, 0.25)

    u_full = np.full((ss_h, ss_w), -1.0, dtype=np.float32)
    v_full = np.full((ss_h, ss_w), -1.0, dtype=np.float32)
    u_full[roi] = u.astype(np.float32)
    v_full[roi] = v.astype(np.float32)

    # Anti-Aliasing-Rand über weiche Kante am Parameterbereich [0, 1]^2
    du_edge = np.minimum(u_full, 1.0 - u_full) * float(so_w)
    dv_edge = np.minimum(v_full, 1.0 - v_full) * float(so_h)
    edge_px = np.minimum(du_edge, dv_edge)
    alpha = np.clip(edge_px + 0.5, 0.0, 1.0).astype(np.float32)
    alpha[~roi] = 0.0

    map_x = np.clip(u_full * float(so_w - 1), 0.0, float(so_w - 1)).astype(np.float32)
    map_y = np.clip(v_full * float(so_h - 1), 0.0, float(so_h - 1)).astype(np.float32)
    return map_x, map_y, alpha


def _downsample_premultiplied(
    rgb_ss: np.ndarray,
    alpha_ss: np.ndarray,
    canvas_w: int,
    canvas_h: int,
) -> np.ndarray:
    """Skaliert RGB+Alpha mit Premultiplied-Alpha sauber auf Zielgröße herunter."""
    rgb_f = rgb_ss.astype(np.float32) / 255.0
    a_f = np.clip(alpha_ss.astype(np.float32), 0.0, 1.0)
    if a_f.ndim == 2:
        a_f = a_f[:, :, None]

    premul = rgb_f * a_f
    premul_ds = cv2.resize(premul, (canvas_w, canvas_h), interpolation=cv2.INTER_AREA)
    a_ds = cv2.resize(a_f[:, :, 0], (canvas_w, canvas_h), interpolation=cv2.INTER_AREA)[
        :, :, None
    ]
    rgb_ds = np.where(a_ds > 1e-6, premul_ds / np.maximum(a_ds, 1e-6), 0.0)
    return np.concatenate((np.clip(rgb_ds, 0.0, 1.0), np.clip(a_ds, 0.0, 1.0)), axis=2)


def warp_cover_to_canvas(
    cover_rgb: np.ndarray,
    smart_object: SmartObjectSpec,
    canvas_w: int,
    canvas_h: int,
    supersample: int = 2,
) -> np.ndarray:
    """Transformiert ein skaliertes Cover in den 1024x1024-Canvas (Straight-Alpha float32)."""
    ss = max(1, int(supersample))
    so_w = smart_object.width
    so_h = smart_object.height

    if smart_object.warp_mesh:
        quad_tuple = tuple((float(p[0]), float(p[1])) for p in smart_object.quad)
        mesh_tuple = tuple((float(p[0]), float(p[1])) for p in smart_object.warp_mesh)
        map_x, map_y, alpha_ss = _build_inverse_bezier_map(
            so_w, so_h, quad_tuple, mesh_tuple, canvas_w, canvas_h, ss
        )
        rgb_ss = cv2.remap(
            cover_rgb,
            map_x,
            map_y,
            interpolation=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )
        return _downsample_premultiplied(rgb_ss, alpha_ss, canvas_w, canvas_h)

    ss_w = canvas_w * ss
    ss_h = canvas_h * ss
    src_corners = np.array(
        [[0.0, 0.0], [so_w, 0.0], [so_w, so_h], [0.0, so_h]],
        dtype=np.float32,
    )
    dst_corners = np.array(smart_object.quad, dtype=np.float32) * float(ss)
    homography = cv2.getPerspectiveTransform(src_corners, dst_corners)

    rgb_ss = cv2.warpPerspective(
        cover_rgb,
        homography,
        (ss_w, ss_h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
    mask_src = np.full((so_h, so_w), 1.0, dtype=np.float32)
    alpha_ss = cv2.warpPerspective(
        mask_src,
        homography,
        (ss_w, ss_h),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0.0,
    )
    return _downsample_premultiplied(rgb_ss, alpha_ss, canvas_w, canvas_h)
