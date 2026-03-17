from typing import Dict, List, Tuple, Generator
from core.data_structures.Node import Node
from core.data_structures.Open_list import Open_list


class SearchAlgorithm:
    """
    Abstract base class for search algorithms.
    Manages global statistics and grid logic safely to avoid double-counting.
    Automatically detects and handles both 2D (list of lists) and 3D (flat 1D array) environments.
    """

    def __init__(self, grid, start_pos, goal_pos, dimensions: Tuple = None):
        self.visualize = True  # Restored to True!

        self.grid = grid
        self.start_pos = start_pos
        self.goal_pos = goal_pos

        # 1. Dimension Auto-Detection
        self.is_3d = len(start_pos) == 3

        if self.is_3d:
            if not dimensions:
                raise ValueError("3D maps require a 'dimensions' tuple (width, height, depth).")
            self.cols, self.rows, self.depth = dimensions  # cols=width, rows=height
        else:
            # Standard 2D list-of-lists dimensions
            self.rows = len(grid)
            self.cols = len(grid[0]) if self.rows > 0 else 0
            self.depth = 0

        self.start_h = None
        self.start_g = None
        self.vs = None
        self.vg = None

        self.nodes_expanded = 0
        self.nodes_generated = 0

        # Stats for low-level searches (Oracle)
        self.local_generated = 0
        self.local_expanded = 0
        self.local_walls = 0
        self.lazy_switch = 0

        # Knowledge tracking
        self.last_iteration = 0
        self.sensing = set()
        self.wall_list = set()
        self.generated_before = set()

        # Data structures
        self.open_list = Open_list("Open")
        self.closed_list: Dict[tuple, Node] = {}

    def init_stats(self) -> None:
        """Resets performance counters before a new search."""
        self.nodes_expanded = 0
        self.nodes_generated = 0
        self.sensing = set()
        self.wall_list = set()
        self.generated_before = set()

    def is_wall(self, position: Tuple) -> bool:
        """
        Checks if a position is a wall.
        Manages sensing cost and builds the wall knowledge base.
        Dimension-agnostic.
        """
        if position in self.sensing:
            return position in self.wall_list

        # Charge sensing cost
        self.sensing.add(position)

        if self.is_3d:
            x, y, z = position
            index = z * (self.cols * self.rows) + y * self.cols + x
            is_obstacle = (self.grid[index] != 0)
        else:
            r, c = position
            is_obstacle = (self.grid[r][c] != 0)

        if is_obstacle:
            self.wall_list.add(position)

        return is_obstacle

    def get_neighbors(self, vn: Node) -> List[Node]:
        """
        Returns adjacent valid grid coordinates as Nodes.
        Does NOT check for walls (left to specific algorithmic implementation).
        Generates 4-way for 2D, or 6-way for 3D.
        """
        neighbors = []

        if self.is_3d:
            x, y, z = vn.position
            # 6-way 3D directions (dx, dy, dz)
            directions = [(-1, 0, 0), (1, 0, 0), (0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1)]

            for dx, dy, dz in directions:
                new_x, new_y, new_z = x + dx, y + dy, z + dz

                # Bounds check for 3D
                if 0 <= new_x < self.cols and 0 <= new_y < self.rows and 0 <= new_z < self.depth:
                    new_pos = (new_x, new_y, new_z)
                    new_node = Node(new_pos, parent=vn, generation_iteration=self.last_iteration)
                    new_node.g = vn.g + 1
                    new_node.md = self.base_h_func_min_max(new_pos, self.goal_pos)
                    neighbors.append(new_node)
        else:
            r, c = vn.position
            # 4-way 2D directions (dr, dc)
            directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]

            for dr, dc in directions:
                new_r, new_c = r + dr, c + dc

                # Bounds check for 2D
                if 0 <= new_r < self.rows and 0 <= new_c < self.cols:
                    new_pos = (new_r, new_c)
                    new_node = Node(new_pos, parent=vn, generation_iteration=self.last_iteration)
                    new_node.g = vn.g + 1
                    new_node.md = self.base_h_func_min_max(new_pos, self.goal_pos)
                    neighbors.append(new_node)

        return neighbors

    def add_to_open(self, vn: Node) -> None:
        vn.f = vn.g + vn.h
        if vn.position not in self.generated_before:
            self.nodes_generated += 1
            self.generated_before.add(vn.position)
        self.open_list.push(vn)

    def add_to_close(self, vn: Node, is_expended: bool = True):
        if is_expended:  # need only in lazy if a wall pop we can't expand it.
            if vn.position not in self.closed_list:
                self.nodes_expanded += 1
        self.closed_list[vn.position] = vn

    @staticmethod
    def reconstruct_path(current_node: Node) -> List[tuple]:
        path = []
        temp = current_node
        while temp is not None:
            path.append(temp.position)
            temp = temp.parent
        return path[::-1]

    def base_h_func_min_max(self, v1_pos: tuple, v2_pos: tuple) -> Tuple[int, int, int]:
        """
        Returns: (Manhattan Distance, Min Delta, Max Delta)
        Automatically handles 2D (x,y) or 3D (x,y,z) tuples.
        """
        if self.is_3d:
            dx = abs(v1_pos[0] - v2_pos[0])
            dy = abs(v1_pos[1] - v2_pos[1])
            dz = abs(v1_pos[2] - v2_pos[2])
            return (dx + dy + dz), min(dx, dy, dz), max(dx, dy, dz)
        else:
            dx = abs(v1_pos[0] - v2_pos[0])
            dy = abs(v1_pos[1] - v2_pos[1])
            return (dx + dy), min(dx, dy), max(dx, dy)

    def are_start_and_goal_valid(self, start_node, goal_node) -> bool:
        """
        Checks if the start or goal nodes are trapped inside a wall.
        Returns True if BOTH are walkable. Returns False if EITHER is a wall.
        """
        # Safely check for dimensions without crashing if it doesn't exist
        dimensions = getattr(self, 'dimensions', None)

        # --- 3D Map Check ---
        if dimensions and len(dimensions) == 3:
            w, h, d = dimensions
            sx, sy, sz = start_node.position
            gx, gy, gz = goal_node.position

            start_idx = sz * (w * h) + sy * w + sx
            goal_idx = gz * (w * h) + gy * w + gx

            start_is_wall = self.grid[start_idx] == 1
            goal_is_wall = self.grid[goal_idx] == 1

        # --- 2D Map Check ---
        else:
            sx, sy = start_node.position
            gx, gy = goal_node.position

            # Moving AI unpassable terrain characters
            unpassable = ['@', 'O', 'T', 'W', 'S', 1]
            start_is_wall = self.grid[sy][sx] in unpassable
            goal_is_wall = self.grid[gy][gx] in unpassable

        return not (start_is_wall or goal_is_wall)

    def search(self, vs: Node, vg: Node, start_g: int = 0) -> Generator:
        raise NotImplementedError("Subclasses must implement the search method.")

    def calc_h(self, v1: Node, v2: Node) -> int:
        raise NotImplementedError("Subclasses must implement the calc_h method.")

    def get_next_expansion_node(self) -> Node:
        raise NotImplementedError("Subclasses must implement the get_next_expansion_node method.")