from typing import Dict, List, Tuple,Generator
from core.data_structures.Node import Node
from core.data_structures.Open_list import Open_list

class SearchAlgorithm:
    """
    Abstract base class for search algorithms.
    Manages global statistics and grid logic safely to avoid double-counting.
    """

    def __init__(self, grid, start_pos, goal_pos):
        self.visualize = True

        self.grid = grid
        self.rows = len(grid)
        self.cols = len(grid[0])
        self.start_pos = start_pos
        self.goal_pos = goal_pos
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

    def is_wall(self,position:Tuple[int,int])->bool:
        """
        Checks if a position is a wall.
        Manages sensing cost and builds the wall knowledge base.
        """
        if position in self.sensing:
            return position in self.wall_list

        # Charge sensing cost
        self.sensing.add(position)
        r, c = position
        is_obstacle = (self.grid[r][c] != 0)

        if is_obstacle:
            self.wall_list.add(position)

        return is_obstacle

    def get_neighbors(self,vn:Node)->List[Node]:
        """
        Returns adjacent valid grid coordinates as Nodes.
        Does NOT check for walls (left to specific algorithmic implementation).
        """
        neighbors = []
        directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]
        r, c = vn.position

        for dr, dc in directions:
            new_r, new_c = r + dr, c + dc

            if 0 <= new_r < self.rows and 0 <= new_c < self.cols:
                new_pos = (new_r, new_c)

                new_node = Node(new_pos, parent=vn,generation_iteration=self.last_iteration)
                new_node.g = vn.g + 1
                new_node.md = self.base_h_func_min_max(new_pos, self.goal_pos)

                neighbors.append(new_node)

        return neighbors

    def add_to_open(self,vn:Node)->None:
        vn.f = vn.g + vn.h
        if vn.position not in self.generated_before:
            self.nodes_generated += 1
            self.generated_before.add(vn.position)
        self.open_list.push(vn)

    def add_to_close(self,vn:Node,is_expended:bool=True):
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

    @staticmethod
    def base_h_func_min_max(v1_pos: tuple, v2_pos: tuple) -> Tuple[int, int, int]:
        """Returns: (Manhattan Distance, Min(dx, dy), Max(dx, dy))"""
        x = abs(v1_pos[0] - v2_pos[0])
        y = abs(v1_pos[1] - v2_pos[1])
        return (x + y), min(x, y), max(x, y)

    def search(self, vs: Node, vg: Node, start_g: int = 0) -> Generator:
        raise NotImplementedError("Subclasses must implement the search method.")

    def calc_h(self, v1: Node, v2: Node) -> int:
        raise NotImplementedError("Subclasses must implement the calc_h method.")

    def get_next_expansion_node(self) -> Node:
        raise NotImplementedError("Subclasses must implement the get_next_expansion_node method.")
