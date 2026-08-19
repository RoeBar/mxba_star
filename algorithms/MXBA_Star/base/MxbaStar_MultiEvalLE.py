from algorithms.MXBA_Star.base.MxbaStarLE import MxbaStarLE
from core.data_structures.Node import Node


class MxbaStar_MultiEvalLE(MxbaStarLE):
    """
    MxbaStar_MultiEvalLE: Late-Evaluation variant of MxbaStar_MultiEval.

    Resolution order [MxbaStar_MultiEvalLE, MxbaStarLE, MxbaStar, ...]:
      - expand_d / search / check_collision (LE sensing) come from MxbaStarLE.
      - calc_h comes from MxbaStar.
    Only get_next_expansion_node is overridden here: brute-force multi-evaluation
    at the minimum-f tier with winner key (f, frontier_gap, h). Skips pruned
    candidates when picking the batch winner.
    """

    def get_next_expansion_node(self) -> Node | None:
        return self.get_next_expansion_node_multi_eval()
