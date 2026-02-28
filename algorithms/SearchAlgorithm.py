from typing import Dict, List, Tuple
from core.data_structures.Node import Node
from core.data_structures.node_list import NodeList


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

        self.nodes_expanded = 0
        self.nodes_generated = 0

        # Stats for low-level searches (Oracle)
        self.local_generated = 0
        self.local_expanded = 0
        self.local_walls = 0
        self.lazy_switch = 0

        # Knowledge tracking
        self.sensing = set()
        self.wall_list = set()
        self.generated_before = set()

        # Data structures
        self.open_list = NodeList("Open")
        self.closed_list: Dict[tuple, Node] = {}

    def init_stats(self) -> None:
        """Resets performance counters before a new search."""
        self.nodes_expanded = 0
        self.nodes_generated = 0
        self.sensing = set()
        self.wall_list = set()
        self.generated_before = set()

    def is_wall(self, pos: Tuple[int, int]) -> bool:
        """
        Checks if a position is a wall.
        Manages sensing cost and builds the wall knowledge base.
        """
        if pos in self.sensing:
            return pos in self.wall_list

        # Charge sensing cost
        self.sensing.add(pos)
        r, c = pos
        is_obstacle = (self.grid[r][c] != 0)

        if is_obstacle:
            self.wall_list.add(pos)

        return is_obstacle

    def get_neighbors(self, node: Node) -> List[Node]:
        """
        Returns adjacent valid grid coordinates as Nodes.
        Does NOT check for walls (left to specific algorithmic implementation).
        """
        neighbors = []
        directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]
        r, c = node.position

        for dr, dc in directions:
            new_r, new_c = r + dr, c + dc

            if 0 <= new_r < self.rows and 0 <= new_c < self.cols:
                new_pos = (new_r, new_c)
                new_md = self.base_h_func_min_max(new_pos, self.goal_pos)

                new_node = Node(new_pos, parent=node, md=new_md)
                new_node.g = node.g + 1
                neighbors.append(new_node)

        return neighbors

    def add_to_open(self, node: Node) -> None:
        """
        Calculates f-cost, pushes to Open List, and safely tracks generation stats.
        """
        node.f = node.g + node.h
        self.open_list.push(node)

        if node.position not in self.generated_before:
            self.nodes_generated += 1
            self.generated_before.add(node.position)

    def add_2_close(self, node: Node) -> None:
        """
        Adds node to Closed List and safely tracks expansion stats.
        """
        if node.position not in self.closed_list:
            self.nodes_expanded += 1
            self.closed_list[node.position] = node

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