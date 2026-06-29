import math

from algorithms.MXBAE_Star.MXBAE_CustomTie.MxbaeStar_CustomTie import MxbaeStar_CustomTie
from core.data_structures.Node import Node


class TD_MultiEval(MxbaeStar_CustomTie):
    """
    TD_MultiEval: MxbaeStar_CustomTie with brute-force multi-evaluation at the
    minimum-f tier.

    Inherits cached calc_h, gap-aware LowLevelMxbaeStar_CustomTie, and expand_d
    from MxbaeStar_CustomTie unchanged. Only get_next_expansion_node differs:
    instead of popping a single best node with lazy re-verification, it pops ALL
    nodes sharing the current minimum f-value, recomputes calc_h for each, selects
    the winner by key (f, frontier_gap, h), and pushes the losers back into OPEN.
    """

    def get_next_expansion_node(self) -> Node | None:
        """
        Brute-force multi-evaluation node selection.

        Picks a direction, pops ALL nodes sharing the current minimum f-value,
        recomputes each candidate's heuristic and frontier_gap, selects the
        winner by (f, frontier_gap, h), and pushes the losing candidates back
        into OPEN with their freshly updated values.
        """

        self.update_direction_stats(self.decide_direction())

        curr_open, _, _, _ = self.get_lists(self.direction)
        if curr_open.is_empty():
            return None

        min_f = curr_open.peek().f
        candidates = []
        while not curr_open.is_empty() and curr_open.peek().f == min_f:
            candidates.append(curr_open.pop())

        if not candidates:
            return None

        target_node = Node(self.goal_pos) if self.direction == 0 else Node(self.start_pos)
        for c in candidates:
            new_h, new_gap = self.calc_h(c, target_node)
            c.h = new_h
            c.f = c.g + new_h
            c.frontier_gap = new_gap

        def _key(n: Node):
            gap = n.frontier_gap if n.frontier_gap is not None else math.inf
            return (n.f, gap, n.h)

        winner = min(candidates, key=_key)

        for loser in candidates:
            if loser is not winner:
                self.add_to_open_dir(loser, self.direction)

        return winner
