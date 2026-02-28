import math
from typing import Optional, Tuple, List
from algorithms.AStar import AStar
from algorithms.low_level_search import LowLevelSearch
from core.data_structures.Node import Node


class MXAStar(AStar):
    """
    MXA*: Advanced A* implementing Lazy Evaluation and dynamic heuristic
    re-calculation utilizing an inner Oracle search.
    """

    def __init__(self, grid, start_pos, goal_pos):
        super().__init__(grid, start_pos, goal_pos)
        self.last_iteration = 0
        self.h_updated = {}
        self.latest_oracle_path: List[Tuple[int, int]] = []

    def add_to_open(self, node: Node) -> None:
        # Tag the node with the iteration to enable Lazy Evaluation
        node.generation_iteration = self.last_iteration
        super().add_to_open(node)

    def add_2_close(self, node: Node) -> None:
        super().add_2_close(node)
        self.last_iteration += 1

    def get_next_expansion_node(self) -> Optional[Node]:
        """
        Extends AStar behavior with Lazy Evaluation of heuristics.
        """
        while not self.open_list.is_empty():
            vn = self.open_list.pop()

            if vn is None:
                return None

            # Prevent double expansion in Lazy Deletion
            if vn.position in self.closed_list:
                continue

            gen_iter = getattr(vn, 'generation_iteration', -1)

            # Node is fresh
            if gen_iter == self.last_iteration:
                return vn

            # Node is stale; recalculate heuristic via Oracle
            curr_h = vn.h
            new_h = self.calc_h(vn, self.vg)

            # Case A: Infinite cost -> Discard logic
            if new_h == math.inf:
                vn.h = math.inf
                vn.f = math.inf
                self.lazy_switch += 1
                self.last_iteration += 1
                continue

            # Case B: Heuristic increased -> Reinsert and re-evaluate
            elif new_h > curr_h:
                vn.h = new_h
                vn.f = vn.g + vn.h
                vn.md = (new_h, vn.md[1], vn.md[2])

                self.lazy_switch += 1
                self.add_to_open(vn)  # Note: add_to_open will tag it with last_iteration
                continue

            # Case C: Heuristic consistent
            else:
                vn.generation_iteration = self.last_iteration
                return vn

        return None

    def calc_h(self, v1: Node, v2: Node) -> float:
        """Calculates true heuristic using Oracle based on discovered walls."""
        if len(self.wall_list) == 0:
            return self.base_h_func_min_max(v1.position, v2.position)[0]

        # Check Cache
        if v1.position in self.h_updated:
            wall_count, cached_h = self.h_updated[v1.position]
            if wall_count == len(self.wall_list) and cached_h > 0 and cached_h != math.inf:
                return cached_h

        # Compute optimal pruning bound
        min_f_bound = math.inf
        peek_node = self.open_list.peek()
        if peek_node:
            min_f_bound = peek_node.f

        # Initiate Oracle search
        obstacles = set(self.closed_list.keys()) | self.wall_list
        oracle = LowLevelSearch(self.grid, obstacles, self.open_list)

        path_len, path = oracle.search(v1, v2, start_g=v1.g, min_f=min_f_bound)

        # Append LowLevel Stats
        self.local_generated += oracle.nodes_generated
        self.local_expanded += oracle.nodes_expanded
        self.local_walls += oracle.local_walls

        if path_len == math.inf:
            result_h = math.inf
        elif path_len < 0:
            result_h = abs(path_len) - v1.g
        else:
            result_h = path_len - v1.g
            # Cache the strictly valid results
            self.h_updated[v1.position] = (len(self.wall_list), result_h)
            self.latest_oracle_path = path

        return result_h