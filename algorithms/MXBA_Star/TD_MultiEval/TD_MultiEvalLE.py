from algorithms.MXBAE_Star.MXBAE_TD.MxbaeStar_TDLE import MxbaeStar_TDLE
from core.data_structures.Node import Node


class TD_MultiEvalLE(MxbaeStar_TDLE):
    """
    TD_MultiEvalLE: Late-Evaluation variant of TD_MultiEval.

    Resolution order [TD_MultiEvalLE, MxbaeStar_TDLE, MxbaeStar_TD,
    MxbaeStarLE, MxbaeStar, ...]:
      - expand_d / search / check_collision (LE sensing) come from
        MxbaeStar_TDLE.
      - calc_h / get_low_level (gap-aware) come from MxbaeStar_TD.
    Only get_next_expansion_node is overridden here: brute-force multi-evaluation
    at the minimum-f tier with winner key (f, frontier_gap, h).
    Skips pruned candidates when picking the batch winner.
    """

    def get_next_expansion_node(self) -> Node | None:
        return self.get_next_expansion_node_multi_eval()
