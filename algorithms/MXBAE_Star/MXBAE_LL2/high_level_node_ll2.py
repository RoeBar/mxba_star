from typing import Tuple

from core.data_structures.Node import Node


class HighLevelNodeLL2(Node):
    """
    LL2 high-level comparator:
    primary f, tie-break by minimum frontier_gap, then h.
    """

    def __init__(self, position: Tuple[int, ...], parent: "HighLevelNodeLL2" = None, generation_iteration: int = 0):
        super().__init__(position, parent, generation_iteration)

    def __lt__(self, other: "HighLevelNodeLL2"):
        if self.f != other.f:
            return self.f < other.f

        if self.h != other.h:
            return self.h < other.h

        self_gap = self.frontier_gap if self.frontier_gap is not None else float("inf")
        other_gap = other.frontier_gap if other.frontier_gap is not None else float("inf")
        if self_gap != other_gap:
            return self_gap < other_gap

        if self.md is not None and other.md is not None and self.md[2] != other.md[2]:
            return self.md[2] < other.md[2]

        return self.position < other.position
