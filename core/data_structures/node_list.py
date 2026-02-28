import heapq
from typing import Optional, Dict, Tuple
from core.data_structures.Node import Node


class NodeList:
    """
    A wrapper data structure that combines a MinHeap (for fast ordering)
    and a Hash Map (for O(1) lookups and accurate sizing). 
    Implements Lazy Deletion to allow duplicate pushes and discard stale versions.
    """

    def __init__(self, name: str = "List"):
        self.name = name
        self._heap = []

        # The Source of Truth: Maps position -> Node
        self._lookup: Dict[Tuple[int, int], Node] = {}

    def __len__(self) -> int:
        """Returns the number of UNIQUE nodes in the list."""
        return len(self._lookup)

    def is_empty(self) -> bool:
        return len(self._lookup) == 0

    def push(self, node: Node) -> None:
        """
        Adds a node to the list. Updates the lookup dictionary to the latest
        version and pushes it onto the heap.
        """
        self._lookup[node.position] = node
        heapq.heappush(self._heap, node)

    def pop(self) -> Optional[Node]:
        """
        Removes and returns the node with the lowest F-score.
        Automatically discards 'ghosts' (stale nodes in the heap).
        """
        while self._heap:
            node = heapq.heappop(self._heap)

            # Check if this is the most up-to-date version of the node
            if node.position in self._lookup and self._lookup[node.position] == node:
                del self._lookup[node.position]
                return node

        return None

    def peek(self) -> Optional[Node]:
        """
        Returns the node with the lowest F-score WITHOUT removing it.
        Cleans up ghosts at the top of the heap if necessary.
        """
        while self._heap:
            node = self._heap[0]

            if node.position in self._lookup and self._lookup[node.position] == node:
                return node

            # If it's a ghost, pop it and keep looking
            heapq.heappop(self._heap)

        return None

    def get(self, position: Tuple[int, int]) -> Optional[Node]:
        """Returns the Node object if it exists, O(1)."""
        return self._lookup.get(position)