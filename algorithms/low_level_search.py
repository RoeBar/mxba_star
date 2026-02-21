import math
from typing import Set, Dict, Optional, Tuple, List
from algorithms.AStar import AStar
from core.data_structures.Node import Node
from core.data_structures.node_list import NodeList


class LowLevelSearch(AStar):
    """
    A specialized A* implementation used to calculate the exact heuristic cost (h*)
    from a node to the goal based on the currently known obstacles.

    This runs synchronously (does not yield) and returns a tuple:
    (float cost, list of path nodes for the ghost visualization).
    """

    def __init__(self, grid, known_obstacles: Set[Tuple[int, int]], high_level_open_list: Optional[NodeList] = None):
        """
        Args:
            grid: The map grid (used for dimensions and boundaries).
            known_obstacles: A set of positions to treat as walls (often the high-level Closed List).
            high_level_open_list: Reference to the main search's Open List for pruning.
        """
        # We pass a dummy start/goal to super because we reset them dynamically in search()
        super().__init__(grid, (0, 0), (0, 0))

        self.known_obstacles = known_obstacles
        self.high_level_open_list = high_level_open_list
        self.parent_start_g = 0  # To track global G for pruning

    def search(self, Vs: Node, Vg: Node, start_g: int = 0, min_f: float = math.inf) -> Tuple[float, List[Tuple[int, int]]]:
        """
        Runs A* synchronously to find the shortest path cost.
        """
        self.init_stats()
        self._vs = Vs
        self._vg = Vg
        self.start_g = start_g
        vs = Node(Vs.position, parent=None,md=Vs.md)
        vg = Node(Vg.position, parent=None, md=Vg.md)
        vs.g = start_g
        if vs is None:
            vs.g = 0
        vs.h = self.base_h_func_min_max(vs.position, vg.position)[0]
        self.add_to_open(vs)
        while not self.open_list.is_empty():
            current = self.get_next_expansion_node() # get best node from open list using lazy removal.
            if current is None:
                return math.inf, []
            self.add_2_close(current)
            # 1. Goal Test
            if current.position == vg.position:
                return current.f, self.reconstruct_path(current)
            # 2. Pruning: If current total cost exceeds the bound, stop early.
            elif min_f != math.inf and current.f > min_f:
                return -1 * current.f, []
            # 3. Expand neighbors
            else:
                # add_to_close will update count_expanded.
                for vn in self.get_neighbors(current):
                    vn.g = current.g + 1
                    vn.parent = current   #also do it in get neighbors,duble check.

                    if self.is_wall(vn) == 1:
                        continue

                    elif not self.open_list.contains(vn.position) and vn.position not in self.closed_list:
                        vn.h = self.base_h_func_min_max(vn.position, vg.position)[0]
                        self.add_to_open(vn)

                    elif self.open_list.contains(vn.position) and self.open_list.get(vn.position).g > current.g + 1 :
                        vn.h = self.base_h_func_min_max(vn.position, vg.position)[0]
                        self.add_to_open(vn)

                    elif vn.position in self.closed_list and self.closed_list[vn.position].g > current.g + 1:
                        print("Error: Reopening closed node")
                        raise Exception("reopen")
                        return math.inf, []
        return math.inf, []

    def is_wall(self, node: Node) -> bool:
        """
        Checks if a node is a wall based on the known obstacles or biger g then high level open list.
        """
        if node.position in self.known_obstacles:
            if node.position not in self.wall_list :
                    self.wall_list.add(node.position)
                    self.local_walls += 1
            return True
        elif self.high_level_open_list is not None and self.high_level_open_list.contains(node.position):
            # FIXED: node.g already includes start_g. Also changed to <=
            if self.high_level_open_list.get(node.position).g <= node.g:
                self.wall_list.add(node.position)
                self.local_walls += 1
                return True

        return False