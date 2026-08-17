from algorithms.MXBA_Star.MXBA_TD.MxbaStar_TDLE import MxbaStar_TDLE
from core.data_structures.Node import Node


class TD_MultiEvalLE(MxbaStar_TDLE):
    """
    TD_MultiEvalLE: Late-Evaluation variant of TD_MultiEval.

    Resolution order [TD_MultiEvalLE, MxbaStar_TDLE, MxbaStar_TD,
    MxbaStarLE, MxbaStar, ...]:
      - expand_d / search / check_collision (LE sensing) come from
        MxbaStar_TDLE.
      - calc_h / get_low_level (gap-aware) come from MxbaStar_TD.
    Only get_next_expansion_node is overridden here: brute-force multi-evaluation
    at the minimum-f tier with winner key (f, frontier_gap, h).
    Skips pruned candidates when picking the batch winner.
    """

    def get_next_expansion_node(self) -> Node | None:
        return self.get_next_expansion_node_multi_eval()
