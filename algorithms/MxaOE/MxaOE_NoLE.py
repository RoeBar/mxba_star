from algorithms.MXA_Star.MxaStar import MxaStar
from algorithms.MxaOE.MxaOEMixin import MxaOEMixin


class MxaOE_NoLE(MxaOEMixin, MxaStar):
    """MXA* with eager sensing + oracle evaluation. No lazy evaluation."""

    SENSE_POPPED_NODE = False
