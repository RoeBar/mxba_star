from algorithms.MXBAE_Star.MXBAE_CustomTie.MxbaeStar_CustomTie import MxbaeStar_CustomTie
from algorithms.MXBAE_Star.MxbaeStarLE import MxbaeStarLE
from core.data_structures.Node import Node


class MxbaeStar_CustomTieLE(MxbaeStar_CustomTie, MxbaeStarLE):
    """
    MXBAE* CustomTie LE (Late-Evaluation / Sensing Variant of MxbaeStar_CustomTie).

    Resolution order [MxbaeStar_CustomTieLE, MxbaeStar_CustomTie, MxbaeStarLE,
    MxbaeStar, ...]:
      - calc_h / get_next_expansion_node / get_low_level (gap-aware) come from
        MxbaeStar_CustomTie.
      - search / check_collision (LE sensing) come from MxbaeStarLE.
    Only expand_d is overridden here: it is MxbaeStar_CustomTie.expand_d minus
    the is_wall neighbor check (sensing is deferred to expansion time).
    """

    def expand_d(self, vn: Node, direction: int) -> None:
        """
        Expand `vn` in the given direction (0 = forward, 1 = backward).
        Identical to MxbaeStar_CustomTie.expand_d except the is_wall sensing check
        on each neighbor is removed (deferred to expansion time in search()).
        """
        curr_open, curr_closed, opp_open, opp_closed = self.get_lists(direction)
        target_pos = self.goal_pos if direction == 0 else self.start_pos

        for neighbor in self.get_neighbors_dir(vn, direction):
            if self.assert_no_closed_reopen(curr_closed, neighbor, direction):
                continue
            target_node = Node(target_pos)
            new_h, new_gap = self.calc_h(neighbor, target_node)
            neighbor.h = new_h
            neighbor.frontier_gap = new_gap
            #stamp neighbor with open iteration.
            if direction == 0:
                neighbor.generation_iteration = self.last_iteration_f
            else:
                neighbor.generation_iteration = self.last_iteration_b

            #prune neighbors that cannot possibly improve the UP bound
            if neighbor.g + neighbor.h >= self.UP:
                continue

            # if neighbor in open/closed with better g, skip.
            existing_in_open = curr_open.get(neighbor.position)
            if existing_in_open and neighbor.g >= existing_in_open.g:
                continue

            self.check_collision(neighbor, opp_open, opp_closed)
            self.add_to_open_dir(neighbor, direction)
