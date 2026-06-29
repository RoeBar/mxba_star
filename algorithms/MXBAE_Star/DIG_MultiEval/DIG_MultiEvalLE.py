from algorithms.MXBAE_Star.DIG_MultiEval.DIG_MultiEval import DIG_MultiEval
from algorithms.MXBAE_Star.MxbaeStarLE import MxbaeStarLE
from core.data_structures.Node import Node


class DIG_MultiEvalLE(DIG_MultiEval, MxbaeStarLE):
    """
    DIG_MultiEval LE (Late-Evaluation / Sensing variant of DIG_MultiEval).

    Resolution order [DIG_MultiEvalLE, DIG_MultiEval, MxbaeDIG, MxbaeStarLE, MxbaeStar, ...]:
      - calc_h / get_next_expansion_node come from DIG_MultiEval / MxbaeDIG.
      - search / check_collision (LE sensing) come from MxbaeStarLE.
    Only expand_d is overridden here: it is MxbaeDIG.expand_d minus the is_wall
    neighbor check (sensing is deferred to expansion time).
    """

    def expand_d(self, vn: Node, direction: int) -> None:
        """
        Expand `vn` in the given direction (0 = forward, 1 = backward).
        Identical to MxbaeDIG.expand_d except the is_wall sensing check on each
        neighbor is removed (deferred to expansion time in search()).
        """
        curr_open, curr_closed, opp_open, opp_closed = self.get_lists(direction)
        target_pos = self.goal_pos if direction == 0 else self.start_pos

        for neighbor in self.get_neighbors_dir(vn, direction):
            if self.assert_no_closed_reopen(curr_closed, neighbor, direction):
                continue
            target_node = Node(target_pos)
            neighbor_h, d_gap = self.calc_h(neighbor, target_node)
            self._assign_h(neighbor, neighbor_h, reason="neighbor_gen")
            neighbor.frontier_gap = d_gap
            if direction == 0:
                neighbor.generation_iteration = self.last_iteration_f
            else:
                neighbor.generation_iteration = self.last_iteration_b

            if neighbor.g + neighbor.h >= self.UP:
                continue

            existing_in_open = curr_open.get(neighbor.position)
            if existing_in_open and neighbor.g >= existing_in_open.g:
                continue

            self.check_collision(neighbor, opp_open, opp_closed)
            self.add_to_open_dir(neighbor, direction)
