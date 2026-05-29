from typing import Dict, List, Optional, Tuple
import copy

from algorithms.MXBAE_Star.MXBAE_LL2.low_level_node_ll2 import LowLevelNodeLL2
from core.data_structures.my_heap import MinHeap


class OpenListLL2:
    def __init__(self, name: str = "Open_List_LL2"):
        self.name = name
        self._heap = MinHeap()
        self._hash: Dict[Tuple[int, ...], LowLevelNodeLL2] = {}

    def __len__(self) -> int:
        return len(self._hash)

    def is_open(self, vn: LowLevelNodeLL2) -> bool:
        return vn.position in self._hash

    def is_empty(self) -> bool:
        return len(self._hash) == 0

    def push(self, vn: LowLevelNodeLL2) -> None:
        self._hash[vn.position] = vn
        self._heap.insert(vn)

    def pop(self) -> Optional[LowLevelNodeLL2]:
        if self._heap.size == 0:
            return None

        vn = self._heap.remove()
        while vn.position not in self._hash or vn.g > self._hash[vn.position].g:
            if self.is_empty() or self._heap.size == 0:
                return None
            vn = self._heap.remove()

        if vn.position in self._hash and vn.g == self._hash[vn.position].g:
            del self._hash[vn.position]

        return vn

    def peek(self) -> Optional[LowLevelNodeLL2]:
        while self._heap.size > 0:
            vn = self._heap.heap[0]
            if vn.position in self._hash and self._hash[vn.position] == vn:
                return vn
            self._heap.remove()
        return None

    def get(self, position: Tuple[int, ...]) -> Optional[LowLevelNodeLL2]:
        return self._hash.get(position)

    def get_all_nodes(self) -> List[LowLevelNodeLL2]:
        if self.is_empty():
            return []
        return [copy.copy(node) for node in self._hash.values()]
