from typing import Tuple


class LowLevelNodeLL2:
    def __init__(self, position: Tuple[int, ...], parent: "LowLevelNodeLL2" = None):
        self.position: Tuple[int, ...] = position
        self.parent: "LowLevelNodeLL2" = parent
        self.f: float = None
        self.g: float = None
        self.h: float = None
        self.md = None

    def __lt__(self, other: "LowLevelNodeLL2") -> bool:
        if self.f != other.f:
            return self.f < other.f

        # LL2 requirement: for equal f, prefer max(h)
        if self.h != other.h:
            return self.h > other.h

        if self.md is not None and other.md is not None and self.md[2] != other.md[2]:
            return self.md[2] < other.md[2]

        return self.position < other.position
