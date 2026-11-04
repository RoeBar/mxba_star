from typing import Dict, List, Tuple, Type

from algorithms.AStar import AStar
from algorithms.MXA_Star.MxaStar import MxaStar
from algorithms.MXA_Star.MxaStarLE import MxaStarLE
from algorithms.MxaOE.MxaOE import MxaOE
from algorithms.MxaOE.MxaOE_NoLE import MxaOE_NoLE
from algorithms.MXBA_Star.base.MxbaStar import MxbaStar
from algorithms.MXBA_Star.base.MxbaStarLE import MxbaStarLE
from algorithms.MXBA_Star.base.MxbaStar_MultiEval import MxbaStar_MultiEval
from algorithms.MXBA_Star.base.MxbaStar_MultiEvalLE import MxbaStar_MultiEvalLE
from algorithms.MXBA_Star.TD.MxbaStar_TD import MxbaStar_TD
from algorithms.MXBA_Star.TD.MxbaStar_TDLE import MxbaStar_TDLE
from algorithms.MXBA_Star.MG.MxbaMG import MxbaMG, MxbaMGFullOpen
from algorithms.MXBA_Star.MG.MxbaMGLE import MxbaMGLE, MxbaMGFullOpenLE
from algorithms.MXBA_Star.MG.MG_MultiEval import MG_MultiEval
from algorithms.MXBA_Star.MG.MG_MultiEvalLE import MG_MultiEvalLE
from algorithms.MXBA_Star.MG.MG_MultiEvalOE import MG_MultiEvalOE
from algorithms.MXBA_Star.DIG.MxbaDIG import MxbaDIG
from algorithms.MXBA_Star.DIG.MxbaDIGLE import MxbaDIGLE
from algorithms.MXBA_Star.DIG.DIG_MultiEval import DIG_MultiEval
from algorithms.MXBA_Star.DIG.DIG_MultiEvalLE import DIG_MultiEvalLE
from algorithms.MXBA_Star.TD.TD_MultiEval import TD_MultiEval
from algorithms.MXBA_Star.TD.TD_MultiEvalLE import TD_MultiEvalLE
from algorithms.MXBA_Star.TD.TD_MultiEvalOE import TD_MultiEvalOE

ALGORITHM_REGISTRY: List[Tuple[str, Type]] = [
    ("AStar", AStar),
    ("MxaStar", MxaStar),
    ("MxaStarLE", MxaStarLE),
    ("MxaOE", MxaOE),
    ("MxaOE_NoLE", MxaOE_NoLE),
    ("MxbaStar", MxbaStar),
    ("MxbaStarLE", MxbaStarLE),
    ("MxbaStar_MultiEval", MxbaStar_MultiEval),
    ("MxbaStar_MultiEvalLE", MxbaStar_MultiEvalLE),
    ("MxbaStar_TD", MxbaStar_TD),
    ("MxbaStar_TDLE", MxbaStar_TDLE),
    ("MxbaMG", MxbaMG),
    ("MxbaMGFullOpen", MxbaMGFullOpen),
    ("MxbaMGLE", MxbaMGLE),
    ("MxbaMGFullOpenLE", MxbaMGFullOpenLE),
    ("MG_MultiEval", MG_MultiEval),
    ("MG_MultiEvalLE", MG_MultiEvalLE),
    ("MG_MultiEvalOE", MG_MultiEvalOE),
    ("MxbaDIG", MxbaDIG),
    ("MxbaDIGLE", MxbaDIGLE),
    ("DIG_MultiEval", DIG_MultiEval),
    ("DIG_MultiEvalLE", DIG_MultiEvalLE),
    ("TD_MultiEval", TD_MultiEval),
    ("TD_MultiEvalLE", TD_MultiEvalLE),
    ("TD_MultiEvalOE", TD_MultiEvalOE),
]

# Name -> class lookup for CLI flags such as --algorithms.
ALGORITHM_MAP: Dict[str, Type] = dict(ALGORITHM_REGISTRY)
