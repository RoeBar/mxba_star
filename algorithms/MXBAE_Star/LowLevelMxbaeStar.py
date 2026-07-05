import math
from typing import Generator, Dict, Tuple, List, Optional
from algorithms.BidirectionalSearchAlgorithm import BidirectionalSearchAlgorithm
from algorithms.AStar import AStar
from core.data_structures.Node import Node

class LowLevelMxbaeStar(AStar):
    """
        Specialized Low-Level Search (Oracle) for MXBAE*.
        Stops immediately when it intersects any node in the opposing frontier.
    """

    def __init__(self, grid, known_obstacles, high_level_open_list, opp_open, opp_closed, dimensions: Tuple = None):

        dummy_pos = (0, 0, 0) if (dimensions and len(dimensions) == 3) else (0, 0)
        super().__init__(grid, dummy_pos, dummy_pos, dimensions)

        self.known_obstacles = known_obstacles
        self.high_level_open_list = high_level_open_list
        self.opp_open = opp_open
        self.opp_closed = opp_closed
        self.visualize = False
        self._last_collision = None

    # def is_wall(self, vn: Node) -> bool:
    #     if vn.position in self.known_obstacles:
    #         return True
    #     elif not self.high_level_open_list.is_empty():
    #         if self.high_level_open_list.is_open(vn):
    #             if self.high_level_open_list.get(vn.position) is not None:
    #                 if vn.g + self.start_g >= self.high_level_open_list.get(vn.position).g:
    #                     return True
    #                 else:
    #                     return False
    #             else:
    #                 return False
    #         else:
    #             return False
    #     return False

    def is_wall(self, vn: Node) -> bool:
        if vn.position in self.known_obstacles:
            return True

        if self.high_level_open_list.is_empty():
            return False

        current_hl_node = self.high_level_open_list.get(vn.position)
        if current_hl_node is None:
            return False

        # Keep low-level from exploring states not improving current high-level g.
        return vn.g + self.start_g >= current_hl_node.g

    def search(self, vs: Node, vg: Node, start_g: int = 0, min_f=math.inf) -> Tuple[float, List[Tuple[int, ...]]]:
        self.init_stats()
        self._last_collision = None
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

            if vn.position == self.goal_pos:
                return float(vn.g), self.reconstruct_path(vn)

            opp_node = self.opp_closed.get(vn.position)
            if opp_node:
                heuristic_price = vn.g + opp_node.g
                self._last_collision = {
                    "meet_pos": vn.position,
                    "opp_node": opp_node,
                    "oracle_g": vn.g,
                }
                return float(heuristic_price), self.reconstruct_path(vn)

            elif min_f != math.inf and vn.f + self.start_g > min_f:
                return vn.f * -1, []
            else:
                for neighbor in self.get_neighbors(vn):
                    neighbor.g = vn.g + 1
                    neighbor.parent = vn

                    # Diagnostic check for heuristic consistency
                    # Calculate temporary heuristic for the neighbor to test the triangle inequality
                    temp_h = self.base_h_func_min_max(neighbor.position, vg.position)[0]

                    # If parent's h is greater than neighbor's h + cost (which is 1),
                    # the heuristic is inconsistent and WILL cause a re-open later.
                    if getattr(vn, 'h', 0) > 1 + temp_h:
                        print(f"--- INCONSISTENCY DETECTED ---")
                        print(f"Parent: {vn.position} | h={vn.h} | g={vn.g}")
                        print(f"Neighbor: {neighbor.position} | h={temp_h} | g={neighbor.g}")
                        print(f"Difference is {vn.h - temp_h}, which is > 1!")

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
        base_md = super().base_h_func_min_max(p1, p2)
        opp_node = self.opp_closed.get(p1)
        if opp_node:
            return opp_node.g , base_md[1], base_md[2]

        return base_md
