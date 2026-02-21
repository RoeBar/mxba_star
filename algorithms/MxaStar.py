import math
from typing import Optional, Tuple, List, Generator
from algorithms.AStar import AStar
from algorithms.low_level_search import LowLevelSearch
from core.data_structures.Node import Node


class MXAStar(AStar):
    """
    MXA*: An advanced A* runner that dynamically updates heuristics.
    It combines a standard search with a 'Perfect A*' oracle. When obstacles are encountered,
    the heuristic (h-value) is re-calculated based on the known map state.

    It implements 'Lazy Evaluation' in the Open List to handle these changing heuristics efficiently.
    """

    def __init__(self, grid, start_pos, goal_pos):
        super().__init__(grid, start_pos, goal_pos)
        # Tracks the iteration of the search (used to invalidate cached h-values)
        self.last_iteration = 0
        # Cache for heuristic values: {position: (wall_count_at_calc_time, h_value)}
        self.h_updated = {}
        # VISUALIZATION FIELD: Stores the path found by the last Oracle run
        self.latest_oracle_path: List[Tuple[int, int]] = []
    #done
    def add_to_open(self, node: Node) -> None:
        """
        :param node:
        :return: none
        """
        super().add_to_open(node)
    #done
    def add_2_close(self, node: Node) -> None:
        """
        :param node:
        :return: None
        """
        super().add_2_close(node)
        self.last_iteration += 1
    #done
    def calc_h(self, v1: Node, v2: Node) -> int|float:
        """
        Calculates the heuristic.
        If walls have been discovered, it uses the Oracle to find the true shortest path.
        note: return float if return math.inf, else return int.
        """
        # If no walls known yet, use standard Manhattan
        if len(self.wall_list) == 0:
            return self.base_h_func_min_max(v1.position, v2.position)[0]

        # Check cache: if we already calculated h for this node with the current set of walls
        if v1.position in self.h_updated and \
                self.h_updated[v1.position][0] == len(self.wall_list) and \
                self.h_updated[v1.position][1] > 0 and \
                self.h_updated[v1.position][1] != math.inf:
            return self.h_updated[v1.position][1]

        # find min_f for pruning the oracle search
        min_f_bound = math.inf
        peek_node = self.open_list.peek()
        if peek_node:
            min_f_bound = peek_node.f
        # setup and run the oracle
        oracle = self.get_low_level_oracle()
        path_len, path = oracle.search(v1, v2, start_g=v1.g, min_f=min_f_bound)
        # Update local stats from the sub-search
        self.local_generated=+ oracle.nodes_generated
        self.local_expanded=+ oracle.nodes_expanded
        self.local_walls=+ oracle.local_walls
        # Cache the result
        self.h_updated[v1.position] = (len(self.wall_list), path_len)

        # Handle pruning/infinity results
        if path_len < 0:
            path_len = path_len * -1
        if path_len == math.inf:
            return math.inf
        return path_len

    #todo
    def get_next_expansion_node(self) -> Node | None:
        vn = self.open_list.pop()
        done = (vn.generation_iteration == self.last_iteration)
        while not done:
            current_h=vn.h
            new_h = self.calc_h(vn, self.vg)
            # case A: Path blocked (Inf)
            if new_h == math.inf:
                vn.h = new_h
                vn.f = math.inf
                self.generated_before.add(vn.position)
                self.add_to_open(vn)    # can replace it with add to close but the what original MXA did
                self.last_iteration += 1
                vn = self.open_list.pop() # get next node
                self.lazy_switch += 1   # increase counter of recalculation of heuristic
                continue
            elif current_h < new_h:
                vn.h = new_h
                vn.f = vn.g + vn.h
                self.add_to_open(vn)
                vn = self.open_list.pop() # get next node
                self.lazy_switch += 1   # increase counter of recalculation of heuristic
                continue
                # Case: Heuristic is consistent or lower (Good to go) or vn = none
            else:
                done = True
        return vn
    #done
    def get_low_level_oracle(self)-> LowLevelSearch:
        obstacles = set(self.closed_list.keys()) | self.wall_list
        return LowLevelSearch(self.grid, obstacles, self.open_list)