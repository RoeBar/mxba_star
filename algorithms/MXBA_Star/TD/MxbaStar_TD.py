import math
from typing import Tuple, Optional
from algorithms.MXBA_Star.base.MxbaStar import MxbaStar
from algorithms.MXBA_Star.TD.LowLevelMxbaStar_TD import LowLevelMxbaStar_TD
from core.data_structures.Node import Node


class MxbaStar_TD(MxbaStar):
    """
    MXBA* TD variant with direction-specific tie-breaking.
    High-Level: minimum-gap tie-break (populates Node.frontier_gap from the
    Oracle's exact collision gap cost).
    Low-Level: high-h tie-break (via LowLevelMxbaStar_TD / OracleNode).

    Inherits all shared bidirectional logic from MxbaStar; only the methods
    that depend on the gap-aware Oracle (and the resulting frontier_gap
    tie-break) are overridden here.
    """

    def get_low_level(self):
        curr_open, curr_closed, opp_open, opp_closed = self.get_lists(self.direction)
        obstacles = set(curr_closed.keys()) | self.wall_list
        return self.with_deadline(
            LowLevelMxbaStar_TD(
                self.grid, obstacles, curr_open, opp_open, opp_closed, self.dimensions
            )
        )

    def calc_h(self, v1: Node,v2: Node) -> Tuple[float, Optional[float]]:

        # If no walls known yet, use standard Manhattan
        if len(self.wall_list) == 0:
            return self.base_h_func_min_max(v1.position, v2.position)[0], None

        if self.direction == 0:
            target_pos, cache = self.goal_pos, self.cache_f
        else:
            target_pos, cache = self.start_pos, self.cache_b

        # Cache lookup disabled: always run the oracle (the store below is kept for _is_pruned_h).
        # if v1.position in cache and \
        #         cache[v1.position][0] == len(self.wall_list) and \
        #         cache[v1.position][1] > 0 and \
        #         cache[v1.position][1] != math.inf:
        #     return cache[v1.position][1], None

        curr_open, _, _, _ = self.get_lists(self.direction)
        next_best_node = curr_open.peek()
        pruning_bound = next_best_node.f if next_best_node is not None else math.inf
        pruning_bound = pruning_bound

        # Run search to find exact cost to goal from v1
        oracle = self.get_low_level()
        path_len , path, gap_cost = oracle.search(v1, v2, v1.g, pruning_bound)

        # Update local stats from the sub-search
        self.local_generated += oracle.nodes_generated
        self.local_expanded += oracle.nodes_expanded
        self.local_walls += len(oracle.wall_list)

        # # Cache the result
        cache[v1.position] = (len(self.wall_list), path_len)
        # Oracle may return [] when pruned (min_f) or unreachable; do not wipe a
        # drawable ghost from an earlier calc_h in the same expand_d neighbor loop.
        if len(path) >= 2:
            self.latest_oracle_path = path
        elif path_len == math.inf:
            self.latest_oracle_path = []

        # Handle pruning/infinity results
        if path_len < 0:
            path_len = path_len * -1
        if path_len == math.inf:
            return math.inf, None

        return path_len, gap_cost

    def get_next_expansion_node(self) -> Node | None:
        """
        Picks direction, pops the best node, and verifies its heuristic.
        If the heuristic increases, it updates the node, pushes it back,
        and restarts the selection process.
        """

        # Pick initial direction and pop
        self.update_direction_stats(self.decide_direction())

        curr_open, _, _, _ = self.get_lists(self.direction)
        vn: Node = curr_open.pop()

        if vn is None:
            return None

        last_iteration_dir = self.last_iteration_f if self.direction == 0 else self.last_iteration_b
        done = (vn.generation_iteration == last_iteration_dir)

        while not done:
            curr_h = vn.h

            #  Target depends on direction!
            target_node = Node(self.goal_pos) if self.direction == 0 else Node(self.start_pos)
            new_h, new_gap = self.calc_h(vn, target_node)
            vn.frontier_gap = new_gap

            # Case A: Path blocked (Inf)
            if new_h == math.inf:
                vn.h = math.inf
                vn.f = math.inf
                self.generated_before.add(vn.position)
                self.add_to_open_dir(vn, self.direction)

                # Update the GLOBAL class counters
                if self.direction == 0:
                    self.last_iteration_f += 1
                else:
                    self.last_iteration_b += 1

                self.lazy_switch += 1

                # Re-pick direction and pop again
                self.update_direction_stats(self.decide_direction())
                curr_open, _, _, _ = self.get_lists(self.direction)
                last_iteration_dir = self.last_iteration_f if self.direction == 0 else self.last_iteration_b

                vn = curr_open.pop()
                if vn is None: return None
                done = (vn.generation_iteration == last_iteration_dir)

            # Case B: Heuristic Increased (found a wall/obstacle)
            elif curr_h < new_h:
                vn.h = new_h
                vn.f = vn.g + vn.h
                self.add_to_open_dir(vn, self.direction)

                # Update the GLOBAL class counters
                if self.direction == 0:
                    self.last_iteration_f += 1
                else:
                    self.last_iteration_b += 1

                self.lazy_switch += 1

                # Re-pick direction and pop again
                self.update_direction_stats(self.decide_direction())
                curr_open, _, _, _ = self.get_lists(self.direction)
                last_iteration_dir = self.last_iteration_f if self.direction == 0 else self.last_iteration_b

                vn = curr_open.pop()
                if vn is None: return None
                done = (vn.generation_iteration == last_iteration_dir)

            else:
                # Case C: Heuristic consistent
                # Stamp the node with the fresh iteration so it is fully valid
                vn.generation_iteration = last_iteration_dir
                done = True

        return vn

    def expand_d(self, vn: Node, direction: int) -> None:
        """
        Expand `vn` in the given direction (0 = forward, 1 = backward).
        Generates neighbors, performs early sensor + collision checks,
        computes heuristics, and pushes valid neighbors onto the
        corresponding open list. The Generation-Collision variant calls
        `check_collision` at neighbor-generation time.

        Heuristics are computed for every free neighbor before any of them
        is inserted into open. Inserting mid-loop lets LowLevelMxbaStar's
        open-list pruning treat a sibling as a wall and falsely return h=inf.
        """
        curr_open, curr_closed, opp_open, opp_closed = self.get_lists(direction)
        target_pos = self.goal_pos if direction == 0 else self.start_pos

        # Pass 1: sense + calc_h for all free neighbors (no open inserts yet).
        candidates = []
        for neighbor in self.get_neighbors_dir(vn, direction):
            if self.is_wall(neighbor.position):
                continue
            target_node = Node(target_pos)
            new_h, new_gap = self.calc_h(neighbor, target_node)
            neighbor.h = new_h
            neighbor.frontier_gap = new_gap
            if direction == 0:
                neighbor.generation_iteration = self.last_iteration_f
            else:
                neighbor.generation_iteration = self.last_iteration_b
            candidates.append(neighbor)

        # Pass 2: prune and insert once every sibling has a stable h.
        for neighbor in candidates:
            if neighbor.g + neighbor.h >= self.UP:
                continue
            existing_in_open = curr_open.get(neighbor.position)
            if existing_in_open and neighbor.g >= existing_in_open.g:
                continue
            if self.assert_no_closed_reopen(curr_closed, neighbor, direction):
                continue
            self.check_collision(neighbor, opp_open, opp_closed)
            self.add_to_open_dir(neighbor, direction)
