import math
from typing import List, Optional, Tuple

from algorithms.MXBAE_Star.MxbaeStar import MxbaeStar
from core.data_structures.Node import Node


def _min_l1_to_nodes(v1: Node, opp_nodes: List[Node]) -> Optional[int]:
    """Minimum L1 distance from ``v1`` to any node in ``opp_nodes`` (empty → ``None``)."""
    if not opp_nodes:
        return None
    p0 = v1.position
    return min(
        sum(abs(a - b) for a, b in zip(p0, n.position))
        for n in opp_nodes
    )


class MXBAE_Est(MxbaeStar):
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
            h_val = self.base_h_func_min_max(v1.position, v2.position)[0]
        else:
            curr_open, _, _, _ = self.get_lists(self.direction)
            next_best_node = curr_open.peek()
            pruning_bound = next_best_node.f if next_best_node is not None else math.inf

            oracle = self.get_low_level()
            path_len, path = oracle.search(v1, v2, v1.g, pruning_bound)

            self.local_generated += oracle.nodes_generated
            self.local_expanded += oracle.nodes_expanded
            self.local_walls += len(oracle.wall_list)

            if len(path) >= 2:
                self.latest_oracle_path = path
            elif path_len == math.inf:
                self.latest_oracle_path = []

            if path_len < 0:
                path_len = path_len * -1
            h_val = path_len

        _, _, opp_open, _ = self.get_lists(self.direction)
        if self.opposing_gap_use_full_open:
            opp_gap_nodes = opp_open.get_all_nodes()
        else:
            opp_gap_nodes = opp_open.get_min_f_nodes()

        if not opp_gap_nodes:
            return h_val, None

        if len(self.wall_list) == 0:
            min_exact_gap = _min_l1_to_nodes(v1, opp_gap_nodes)
            return h_val, min_exact_gap

        min_exact_gap = math.inf
        for target in opp_gap_nodes:
            if target.position == v1.position:
                cand = 0.0
            else:
                gap_oracle = self.get_low_level()
                cand, _ = gap_oracle.search_point_to_point(v1, target, v1.g)
                self.local_generated += gap_oracle.nodes_generated
                self.local_expanded += gap_oracle.nodes_expanded
                self.local_walls += len(gap_oracle.wall_list)

            if cand < math.inf and cand < min_exact_gap:
                min_exact_gap = cand

        if min_exact_gap == math.inf:
            return h_val, None
        return h_val, int(min_exact_gap)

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
                vn.h = math.inf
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
                vn.h = new_h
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
        """
        curr_open, curr_closed, opp_open, opp_closed = self.get_lists(direction)
        target_pos = self.goal_pos if direction == 0 else self.start_pos

        for neighbor in self.get_neighbors_dir(vn, direction):
            if self.is_wall(neighbor.position):
                continue
            if neighbor.position in curr_closed:
                continue
            target_node = Node(target_pos)
            neighbor_h, m_gap = self.calc_h(neighbor, target_node)
            neighbor.h = neighbor_h
            neighbor.frontier_gap = m_gap
            if direction == 0:
                neighbor.generation_iteration = self.last_iteration_f
            else:
                neighbor.generation_iteration = self.last_iteration_b

            if neighbor.g + neighbor.h >= self.UP:
                continue

            existing_in_open = curr_open.get(neighbor.position)
            if existing_in_open and neighbor.g >= existing_in_open.g:
                continue
            existing_in_closed = curr_closed.get(neighbor.position)
            if existing_in_closed and neighbor.g >= existing_in_closed.g:
                continue

            self.check_collision(neighbor, opp_open, opp_closed)
            self.add_to_open_dir(neighbor, direction)


class MXBAE_EstFullOpen(MXBAE_Est):
    def __init__(self, grid, start_pos, goal_pos, dimensions: Tuple = None):
        super().__init__(grid, start_pos, goal_pos, dimensions, opposing_gap_use_full_open=True)
