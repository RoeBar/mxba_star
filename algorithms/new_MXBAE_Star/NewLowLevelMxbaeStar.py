import math
from typing import Generator, Dict, Tuple, List, Optional
from algorithms.BidirectionalSearchAlgorithm import BidirectionalSearchAlgorithm
from algorithms.AStar import AStar
from core.data_structures.Node import Node

class NewLowLevelMxbaeStar(AStar):
    """
        Specialized Low-Level Search (Oracle) for MXBAE*.
        Stops immediately when it intersects any node in the opposing frontier.
    """

    # 1. Added dimensions to signature
    def __init__(self, grid, known_obstacles, high_level_open_list, opp_open, opp_closed, dimensions: Tuple = None):

        # 2. Dynamically create a 3D dummy position so the base class auto-detects 3D correctly!
        dummy_pos = (0, 0, 0) if (dimensions and len(dimensions) == 3) else (0, 0)
        super().__init__(grid, dummy_pos, dummy_pos, dimensions)

        self.known_obstacles = known_obstacles
        self.high_level_open_list = high_level_open_list
        self.opp_open = opp_open
        self.opp_closed = opp_closed
        self.visualize = False

    def is_wall(self, vn: Node) -> bool:
        if vn.position in self.known_obstacles:
            return True
        elif not self.high_level_open_list.is_empty():
            if self.high_level_open_list.is_open(vn):
                if self.high_level_open_list.get(vn.position) is not None:
                    if vn.g + self.start_g >= self.high_level_open_list.get(vn.position).g:
                        return True
                    else:
                        return False
                else:
                    return False
            else:
                return False
        return False

    # 3. Updated return type hint for path to support 3D tuples
    def search(self, vs: Node, vg: Node, start_g: int = 0, min_f=math.inf) -> Tuple[float, List[Tuple[int, ...]]]:
        self.init_stats()
        vs = Node(vs.position)
        vg = Node(vg.position)
        vs.g = 0
        self.start_g = start_g
        self.goal_pos = vg.position
        vs.md = self.base_h_func_min_max(vs.position, vg.position)
        vs.h = vs.md[0]
        self.add_to_open(vs)
        while not self.open_list.is_empty():
            vn: Node = self.open_list.pop()
            if vn is None:
                return math.inf, []
            self.add_to_close(vn)

            opp_node = self.opp_open.get(vn.position)
            # if not opp_node:
            #     opp_node = self.opp_closed.get(vn.position)

            if opp_node:
                heuristic_price = vn.g + opp_node.g
                return float(heuristic_price), self.reconstruct_path(vn)

            # from now same as LowLevelSearch of MXA*.
            elif min_f != math.inf and vn.f + self.start_g > min_f:
                return vn.f * -1, []
            else:
                for neighbor in self.get_neighbors(vn):
                    neighbor.g = vn.g + 1
                    neighbor.parent = vn
                    # Check if neighbor is obstacle
                    if self.is_wall(neighbor):
                        self.wall_list.add(neighbor.position)
                        continue
                    elif not self.open_list.is_open(neighbor) and neighbor.position not in self.closed_list:
                        neighbor.h = self.base_h_func_min_max(neighbor.position, vg.position)[0]
                        self.add_to_open(neighbor)
                    elif self.open_list.is_open(neighbor) and self.open_list.get(neighbor.position).g > vn.g + 1:
                        neighbor.h = self.base_h_func_min_max(neighbor.position, vg.position)[0]
                        self.add_to_open(neighbor)
                    elif neighbor.position in self.closed_list and self.closed_list[neighbor.position].g > vn.g + 1:
                        print("Error: Reopening closed node")
                        raise Exception("reopen")
        return math.inf, []

    def base_h_func_min_max(self, p1: Tuple, p2: Tuple) -> Tuple[int, int, int]:
        """
        Calculates the base heuristic tuple (3 elements).
        Dynamically swaps md[0] to the opposing g-value upon collision,
        preserving md[1] and md[2] exactly as the base class generated them.
        """
        # 1. Get the original 3-element tuple from the base class
        base_md = super().base_h_func_min_max(p1, p2)

        # 2. Check for an opposing frontier collision
        opp_node = self.opp_open.get(p1) #or self.opp_closed.get(p1)

        if opp_node:
            # 3. Swap md[0] to opp_g, strictly preserving md[1] and md[2]
            return opp_node.g, base_md[1], base_md[2]

        # 4. No collision, return the original untouched tuple
        return base_md


