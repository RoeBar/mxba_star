import math
from typing import Optional, Tuple

from algorithms.MXBA_Star.MG.manhattan_gap import get_min_manhattan_gap
from algorithms.MXBA_Star.base.MxbaStar import MxbaStar
from core.debug.admissibility_verifier import AdmissibilityVerifier
from core.data_structures.Node import Node


class MxbaMG(MxbaStar):
    def __init__(
        self,
        grid,
        start_pos,
        goal_pos,
        dimensions: Tuple = None,
        opposing_gap_use_full_open: bool = False,
    ):
        super().__init__(grid, start_pos, goal_pos, dimensions)
        self.opposing_gap_use_full_open = opposing_gap_use_full_open

    def calc_h(self, v1: Node, v2: Node) -> Tuple[float, Optional[int]]:
        if len(self.wall_list) == 0:
            self._watch_calc_context(v1, source="manhattan")
            h_val = self.base_h_func_min_max(v1.position, v2.position)[0]
        else:
            if self.direction == 0:
                target_pos, cache = self.goal_pos, self.cache_f
            else:
                target_pos, cache = self.start_pos, self.cache_b

            # Cache lookup disabled via `False and`: always run the oracle (the store is kept for _is_pruned_h).
            if False and v1.position in cache and \
                    cache[v1.position][0] == len(self.wall_list) and \
                    cache[v1.position][1] > 0 and \
                    cache[v1.position][1] != math.inf:
                h_val = cache[v1.position][1]
            else:
                curr_open, _, _, _ = self.get_lists(self.direction)
                next_best_node = curr_open.peek()
                pruning_bound = next_best_node.f if next_best_node is not None else math.inf

                oracle = self.get_low_level()
                path_len, path = oracle.search(v1, v2, v1.g, pruning_bound)
                self._watch_calc_context(v1, source="oracle", oracle=oracle, oracle_result=path_len)

                self.local_generated += oracle.nodes_generated
                self.local_expanded += oracle.nodes_expanded
                self.local_walls += len(oracle.wall_list)

                cache[v1.position] = (len(self.wall_list), path_len)
                if len(path) >= 2:
                    self.latest_oracle_path = path
                elif path_len == math.inf:
                    self.latest_oracle_path = []

                if path_len < 0:
                    path_len = path_len * -1
                h_val = path_len

                AdmissibilityVerifier.verify(
                    position=v1.position,
                    reported_h=h_val,
                    target_pos=v2.position,
                    direction=self.direction,
                    wall_count=len(self.wall_list),
                    source="oracle",
                    oracle=oracle,
                )

        _, _, opp_open, _ = self.get_lists(self.direction)
        if self.opposing_gap_use_full_open:
            opp_gap_nodes = opp_open.get_all_nodes()
        else:
            opp_gap_nodes = opp_open.get_min_f_nodes()
        manhattan_gap = get_min_manhattan_gap(v1, opp_gap_nodes)
        return h_val, manhattan_gap

    def get_next_expansion_node(self) -> Node | None:
        """
        Picks direction, pops the best node, and verifies its heuristic.
        If the heuristic increases, it updates the node, pushes it back,
        and restarts the selection process.
        """
        self.update_direction_stats(self.decide_direction())

        curr_open, _, _, _ = self.get_lists(self.direction)
        vn: Node = curr_open.pop()

        if vn is None:
            return None

        last_iteration_dir = self.last_iteration_f if self.direction == 0 else self.last_iteration_b
        done = (vn.generation_iteration == last_iteration_dir)

        while not done:
            curr_h = vn.h

            target_node = Node(self.goal_pos) if self.direction == 0 else Node(self.start_pos)
            new_h, m_gap = self.calc_h(vn, target_node)

            if new_h == math.inf:
                self._assign_h(vn, math.inf, reason="lazy_reeval")
                vn.frontier_gap = m_gap
                vn.f = math.inf
                self.generated_before.add(vn.position)
                self.add_to_open_dir(vn, self.direction)

                if self.direction == 0:
                    self.last_iteration_f += 1
                else:
                    self.last_iteration_b += 1

                self.lazy_switch += 1

                self.update_direction_stats(self.decide_direction())
                curr_open, _, _, _ = self.get_lists(self.direction)
                last_iteration_dir = self.last_iteration_f if self.direction == 0 else self.last_iteration_b

                vn = curr_open.pop()
                if vn is None:
                    return None
                done = (vn.generation_iteration == last_iteration_dir)

            elif curr_h < new_h:
                self._assign_h(vn, new_h, reason="lazy_reeval")
                vn.frontier_gap = m_gap
                vn.f = vn.g + vn.h
                self.add_to_open_dir(vn, self.direction)

                if self.direction == 0:
                    self.last_iteration_f += 1
                else:
                    self.last_iteration_b += 1

                self.lazy_switch += 1

                self.update_direction_stats(self.decide_direction())
                curr_open, _, _, _ = self.get_lists(self.direction)
                last_iteration_dir = self.last_iteration_f if self.direction == 0 else self.last_iteration_b

                vn = curr_open.pop()
                if vn is None:
                    return None
                done = (vn.generation_iteration == last_iteration_dir)

            else:
                vn.frontier_gap = m_gap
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
            neighbor_h, m_gap = self.calc_h(neighbor, target_node)
            self._assign_h(neighbor, neighbor_h, reason="neighbor_gen")
            neighbor.frontier_gap = m_gap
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

class MxbaMGFullOpen(MxbaMG):
    def __init__(self, grid, start_pos, goal_pos, dimensions: Tuple = None):
        super().__init__(grid, start_pos, goal_pos, dimensions, opposing_gap_use_full_open=True)
