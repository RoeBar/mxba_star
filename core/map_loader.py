import os
from typing import List, Tuple


class MapLoader:
    """
    Responsible for loading .map files (Moving AI Lab format) and converting them
    into a usable grid structure. Supports both 2D nested arrays and 3D flattened arrays.
    """

    def __init__(self):
        # @ = Out of bounds, T = Trees/Obstacle, O = Out of bounds, W = Water
        self.obstacle_chars = {'@', 'T', 'O', 'W'}


def load_map_to_grid(file_path):
    """
    Loads a standard 2D text-based map into a 2D array.
    0 = Traversable, 1 = Wall
    """
    grid_map = []
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Map file {file_path} not found.")

    with open(file_path, 'r') as f:
        lines = f.readlines()

    for line in lines:
        line = line.strip()
        if line.startswith('type') or line.startswith('height') or line.startswith('width') or line.startswith('map'):
            continue

        row = []
        for char in line:
            if char in ['@', 'T', 'O', 'W']:
                row.append(1)
            else:
                row.append(0)
        if row:
            grid_map.append(row)
    return grid_map


def create_empty_grid(rows: int, cols: int) -> List[List[int]]:
    """Return a rows x cols grid of traversable cells (0)."""
    return [[0] * cols for _ in range(rows)]


def save_map_to_file(grid: List[List[int]], file_path: str, map_type: str = "octile") -> None:
    """Write a 2D grid to Moving AI Lab .map format."""
    if not grid or not grid[0]:
        raise ValueError("Cannot save an empty grid.")

    rows = len(grid)
    cols = len(grid[0])
    parent = os.path.dirname(file_path)
    if parent:
        os.makedirs(parent, exist_ok=True)

    lines = [
        f"type {map_type}",
        f"height {rows}",
        f"width {cols}",
        "map",
    ]
    for row in grid:
        lines.append("".join("@" if cell == 1 else "." for cell in row))

    with open(file_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def crop_grid(
    grid: List[List[int]],
    row_min: int,
    row_max: int,
    col_min: int,
    col_max: int,
) -> List[List[int]]:
    """Return grid[row_min:row_max+1][col_min:col_max+1] with bounds validation."""
    if row_min > row_max or col_min > col_max:
        raise ValueError(
            f"Invalid crop bounds: row_min={row_min}, row_max={row_max}, "
            f"col_min={col_min}, col_max={col_max}"
        )
    if not grid or not grid[0]:
        raise ValueError("Cannot crop an empty grid.")

    rows = len(grid)
    cols = len(grid[0])
    if row_min < 0 or col_min < 0 or row_max >= rows or col_max >= cols:
        raise ValueError(
            f"Crop bounds ({row_min},{col_min})-({row_max},{col_max}) "
            f"exceed grid size {rows}x{cols}"
        )

    return [row[col_min:col_max + 1] for row in grid[row_min:row_max + 1]]


def remap_position(
    pos: Tuple[int, int],
    row_min: int,
    col_min: int,
) -> Tuple[int, int]:
    """Shift (row, col) into cropped-map coordinates."""
    return (pos[0] - row_min, pos[1] - col_min)


def pad_grid_with_border_walls(
    grid: List[List[int]],
    border: int = 1,
) -> List[List[int]]:
    """Return a larger grid with wall cells around the original content."""
    if border < 1:
        raise ValueError(f"border must be >= 1, got {border}")
    if not grid or not grid[0]:
        raise ValueError("Cannot pad an empty grid.")

    rows = len(grid)
    cols = len(grid[0])
    padded_rows = rows + 2 * border
    padded_cols = cols + 2 * border
    padded = [[1] * padded_cols for _ in range(padded_rows)]

    for r in range(rows):
        for c in range(cols):
            padded[r + border][c + border] = grid[r][c]

    return padded


def remap_position_after_pad(
    pos: Tuple[int, int],
    border: int = 1,
) -> Tuple[int, int]:
    """Shift (row, col) after border padding."""
    return (pos[0] + border, pos[1] + border)


DOWNSCALE_RULES = ("any_wall", "all_wall", "majority")


def _merge_block(cells: List[int], rule: str) -> int:
    wall_count = sum(cells)
    block_size = len(cells)
    if rule == "any_wall":
        return 1 if wall_count > 0 else 0
    if rule == "all_wall":
        return 1 if wall_count == block_size else 0
    if rule == "majority":
        return 1 if wall_count * 2 >= block_size else 0
    raise ValueError(f"Unknown downscale rule {rule!r}; expected one of {DOWNSCALE_RULES}")


def downscale_grid(
    grid: List[List[int]],
    factor: int,
    rule: str = "any_wall",
) -> List[List[int]]:
    """Shrink grid by merging each factor×factor block into one cell."""
    if factor < 2:
        raise ValueError(f"factor must be >= 2, got {factor}")
    if rule not in DOWNSCALE_RULES:
        raise ValueError(f"Unknown downscale rule {rule!r}; expected one of {DOWNSCALE_RULES}")
    if not grid or not grid[0]:
        raise ValueError("Cannot downscale an empty grid.")

    rows = len(grid)
    cols = len(grid[0])
    out_rows = rows // factor
    out_cols = cols // factor
    if out_rows == 0 or out_cols == 0:
        raise ValueError(
            f"Grid {rows}x{cols} is too small to downscale by factor {factor}"
        )

    scaled: List[List[int]] = []
    for br in range(out_rows):
        row: List[int] = []
        for bc in range(out_cols):
            cells: List[int] = []
            for r in range(br * factor, (br + 1) * factor):
                for c in range(bc * factor, (bc + 1) * factor):
                    cells.append(grid[r][c])
            row.append(_merge_block(cells, rule))
        scaled.append(row)
    return scaled


def remap_position_after_downscale(
    pos: Tuple[int, int],
    factor: int,
) -> Tuple[int, int]:
    """Map (row, col) from source grid to downscaled coordinates."""
    return (pos[0] // factor, pos[1] // factor)


def crop_map_file(
    input_path: str,
    output_path: str,
    row_min: int,
    row_max: int,
    col_min: int,
    col_max: int,
    map_type: str = "octile",
) -> List[List[int]]:
    """Load a map, crop to the given bounds, save, and return the cropped grid."""
    grid = load_map_to_grid(input_path)
    cropped = crop_grid(grid, row_min, row_max, col_min, col_max)
    save_map_to_file(cropped, output_path, map_type=map_type)
    return cropped


def load_3d_vxl_to_1d_array(file_path):
    """
    Parses a 3D Moving AI voxel map and returns a flattened 1D array.
    """
    import os
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Map file {file_path} not found.")

    with open(file_path, 'r') as f:
        lines = f.readlines()

    width = height = depth = 0
    header_idx = 0

    # 1. Parse Header
    for i, line in enumerate(lines):
        line = line.strip().lower()
        if not line:
            continue

        # We explicitly hunt for the line starting with "voxel"
        if line.startswith('voxel'):
            parts = line.split()
            if len(parts) >= 4:
                width = int(parts[1])
                height = int(parts[2])
                depth = int(parts[3])
                header_idx = i + 1
                break

    if width == 0 or height == 0 or depth == 0:
        raise ValueError(f"Failed to parse dimensions for 3D map {file_path}. Got: {width}x{height}x{depth}")

    # 2. Pre-allocate Massive 1D Array for Speed
    # 386 * 331 * 517 is roughly 66 million cells. Python handles this instantly!
    grid = [0] * (width * height * depth)

    # 3. Read the sparse list of obstacles
    for i in range(header_idx, len(lines)):
        line = lines[i].strip()
        if not line: continue

        parts = line.split()
        if len(parts) >= 3:
            # Safely parse coordinates
            try:
                x, y, z = int(float(parts[0])), int(float(parts[1])), int(float(parts[2]))
                if 0 <= x < width and 0 <= y < height and 0 <= z < depth:
                    index = z * (width * height) + y * width + x
                    grid[index] = 1
            except ValueError:
                continue

    return grid, (width, height, depth)