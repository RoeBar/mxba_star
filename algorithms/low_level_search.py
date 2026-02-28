import math
from typing import Set, Optional, Tuple, List
from algorithms.AStar import AStar
from core.data_structures.Node import Node
from core.data_structures.node_list import NodeList


class LowLevelSearch(AStar):
    """
    A synchronous A* implementation used by MXA* to calculate the exact
    heuristic cost (h*) taking currently known obstacles into account.
    """

    def __init__(self, grid, known_obstacles: Set[Tuple[int, int]], high_level_open_list: Optional[NodeList] = None):
        # We pass dummy start/goal; initialized dynamically during search()
        super().__init__(grid, (0, 0), (0, 0))
        self.known_obstacles = known_obstacles
        self.high_level_open_list = high_level_open_list
        self.parent_start_g = 0

    def search(self, vs: Node, vg: Node, start_g: int = 0, min_f: float = math.inf) -> Tuple[
        float, List[Tuple[int, int]]]:
        """
        Runs the oracle search without yields.
        Returns exact local heuristic cost and the path (for ghost visualization).
        """
        self.init_stats()
        self.goal_pos = vg.position
        self.parent_start_g = start_g

        start_node = Node(vs.position, parent=None, md=vs.md)
        start_node.g = 0
        start_node.h = self.base_h_func_min_max(start_node.position, self.goal_pos)[0]
        self.add_to_open(start_node)

        while not self.open_list.is_empty():
            current_node = self.open_list.pop()

            if current_node is None:
                break

            # Skip duplicate pops (handled by closed list)
            if current_node.position in self.closed_list:
                continue

            # Pruning logic: If current total global f exceeds bound, abort.
            if min_f != math.inf and (current_node.f + self.parent_start_g) > min_f:
                return float(-1 * current_node.f), []

            # Goal Test
            if current_node.position == self.goal_pos:
                return float(current_node.f), self.reconstruct_path(current_node)

            self.add_2_close(current_node)

            for vn in self.get_neighbors(current_node):
                if self.is_wall(vn.position):
                    continue

                if vn.position in self.closed_list:
                    continue

                # High Level Pruning Optimization: Abort this branch if HL Open List has better
                if self.high_level_open_list is not None:
                    hl_node = self.high_level_open_list.get(vn.position)
                    if hl_node is not None and (vn.g + self.parent_start_g >= hl_node.g):
                        continue

                existing_node = self.open_list.get(vn.position)

                if not existing_node or vn.g < existing_node.g:
                    vn.h = self.base_h_func_min_max(vn.position, self.goal_pos)[0]
                    self.add_to_open(vn)

        return math.inf, []

    def is_wall(self, pos: Tuple[int, int]) -> bool:
        """Uses pre-defined knowledge rather than re-sensing."""
        if pos in self.known_obstacles:
            if pos not in self.wall_list:
                self.wall_list.add(pos)
                self.local_walls += 1
            return True
        return False