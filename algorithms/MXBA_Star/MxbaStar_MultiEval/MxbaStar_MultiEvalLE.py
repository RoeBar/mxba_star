from algorithms.MXBAE_Star.MxbaeStarLE import MxbaeStarLE
from core.data_structures.Node import Node


class MxbaeStar_MultiEvalLE(MxbaeStarLE):
    """
    MxbaeStar_MultiEvalLE: Late-Evaluation variant of MxbaeStar_MultiEval.

    Resolution order [MxbaeStar_MultiEvalLE, MxbaeStarLE, MxbaeStar, ...]:
      - expand_d / search / check_collision (LE sensing) come from MxbaeStarLE.
      - calc_h comes from MxbaeStar.
    Only get_next_expansion_node is overridden here: brute-force multi-evaluation
    at the minimum-f tier with winner key (f, frontier_gap, h). Skips pruned
    candidates when picking the batch winner.
    """

    def get_next_expansion_node(self) -> Node | None:
        return self.get_next_expansion_node_multi_eval()
