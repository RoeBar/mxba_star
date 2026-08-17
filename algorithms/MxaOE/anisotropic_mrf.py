"""
Interactive Anisotropic MRF wall-probability demo.

Paint known walls on a grid; PCA estimates a local wall direction per cell,
then directional MRF propagation assigns high probability along that axis.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

import numpy as np

try:
    from scipy.ndimage import label, gaussian_filter
except ImportError:
    def label(
        input_array: np.ndarray,
        structure: Optional[np.ndarray] = None,
    ) -> Tuple[np.ndarray, int]:
        """8-connected connected-component labeling (scipy.ndimage.label fallback)."""
        h, w = input_array.shape
        labeled = np.zeros((h, w), dtype=np.int32)
        offsets = [(dr, dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1) if dr or dc]
        current_label = 0
        for r in range(h):
            for c in range(w):
                if not input_array[r, c] or labeled[r, c]:
                    continue
                current_label += 1
                stack = [(r, c)]
                labeled[r, c] = current_label
                while stack:
                    cr, cc = stack.pop()
                    for dr, dc in offsets:
                        nr, nc = cr + dr, cc + dc
                        if (
                            0 <= nr < h
                            and 0 <= nc < w
                            and input_array[nr, nc]
                            and labeled[nr, nc] == 0
                        ):
                            labeled[nr, nc] = current_label
                            stack.append((nr, nc))
        return labeled, current_label

    def gaussian_filter(
        input_array: np.ndarray,
        sigma: float,
    ) -> np.ndarray:
        """Separable Gaussian blur (scipy.ndimage.gaussian_filter fallback)."""
        radius = max(1, int(3.0 * sigma + 0.5))
        axis = np.arange(-radius, radius + 1, dtype=np.float64)
        kernel = np.exp(-0.5 * (axis / sigma) ** 2)
        kernel /= kernel.sum()

        data = input_array.astype(np.float64)
        padded = np.pad(data, ((0, 0), (radius, radius)), mode="reflect")
        tmp = np.zeros_like(data)
        for j in range(data.shape[1]):
            for i in range(data.shape[0]):
                tmp[i, j] = np.dot(padded[i, j : j + 2 * radius + 1], kernel)

        padded = np.pad(tmp, ((radius, radius), (0, 0)), mode="reflect")
        out = np.zeros_like(data)
        for i in range(data.shape[0]):
            for j in range(data.shape[1]):
                out[i, j] = np.dot(padded[i : i + 2 * radius + 1, j], kernel)
        return out

# --- Anisotropic MRF Constants ---
R_PCA = 3
R_INF = 3
SIGMA = 0.4  # Slightly increased to account for the stricter perpendicular decay
ALPHA = 0.2
MIN_WALLS_FOR_PCA = 2
PROB_DISPLAY_CAP = 0.99
V_EPS = 1e-6

# Precomputed PCA offsets (exclude center), Euclidean radius <= R_PCA
_PCA_OFFSETS: List[Tuple[int, int]] = [
    (dr, dc)
    for dr in range(-R_PCA, R_PCA + 1)
    for dc in range(-R_PCA, R_PCA + 1)
    if (dr != 0 or dc != 0) and (dr * dr + dc * dc) <= R_PCA * R_PCA
]


def compute_direction_field(walls: np.ndarray) -> np.ndarray:
    """PCA primary eigenvector per cell, strictly for connected components,
    with structure tensor smoothing for diagonal lines.

    Returns (H, W, 2) array: v[:,:,0]=col/x, v[:,:,1]=row/y. Zero if undefined.
    """
    h, w = walls.shape
    directions = np.zeros((h, w, 2), dtype=np.float32)

    # 1. Label continuous wall segments (8-way connectivity)
    # This prevents parallel walls from cross-contaminating the PCA
    structure = np.ones((3, 3), dtype=int)
    labeled_walls, _ = label(walls, structure)

    # 2. Optimization: Only compute PCA for actual wall cells
    wall_coords = np.argwhere(walls == 1)

    for r, c in wall_coords:
        center_label = labeled_walls[r, c]
        wall_pts: List[Tuple[int, int]] = []

        for dr, dc in _PCA_OFFSETS:
            wr, wc = r + dr, c + dc
            # Only include neighbors sharing the exact same label
            if 0 <= wr < h and 0 <= wc < w and labeled_walls[wr, wc] == center_label:
                wall_pts.append((wr, wc))

        if len(wall_pts) < MIN_WALLS_FOR_PCA:
            continue

        pts = np.array(wall_pts, dtype=np.float64)
        mean_r = pts[:, 0].mean()
        mean_c = pts[:, 1].mean()
        y = pts[:, 0] - mean_r
        x = pts[:, 1] - mean_c

        if len(wall_pts) == 2:
            # Direction along the segment for two points
            vec = np.array([x[0], y[0]], dtype=np.float64)
            norm = np.linalg.norm(vec)
            if norm > V_EPS:
                directions[r, c] = (vec / norm).astype(np.float32)
            continue

        cov = np.cov(np.vstack([x, y]))
        evals, evecs = np.linalg.eigh(cov)
        v = evecs[:, int(np.argmax(evals))]
        norm = np.linalg.norm(v)
        if norm > V_EPS:
            directions[r, c] = (v / norm).astype(np.float32)

    # --- 3. Structure Tensor Smoothing ---
    # Averages the jagged "stair-step" vectors into a smooth macro-direction
    vx = directions[:, :, 0]
    vy = directions[:, :, 1]

    # Construct tensor components
    txx = vx * vx
    tyy = vy * vy
    txy = vx * vy

    # Apply Gaussian blur to tensors (sigma=1.0 smooths out 1-2 pixel jags perfectly)
    blur_sigma = 1.0
    txx_s = gaussian_filter(txx, sigma=blur_sigma)
    tyy_s = gaussian_filter(tyy, sigma=blur_sigma)
    txy_s = gaussian_filter(txy, sigma=blur_sigma)

    # Extract the new smoothed angles using the double-angle formula
    theta = 0.5 * np.arctan2(2 * txy_s, txx_s - tyy_s)

    # --- THE FIX ---
    # Create a mask of wall cells that actually have a defined direction
    # (Magnitude > 0) so we don't accidentally turn [0,0] into a horizontal vector
    valid_mask = (walls == 1) & ((vx**2 + vy**2) > V_EPS)

    # Overwrite the directions strictly on the valid walls
    directions[valid_mask, 0] = np.cos(theta[valid_mask]).astype(np.float32)
    directions[valid_mask, 1] = np.sin(theta[valid_mask]).astype(np.float32)

    return directions


def compute_mrf_probabilities(
    walls: np.ndarray,
) -> np.ndarray:
    """Anisotropic MRF: multiply free-cell factors from each known wall.

    Uses the local wall direction at the source cell i and decays probability
    based on perpendicular lateral distance.
    """
    directions = compute_direction_field(walls)

    h, w = walls.shape
    p_free = np.ones((h, w), dtype=np.float64)

    free_mask = walls == 0
    known = np.argwhere(walls == 1)
    if known.size == 0:
        return np.zeros((h, w), dtype=np.float32)

    rows = np.arange(h, dtype=np.float64)
    cols = np.arange(w, dtype=np.float64)

    for ri, ci in known:
        vxi = float(directions[ri, ci, 0])
        vyi = float(directions[ri, ci, 1])
        if np.hypot(vxi, vyi) <= V_EPS:
            continue

        dr = rows[:, None] - ri
        dc = cols[None, :] - ci
        dist_sq = dr * dr + dc * dc

        mask = (
            (dist_sq > 0)
            & (dist_sq <= R_INF * R_INF)
            & free_mask
        )

        # 1. Parallel projection length (dot product)
        d_parallel = np.abs(dc * vxi + dr * vyi)

        # 2. Perpendicular distance squared (Pythagoras)
        # Using np.maximum(0, ...) prevents negative values from float imprecision
        d_perp_sq = np.maximum(0.0, dist_sq - d_parallel * d_parallel)

        # 3. Decay based purely on lateral offset.
        # This projects a constant-width "beam", preventing lateral bleeding.
        weight = np.exp(-d_perp_sq / (2.0 * SIGMA * SIGMA))

        factor = 1.0 - ALPHA * weight
        p_free = np.where(mask, p_free * factor, p_free)

    prob = 1.0 - p_free
    prob = np.where(free_mask, np.minimum(prob, PROB_DISPLAY_CAP), 0.0)
    return prob.astype(np.float32)
