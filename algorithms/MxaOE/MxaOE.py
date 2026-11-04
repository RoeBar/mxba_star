from algorithms.MXA_Star.MxaStarLE import MxaStarLE
from algorithms.MxaOE.MxaOEMixin import MxaOEMixin


class MxaOE(MxaOEMixin, MxaStarLE):
    """MXA* LE + oracle evaluation (MRF probing along the oracle path)."""
