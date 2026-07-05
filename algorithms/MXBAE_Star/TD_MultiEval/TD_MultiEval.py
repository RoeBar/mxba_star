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
    Skips pruned candidates when picking the batch winner.
    """

    def get_next_expansion_node(self) -> Node | None:
        return self.get_next_expansion_node_multi_eval()
