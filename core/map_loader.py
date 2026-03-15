import os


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