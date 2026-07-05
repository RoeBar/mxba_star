from algorithms.MXBAE_Star.MXBAE_CustomTie.MxbaeStar_CustomTieLE import MxbaeStar_CustomTieLE
from core.data_structures.Node import Node


class TD_MultiEvalLE(MxbaeStar_CustomTieLE):
    """
    TD_MultiEvalLE: Late-Evaluation variant of TD_MultiEval.

    Resolution order [TD_MultiEvalLE, MxbaeStar_CustomTieLE, MxbaeStar_CustomTie,
    MxbaeStarLE, MxbaeStar, ...]:
      - expand_d / search / check_collision (LE sensing) come from
        MxbaeStar_CustomTieLE.
      - calc_h / get_low_level (gap-aware) come from MxbaeStar_CustomTie.
    Only get_next_expansion_node is overridden here: brute-force multi-evaluation
    at the minimum-f tier with winner key (f, frontier_gap, h).
    Skips pruned candidates when picking the batch winner.
    """

    def get_next_expansion_node(self) -> Node | None:
        return self.get_next_expansion_node_multi_eval()
