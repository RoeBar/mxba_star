import math
from typing import Dict, List, Set, Tuple

from algorithms.SearchAlgorithm import SearchAlgorithm
from algorithms.MXBAE_Star.MXBAE_LL2.low_level_node_ll2 import LowLevelNodeLL2
from algorithms.MXBAE_Star.MXBAE_LL2.open_list_ll2 import OpenListLL2
from core.data_structures.Node import Node


class LowLevelMxbaeLL2(SearchAlgorithm):
    """
    LL2 low-level Oracle.
    Termination collision is strictly against opposing CLOSED list.
    """

    def __init__(
        self,
        grid,
        known_obstacles: Set[Tuple[int, ...]],
        high_level_open_list,
        opp_open,
        opp_closed: Dict[Tuple[int, ...], Node],
        dimensions: Tuple = None,
    ):
        dummy_pos = (0, 0, 0) if (dimensions and len(dimensions) == 3) else (0, 0)
        super().__init__(grid, dummy_pos, dummy_pos, dimensions)

        self.known_obstacles = known_obstacles
        self.high_level_open_list = high_level_open_list
        self.opp_open = opp_open
        self.opp_closed = opp_closed
        self.visualize = False
        self.open_list = OpenListLL2("Open_LL2")

    def _neighbors(self, vn: LowLevelNodeLL2, goal_pos: Tuple[int, ...]) -> List[LowLevelNodeLL2]:
        neighbors: List[LowLevelNodeLL2] = []

        if self.is_3d:
            x, y, z = vn.position
            directions = [(-1, 0, 0), (1, 0, 0), (0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1)]
            for dx, dy, dz in directions:
                nx, ny, nz = x + dx, y + dy, z + dz
                if 0 <= nx < self.cols and 0 <= ny < self.rows and 0 <= nz < self.depth:
                    next_node = LowLevelNodeLL2((nx, ny, nz), parent=vn)
                    next_node.g = vn.g + 1
                    next_node.md = self.base_h_func_min_max(next_node.position, goal_pos)
                    neighbors.append(next_node)
        else:
            r, c = vn.position
            directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]
            for dr, dc in directions:
                nr, nc = r + dr, c + dc
                if 0 <= nr < self.rows and 0 <= nc < self.cols:
                    next_node = LowLevelNodeLL2((nr, nc), parent=vn)
                    next_node.g = vn.g + 1
                    next_node.md = self.base_h_func_min_max(next_node.position, goal_pos)
                    neighbors.append(next_node)

        return neighbors

    def is_blocked(self, vn: LowLevelNodeLL2) -> bool:
        if vn.position in self.known_obstacles:
            return True

        if self.high_level_open_list.is_empty():
            return False

        current_hl_node = self.high_level_open_list.get(vn.position)
        if current_hl_node is None:
            return False

        # Keep low-level from exploring states not improving current high-level g.
        return vn.g + self.start_g >= current_hl_node.g

    def calc_h(self, v1: LowLevelNodeLL2, v2: LowLevelNodeLL2) -> int:
        return self.base_h_func_min_max(v1.position, v2.position)[0]

    def base_h_func_min_max(self, p1: Tuple, p2: Tuple) -> Tuple[int, int, int]:
        base_md = super().base_h_func_min_max(p1, p2)
        opp_node = self.opp_open.get(p1)
        if opp_node:
            return opp_node.g, base_md[1], base_md[2]
        return base_md

    @staticmethod
    def reconstruct_path(current_node: LowLevelNodeLL2) -> List[Tuple[int, ...]]:
        path: List[Tuple[int, ...]] = []
        temp = current_node
        while temp is not None:
            path.append(temp.position)
            temp = temp.parent
        return path[::-1]

    def search(
        self,
        vs: Node,
        vg: Node,
        start_g: int = 0,
        min_f: float = math.inf,
    ) -> Tuple[float, float, List[Tuple[int, ...]]]:
        self.init_stats()
        self.start_g = start_g

        start = LowLevelNodeLL2(vs.position)
        goal = LowLevelNodeLL2(vg.position)
        self.goal_pos = goal.position

        start.g = 0
        start.h = self.calc_h(start, goal)
        start.f = start.g + start.h
        start.md = self.base_h_func_min_max(start.position, goal.position)
        self.open_list.push(start)
        self.generated_before.add(start.position)
        self.nodes_generated = 1

        while not self.open_list.is_empty():
            vn = self.open_list.pop()
            if vn is None:
                return math.inf, math.inf, []

            self.closed_list[vn.position] = vn
            self.nodes_expanded += 1

            # LL2 strict collision: terminate only on opposing CLOSED.
            opp_node = self.opp_closed.get(vn.position)
            if opp_node is not None:
                total_path_cost = vn.g + self.start_g + opp_node.g
                gap = vn.g
                return float(total_path_cost), float(gap), self.reconstruct_path(vn)

            if min_f != math.inf and vn.f + self.start_g > min_f:
                return vn.f * -1, math.inf, []

            for neighbor in self._neighbors(vn, goal.position):
                if self.is_blocked(neighbor):
                    self.wall_list.add(neighbor.position)
                    continue

                in_closed = neighbor.position in self.closed_list
                in_open = self.open_list.get(neighbor.position)

                if not in_closed and in_open is None:
                    neighbor.h = self.calc_h(neighbor, goal)
                    neighbor.f = neighbor.g + neighbor.h
                    self.open_list.push(neighbor)
                    if neighbor.position not in self.generated_before:
                        self.generated_before.add(neighbor.position)
                        self.nodes_generated += 1
                elif in_open is not None and in_open.g > neighbor.g:
                    neighbor.h = self.calc_h(neighbor, goal)
                    neighbor.f = neighbor.g + neighbor.h
                    self.open_list.push(neighbor)

        return math.inf, math.inf, []
