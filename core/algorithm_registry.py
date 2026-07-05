from typing import List, Tuple, Type

from algorithms.AStar import AStar
from algorithms.MXA_Star.MxaStar import MxaStar
from algorithms.MXA_Star.MxaStarLE import MxaStarLE
from algorithms.MXBAE_Star.MxbaeStar import MxbaeStar
from algorithms.MXBAE_Star.MxbaeStarLE import MxbaeStarLE
from algorithms.MXBAE_Star.MXBAE_CustomTie.MxbaeStar_CustomTie import MxbaeStar_CustomTie
from algorithms.MXBAE_Star.MXBAE_CustomTie.MxbaeStar_CustomTieLE import MxbaeStar_CustomTieLE
from algorithms.MXBAE_Star.MXBAE_MG.MxbaeMG import MxbaeMG, MxbaeMGFullOpen
from algorithms.MXBAE_Star.MXBAE_MG.MxbaeMGLE import MxbaeMGLE, MxbaeMGFullOpenLE
from algorithms.MXBAE_Star.MG_MultiEval.MG_MultiEval import MG_MultiEval
from algorithms.MXBAE_Star.MG_MultiEval.MG_MultiEvalLE import MG_MultiEvalLE
from algorithms.MXBAE_Star.MXBAE_DIG.MxbaeDIG import MxbaeDIG
from algorithms.MXBAE_Star.MXBAE_DIG.MxbaeDIGLE import MxbaeDIGLE
from algorithms.MXBAE_Star.DIG_MultiEval.DIG_MultiEval import DIG_MultiEval
from algorithms.MXBAE_Star.DIG_MultiEval.DIG_MultiEvalLE import DIG_MultiEvalLE
from algorithms.MXBAE_Star.TD_MultiEval.TD_MultiEval import TD_MultiEval
from algorithms.MXBAE_Star.TD_MultiEval.TD_MultiEvalLE import TD_MultiEvalLE

ALGORITHM_REGISTRY: List[Tuple[str, Type]] = [
    ("AStar", AStar),
    ("MxaStar", MxaStar),
    ("MxaStarLE", MxaStarLE),
    ("MxbaeStar", MxbaeStar),
    ("MxbaeStarLE", MxbaeStarLE),
    ("MxbaeStar_CustomTie", MxbaeStar_CustomTie),
    ("MxbaeStar_CustomTieLE", MxbaeStar_CustomTieLE),
    ("MxbaeMG", MxbaeMG),
    ("MxbaeMGFullOpen", MxbaeMGFullOpen),
    ("MxbaeMGLE", MxbaeMGLE),
    ("MxbaeMGFullOpenLE", MxbaeMGFullOpenLE),
    ("MG_MultiEval", MG_MultiEval),
    ("MG_MultiEvalLE", MG_MultiEvalLE),
    ("MxbaeDIG", MxbaeDIG),
    ("MxbaeDIGLE", MxbaeDIGLE),
    ("DIG_MultiEval", DIG_MultiEval),
    ("DIG_MultiEvalLE", DIG_MultiEvalLE),
    ("TD_MultiEval", TD_MultiEval),
    ("TD_MultiEvalLE", TD_MultiEvalLE),
]
