from algorithms.MXBAE_Star.MXBAE_TD.MxbaeStar_TD import MxbaeStar_TD
from core.data_structures.Node import Node


class TD_MultiEval(MxbaeStar_TD):
    """
    TD_MultiEval: MxbaeStar_TD with brute-force multi-evaluation at the
    minimum-f tier.

    Inherits cached calc_h, gap-aware LowLevelMxbaeStar_TD, and expand_d
    from MxbaeStar_TD unchanged. Only get_next_expansion_node differs:
    instead of popping a single best node with lazy re-verification, it pops ALL
    nodes sharing the current minimum f-value, recomputes calc_h for each, selects
    the winner by key (f, frontier_gap, h), and pushes the losers back into OPEN.
    Skips pruned candidates when picking the batch winner.
    """

    def get_next_expansion_node(self) -> Node | None:
        return self.get_next_expansion_node_multi_eval()
