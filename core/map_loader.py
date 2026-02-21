import os

class MapLoader:
    """
    Responsible for loading .map files (Moving AI Lab format) and converting them
    into a usable grid structure.
    """

    def __init__(self):
        # Define characters that are considered obstacles
        # @ = Out of bounds, T = Trees/Obstacle, O = Out of bounds, W = Water
        self.obstacle_chars = {'@', 'T', 'O', 'W'}

    import os


    def load_map(self, file_path):
        """
        Parses a .map file and returns the grid and dimensions.

        Args:
            file_path (str): The absolute or relative path to the .map file.

        Returns:
            tuple: (grid, height, width)
                   - grid: List of lists (0 for passable, 1 for obstacle)
                   - height: int
                   - width: int

        Raises:
            FileNotFoundError: If the file does not exist.
            ValueError: If the file format is incorrect.
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Map file not found: {file_path}")

        with open(file_path, 'r') as f:
            lines = f.readlines()

        height = 0
        width = 0
        header_rows = 0

        # Parse Header
        # Moving AI files usually have 4 header lines: type, height, width, map
        try:
            for i, line in enumerate(lines):
                line = line.strip()
                if line.startswith("height"):
                    height = int(line.split()[1])
                elif line.startswith("width"):
                    width = int(line.split()[1])
                elif line.startswith("map"):
                    header_rows = i + 1
                    break
        except IndexError:
            raise ValueError("Invalid map file header format.")

        if height == 0 or width == 0:
            raise ValueError("Could not parse map dimensions from header.")

        # Parse Grid
        raw_grid_lines = lines[header_rows:]
        grid = []

        for r_idx, line in enumerate(raw_grid_lines):
            # Stop if we have read all expected rows (avoids empty trailing lines)
            if r_idx >= height:
                break

            row = []
            # Iterate only up to 'width' characters
            line_chars = list(line.strip())[:width]

            for char in line_chars:
                if char in self.obstacle_chars:
                    row.append(1)  # 1 represents an obstacle
                else:
                    row.append(0)  # 0 represents a walkable cell

            grid.append(row)

        # Validation
        if len(grid) != height:
            print(f"Warning: Expected {height} rows, but got {len(grid)}.")

        return grid, height, width

def load_map_to_grid(file_path):
    """
    Loads a text-based map into a 2D array.
    0 = Traversable, 1 = Wall
    """
    grid_map = []
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Map file {file_path} not found.")

    with open(file_path, 'r') as f:
        lines = f.readlines()

    for line in lines:
        line = line.strip()
        if line.startswith('type') or line.startswith('height') or line.startswith('width') or line.startswith(
                'map'):
            continue

        row = []
        for char in line:
            if char in ['@', 'T', 'W']:  # Standard wall characters
                row.append(1)
            elif char in ['.', 'G', 'S']:  # Standard free space characters
                row.append(0)

        if row:
            grid_map.append(row)

    return grid_map