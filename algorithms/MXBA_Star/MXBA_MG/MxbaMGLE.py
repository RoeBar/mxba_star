from typing import Tuple
from algorithms.MXBAE_Star.MXBAE_MG.MxbaeMG import MxbaeMG
from algorithms.MXBAE_Star.MxbaeStarLE import MxbaeStarLE
from core.data_structures.Node import Node


class MxbaeMGLE(MxbaeMG, MxbaeStarLE):
    """
    MXBAE* MG LE (Late-Evaluation / Sensing Variant of MxbaeMG).

    Resolution order [MxbaeMGLE, MxbaeMG, MxbaeStarLE, MxbaeStar, ...]:
      - calc_h / get_next_expansion_node (gap-aware) come from MxbaeMG.
      - search / check_collision (LE sensing) come from MxbaeStarLE.
    Only expand_d is overridden here: it is MxbaeMG.expand_d minus the is_wall
    neighbor check (sensing is deferred to expansion time).
    """

    def expand_d(self, vn: Node, direction: int) -> None:
        """
        Expand `vn` in the given direction (0 = forward, 1 = backward).
        Identical to MxbaeMG.expand_d except the is_wall sensing check on each
        neighbor is removed (deferred to expansion time in search()).

        Heuristics are computed for every candidate neighbor before any of them
        is inserted into open. Inserting mid-loop lets LowLevelMxbaeStar's
        open-list pruning treat a sibling as a wall and falsely return h=inf.
        """
        curr_open, curr_closed, opp_open, opp_closed = self.get_lists(direction)
        target_pos = self.goal_pos if direction == 0 else self.start_pos

        # Pass 1: calc_h for all non-closed neighbors (no open inserts yet).
        candidates = []
        for neighbor in self.get_neighbors_dir(vn, direction):
            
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


class MxbaeMGFullOpenLE(MxbaeMGLE):
    def __init__(self, grid, start_pos, goal_pos, dimensions: Tuple = None):
        super().__init__(grid, start_pos, goal_pos, dimensions, opposing_gap_use_full_open=True)
