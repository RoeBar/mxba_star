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
    def calc_h(self, v1: Node, v2: Node) -> int | float:
        """
        Calculates the heuristic.
        If walls have been discovered, it uses the Oracle to find the true shortest path.
        note: return float if return math.inf, else return int.
        """
        # If no walls known yet, use standard Manhattan/Diagonal distance
        if len(self.wall_list) == 0:
            return self.base_h_func_min_max(v1.position, v2.position)[0]

        # Check cache: Return the stored true heuristic if it matches current wall constraints
        if v1.position in self.h_updated and \
                self.h_updated[v1.position][0] == len(self.wall_list) and \
                self.h_updated[v1.position][1] > 0 and \
                self.h_updated[v1.position][1] != math.inf:
            return self.h_updated[v1.position][1]

        # Find min_f for pruning the oracle search
        min_f_bound = math.inf
        peek_node = self.open_list.peek()
        if peek_node:
            min_f_bound = peek_node.f

        # Setup and run the oracle
        oracle = self.get_low_level_oracle()
        path_len, path = oracle.search(v1, v2, start_g=v1.g, min_f=min_f_bound)

        # add to sum of lowlevel stats.
        self.local_generated += oracle.nodes_generated
        self.local_expanded += oracle.nodes_expanded
        self.local_walls += oracle.local_walls

        # Calculate the actual heuristic value (h)
        if path_len == math.inf:
            result_h = math.inf
        elif path_len < 0:
            # Handle cases where path_len might be encoded/flagged
            result_h = (path_len * -1) - v1.g
        else:
            result_h = path_len - v1.g

        self.h_updated[v1.position] = (len(self.wall_list), result_h)
        self.latest_oracle_path = path  # Store the path for visualization
        return result_h
    #done
    def get_next_expansion_node(self) -> Node | None:
        while not self.open_list.is_empty():
            vn = self.open_list.pop()

            if vn is None:
                return None

            # 1. Check if the node is updated to the current generation (the check previously missed)
            if vn.generation_iteration == self.last_iteration:
                return vn

            # 2. Node is outdated - recalculate using the oracle
            current_h = vn.h
            new_h = self.calc_h(vn, self.vg)

            # Case A: Path blocked (Infinity)
            if new_h == math.inf:
                vn.h = math.inf
                vn.f = math.inf
                self.generated_before.add(vn.position)
                self.closed_list[vn.position] = vn
                self.open_list.push(vn)
                self.lazy_switch += 1
                # Loop continues and will automatically fetch the next node
                continue

            # Case B: Heuristic Increased (Found new obstacles)
            elif current_h < new_h:
                vn.h = new_h
                vn.f = vn.g + vn.h
                vn.generation_iteration = self.last_iteration
                self.add_to_open(vn)
                self.lazy_switch += 1
                # Loop returns to the start to pull the new best node
                continue

            # Case C: Heuristic is consistent or lower
            else:
                vn.generation_iteration = self.last_iteration
                return vn

        return None
    #done
    def get_low_level_oracle(self)-> LowLevelSearch:
        obstacles = set(self.closed_list.keys()) | self.wall_list
        return LowLevelSearch(self.grid, obstacles, self.open_list)