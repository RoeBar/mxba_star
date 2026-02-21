import math
from typing import Optional, Tuple ,List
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
        # The GUI can read this to draw the "Ghost" overlay.
        self.latest_oracle_path: List[Tuple[int, int]] = []

    def _on_node_generated(self, node: Node):
        """
        Hook: Called when a node is added/updated in Open List.
        Tags the node with the current iteration so we know if it's 'fresh'.
        """
        node.generation_iteration = self.last_iteration

    def _on_node_closed(self, node: Node):
        """
        Hook: Called when a node is moved to Closed List.
        Increments the iteration count, invalidating old heuristics.
        """
        self.last_iteration += 1

    def get_next_expansion_node(self) -> Optional[Node]:
        """
        Extracts the best node using Lazy Evaluation.
        If the node's heuristic is stale (from an old iteration), we re-calculate it
        using the Oracle. If H increases, we re-insert it instead of expanding.
        """
        while not self.open_list.is_empty():

            # 1. Pop the best node (optimistic F)
            vn = self.open_list.pop()

            if vn is None:
                return None

            # 2. Check if Fresh
            # If the node was generated in the current iteration, it's up to date.
            # We use getattr because 'generation_iteration' is dynamically added.
            gen_iter = getattr(vn, 'generation_iteration', -1)  #if not set, gen_iter = -1, which is stale.

            if gen_iter == self.last_iteration:
                return vn

            # 3. Stale Node -> Recalculate H (Expensive Oracle)
            curr_h = vn.h
            new_h = self._calculate_oracle_h(vn)

            # Case A: Path blocked (Infinity)
            if new_h == math.inf:
                # We mark it as infinite and effectively discard it (or keep in closed as dead)
                # In original code, it sets f=inf and re-adds to hash_open, but practically it's dead.
                # We will just treat it as a wall/dead end here by NOT returning it.
                # However, to be consistent with visualization/logic, we can close it or ignore.
                self.lazy_switch += 1
                # We don't return it. We loop again to get the next best.
                continue

            # Case B: Heuristic Increased (Found new obstacles)
            elif new_h > curr_h:
                # Update Node stats
                vn.h = new_h
                vn.f = vn.g + vn.h
                # Update tie-breaking tuple: (new_h, min_d, max_d)
                vn.md = (new_h, vn.md[1], vn.md[2])     # will not affect tie-breaking since using only md[2]

                # Tag as fresh for THIS iteration
                vn.generation_iteration = self.last_iteration

                # Push back into Open List (Lazy Re-insertion)
                self.open_list.push(vn)
                self.lazy_switch += 1

                # Loop again to find the true best node
                continue

            # Case C: Heuristic is consistent (or lower, which shouldn't happen with consistent H)
            else:
                # It's valid. Update tag and return.
                vn.generation_iteration = self.last_iteration
                return vn

        return None

    def _calculate_oracle_h(self, node: Node) -> float:
        """
        Uses LowLevelSearch to find true distance.
        Updates self.latest_oracle_path for visualization.
        """
        # Clear previous ghost path
        self.latest_oracle_path = []

        # 1. Check Cache
        if node.position in self.h_updated:
            wall_count, cached_h = self.h_updated[node.position]
            if wall_count == len(self.wall_list):
                # Note: We don't have the path for cached values,
                # so the ghost won't show for cache hits (which is fine/cleaner).
                return cached_h

        # 2. Setup Oracle
        obstacles = set(self.closed_list.keys()) | self.wall_list
        oracle = LowLevelSearch(self.grid, obstacles, self.open_list)

        # 3. Determine Pruning Bound
        min_f_bound = math.inf
        peek_node = self.open_list.peek()
        if peek_node:
            min_f_bound = peek_node.f

        # 4. Run Search (Now returns Tuple)
        path_cost_f, path_found = oracle.search(node, Node(self.goal_pos), start_g=node.g, min_f=min_f_bound)

        # 5. Store the path for the GUI
        self.latest_oracle_path = path_found

        # 6. Update Stats
        self.local_generated += oracle.nodes_generated
        self.local_expanded += oracle.nodes_expanded
        self.local_walls += oracle.local_walls

        # 7. Parse Result
        result_h = math.inf
        if path_cost_f == math.inf:
            result_h = math.inf
        elif path_cost_f < 0:
            result_h = abs(path_cost_f) - node.g
        else:
            result_h = path_cost_f - node.g

        # 8. Update Cache
        self.h_updated[node.position] = (len(self.wall_list), result_h)

        return result_h