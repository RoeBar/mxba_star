from algorithms.MXBA_Star.TD.TD_MultiEvalLE import TD_MultiEvalLE
from algorithms.MXBA_Star.base.MxbaOEMixin import MxbaOEMixin


class TD_MultiEvalOE(MxbaOEMixin, TD_MultiEvalLE):
    """
    TD_MultiEval OE: TD_MultiEvalLE plus the anisotropic-MRF oracle-path probing
    of MxaOE.

    Resolution order [TD_MultiEvalOE, MxbaOEMixin, TD_MultiEvalLE,
    MxbaStar_TDLE, MxbaStar_TD, MxbaStarLE, MxbaStar, ...]:
      - get_next_expansion_node / is_wall / _apply_pop_calc_h come from
        MxbaOEMixin (MRF bookkeeping + probing around the multi-eval selector).
      - expand_d (LE, gap-aware) comes from MxbaStar_TDLE.
      - calc_h / get_low_level (gap-aware oracle) come from MxbaStar_TD.
      - search / check_collision (LE sensing) come from MxbaStarLE.
    """
