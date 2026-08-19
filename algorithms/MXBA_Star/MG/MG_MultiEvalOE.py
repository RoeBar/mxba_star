from algorithms.MXBA_Star.MG.MG_MultiEvalLE import MG_MultiEvalLE
from algorithms.MXBA_Star.base.MxbaOEMixin import MxbaOEMixin


class MG_MultiEvalOE(MxbaOEMixin, MG_MultiEvalLE):
    """
    MG_MultiEval OE: MG_MultiEvalLE plus the anisotropic-MRF oracle-path probing
    of MxaOE.

    Resolution order [MG_MultiEvalOE, MxbaOEMixin, MG_MultiEvalLE, MG_MultiEval,
    MxbaMG, MxbaStarLE, MxbaStar, ...]:
      - get_next_expansion_node / is_wall / _apply_pop_calc_h come from
        MxbaOEMixin (MRF bookkeeping + probing around the multi-eval selector).
      - expand_d (LE, gap-aware) comes from MG_MultiEvalLE.
      - calc_h (oracle + Manhattan frontier gap) comes from MxbaMG.
      - search / check_collision (LE sensing) come from MxbaStarLE.
    """
