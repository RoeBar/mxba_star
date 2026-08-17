"""
Anisotropic MRF wall-probability model.

2D (dense): paint known walls on a (H, W) grid; PCA estimates a local wall
direction per cell, then directional MRF propagation assigns high probability
along that axis. Arrays are indexed [row, col]; vectors store x (col) first.

3D (sparse): operates on a set of (x, y, z) wall positions — never on a dense
volume (Warframe maps reach ~518M voxels). A local 3x3 covariance tensor per
wall cell is classified as PLANE (decay along the surface normal) or LINE
(cylindrical beam around the tangent). Vectors are stored (vx, vy, vz),
matching position tuple order. The 3D path uses no SciPy; the fallbacks below
are 2D-only by design and must never receive a 3D array.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Set, Tuple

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

# --- 3D Constants ---
PLANE = 0
LINE = 1
SHAPE_THRESHOLD = 0.3  # Westin-style planarity/linearity cutoff; below = blob (skip)
_SMOOTH_SIGMA = 1.0  # Matches the 2D structure-tensor blur sigma

# Precomputed 3D offsets (exclude center), Euclidean radius <= R_PCA, (dx, dy, dz)
_PCA_OFFSETS_3D: List[Tuple[int, int, int]] = [
    (dx, dy, dz)
    for dx in range(-R_PCA, R_PCA + 1)
    for dy in range(-R_PCA, R_PCA + 1)
    for dz in range(-R_PCA, R_PCA + 1)
    if (dx or dy or dz) and (dx * dx + dy * dy + dz * dz) <= R_PCA * R_PCA
]

# Precomputed 3D cast offsets with squared distance, radius <= R_INF
_INF_OFFSETS_3D: List[Tuple[int, int, int, int]] = [
    (dx, dy, dz, dx * dx + dy * dy + dz * dz)
    for dx in range(-R_INF, R_INF + 1)
    for dy in range(-R_INF, R_INF + 1)
    for dz in range(-R_INF, R_INF + 1)
    if (dx or dy or dz) and (dx * dx + dy * dy + dz * dz) <= R_INF * R_INF
]

# 26-connected neighborhood (3D analog of the 2D 8-connectivity choice)
_OFFSETS_26: List[Tuple[int, int, int]] = [
    (dx, dy, dz)
    for dx in (-1, 0, 1)
    for dy in (-1, 0, 1)
    for dz in (-1, 0, 1)
    if dx or dy or dz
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


def _label_walls_3d(
    wall_list: Set[Tuple[int, int, int]],
) -> Dict[Tuple[int, int, int], int]:
    """26-connected component labeling over a sparse set of (x, y, z) walls."""
    labels: Dict[Tuple[int, int, int], int] = {}
    current_label = 0
    for pos in wall_list:
        if pos in labels:
            continue
        current_label += 1
        labels[pos] = current_label
        stack = [pos]
        while stack:
            x, y, z = stack.pop()
            for dx, dy, dz in _OFFSETS_26:
                npos = (x + dx, y + dy, z + dz)
                if npos in wall_list and npos not in labels:
                    labels[npos] = current_label
                    stack.append(npos)
    return labels


def compute_direction_field_3d(
    wall_list: Set[Tuple[int, int, int]],
    dimensions: Tuple[int, int, int],
) -> Dict[Tuple[int, int, int], Tuple[int, np.ndarray]]:
    """Hybrid plane/line direction field over sparse (x, y, z) walls.

    Per wall cell: local 3x3 covariance of same-component neighbors within
    R_PCA, Gaussian smoothing of the tensors (3D replacement for the 2D
    double-angle trick), then eigenvalue-ratio classification.

    Returns {pos: (kind, unit_vector)} with vector components (vx, vy, vz):
    the surface normal for PLANE, the tangent for LINE. Cells with too few
    neighbors or isotropic (blob) neighborhoods get no entry and cast nothing.
    `dimensions` is (width, height, depth); wall positions are assumed valid.
    """
    del dimensions  # walls are in bounds by construction; kept for API symmetry
    labels = _label_walls_3d(wall_list)

    # 1. Raw local covariance per wall cell (same-component neighbors only,
    # preventing parallel walls from cross-contaminating the PCA).
    raw_tensors: Dict[Tuple[int, int, int], np.ndarray] = {}
    for pos in wall_list:
        x, y, z = pos
        center_label = labels[pos]
        pts: List[Tuple[int, int, int]] = []
        for dx, dy, dz in _PCA_OFFSETS_3D:
            npos = (x + dx, y + dy, z + dz)
            if labels.get(npos) == center_label:
                pts.append(npos)

        if len(pts) < MIN_WALLS_FOR_PCA:
            continue

        arr = np.array(pts, dtype=np.float64)
        centered = arr - arr.mean(axis=0)
        # For exactly 2 points this is rank-1 along their connecting line,
        # so classification below yields LINE (the 2D two-point special case).
        raw_tensors[pos] = centered.T @ centered / (len(pts) - 1)

    # 2. Tensor smoothing: Gaussian-average the 6 unique covariance components
    # over same-component neighbors. Sign-invariant by construction; smooths
    # stair-step jitter like the 2D structure-tensor blur.
    two_sigma_sq = 2.0 * _SMOOTH_SIGMA * _SMOOTH_SIGMA
    smoothed: Dict[Tuple[int, int, int], np.ndarray] = {}
    for pos, cov in raw_tensors.items():
        x, y, z = pos
        center_label = labels[pos]
        acc = cov.copy()  # center weight exp(0) = 1
        for dx, dy, dz in _PCA_OFFSETS_3D:
            npos = (x + dx, y + dy, z + dz)
            neighbor_cov = raw_tensors.get(npos)
            if neighbor_cov is None or labels.get(npos) != center_label:
                continue
            wgt = math.exp(-(dx * dx + dy * dy + dz * dz) / two_sigma_sq)
            acc = acc + neighbor_cov * wgt
        smoothed[pos] = acc

    # 3. Classification via eigenvalue ratios (eigh: ascending l1 <= l2 <= l3).
    field: Dict[Tuple[int, int, int], Tuple[int, np.ndarray]] = {}
    for pos, tensor in smoothed.items():
        evals, evecs = np.linalg.eigh(tensor)
        lam3 = float(evals[2])
        if lam3 <= V_EPS:
            continue
        c_planar = (float(evals[1]) - float(evals[0])) / lam3
        c_linear = (lam3 - float(evals[1])) / lam3
        if c_planar >= c_linear and c_planar >= SHAPE_THRESHOLD:
            field[pos] = (PLANE, evecs[:, 0].astype(np.float32))  # surface normal
        elif c_linear > c_planar and c_linear >= SHAPE_THRESHOLD:
            field[pos] = (LINE, evecs[:, 2].astype(np.float32))  # tangent
        # else: isotropic blob — no cast, matching 2D's undefined-direction skip
    return field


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


def compute_mrf_probabilities_3d(
    wall_list: Set[Tuple[int, int, int]],
    dimensions: Tuple[int, int, int],
) -> Dict[Tuple[int, int, int], float]:
    """Sparse anisotropic MRF over (x, y, z) walls: product-of-factors.

    PLANE cells cast a slab decaying along the surface normal (probability
    spreads across the tangent plane within R_INF); LINE cells cast a
    cylindrical beam decaying with perpendicular distance to the tangent —
    the literal 3D analog of the 2D formula.

    Returns {free_pos: probability}; positions absent from the dict have
    probability 0. `dimensions` is (width, height, depth).
    """
    width, height, depth = dimensions
    directions = compute_direction_field_3d(wall_list, dimensions)

    p_free: Dict[Tuple[int, int, int], float] = {}
    two_sigma_sq = 2.0 * SIGMA * SIGMA
    for (x, y, z), (kind, vec) in directions.items():
        vx, vy, vz = float(vec[0]), float(vec[1]), float(vec[2])
        for dx, dy, dz, dist_sq in _INF_OFFSETS_3D:
            nx, ny, nz = x + dx, y + dy, z + dz
            if not (0 <= nx < width and 0 <= ny < height and 0 <= nz < depth):
                continue
            npos = (nx, ny, nz)
            if npos in wall_list:
                continue

            # Displacement from wall to cell projected onto the stored vector
            dot = dx * vx + dy * vy + dz * vz
            if kind == PLANE:
                # Decay along the normal only: constant-probability slab
                weight = math.exp(-(dot * dot) / two_sigma_sq)
            else:
                # Decay with perpendicular distance to the tangent line
                d_perp_sq = max(0.0, dist_sq - dot * dot)
                weight = math.exp(-d_perp_sq / two_sigma_sq)

            factor = 1.0 - ALPHA * weight
            p_free[npos] = p_free.get(npos, 1.0) * factor

    return {
        pos: min(1.0 - pf, PROB_DISPLAY_CAP)
        for pos, pf in p_free.items()
    }
