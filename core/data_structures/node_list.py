from typing import Optional, Dict, Tuple
from core.data_structures.my_heap import MinHeap
from core.data_structures.Node import Node


class NodeList:
    """
    A wrapper data structure that combines your original MinHeap (for ordering)
    and a Hash Map (for O(1) lookups and accurate sizing).
    """

    def __init__(self, name: str = "List"):
        self.name = name
        # The underlying heap from my_heap.py (UNTOUCHED)
        self._heap = MinHeap()

        # The Source of Truth: Maps position -> Node
        # Only holds the most up-to-date version of a node.
        self._lookup: Dict[Tuple[int, int], Node] = {}

    def __len__(self) -> int:
        """
        Returns the number of UNIQUE nodes in the list.
        Ignores duplicates that might still exist in the heap.
        """
        return len(self._lookup)

    def is_empty(self) -> bool:
        return len(self._lookup) == 0

    def push(self, node: Node) -> None:
        """
        Adds a node to the list.
        """
        # 1. Always update the lookup table with the newest version
        self._lookup[node.position] = node

        # 2. Push to heap (might create a duplicate in the heap, which is fine)
        self._heap.insert(node)

    def pop(self) -> Optional[Node]:
        """
        Removes and returns the node with the lowest F-score.
        Handles 'Lazy Deletion' automatically: skips nodes that are no longer in the lookup
        or have been superseded by a newer version.
        """
        while self._heap.size > 0:
            # Get the best node from the heap
            node = self._heap.remove()

            # CHECK: Is this node the valid, up-to-date version?
            if node.position in self._lookup and self._lookup[node.position] == node:
                # Yes, it matches the dictionary. Remove from dict and return.
                del self._lookup[node.position]
                return node

            # If we are here, it means 'node' is a "ghost" (stale duplicate).
            # We ignore it and loop again to get the next one.
            continue

        return None
        # vn = self._heap.remove()
        # while vn.position not in self._lookup or vn.g>  self._lookup[vn.position].g:
        #     if self._heap.size == 0:
        #         return None
        #     if vn.position in self._lookup and vn.g == self._lookup[vn.position].g:
        #         del self._lookup[vn.position]
        #     vn = self._heap.remove()
        # if vn.position in self._lookup and vn.g == self._lookup[vn.position].g:
        #     del self._lookup[vn.position]
        # return vn
    def peek(self) -> Optional[Node]:
        """
        Returns the node with the lowest F-score WITHOUT removing it from the lookup.
        Crucial: It MUST perform cleanup of 'ghosts' at the top of the heap.
        """
        while self._heap.size > 0:
            # Access the top element (assuming MinHeap exposes .heap list)
            # We look at index 0 without removing
            node = self._heap.heap[0]

            # CHECK: Is this node the valid, up-to-date version?
            if node.position in self._lookup and self._lookup[node.position] == node:
                # It is valid. Return it (do not pop).
                return node

            # It is a "ghost" (stale node). We MUST pop it to expose the real next node.
            self._heap.remove()

        return None

    def remove(self, position: Tuple[int, int]) -> Optional[Node]:
        """
        Removes a specific node by its position (coordinates).
        """
        if position not in self._lookup:
            return None

        # 1. Remove from our source of truth
        node = self._lookup[position]
        del self._lookup[position]

        # 2. Try to remove from heap as well to keep it clean (Optional optimization)
        # Since my_heap has a .get() method that removes by position, we can use it.
        # Even if we didn't do this, 'pop' would handle it, but this saves memory.
        self._heap.get(position)

        return node

    def get(self, position) -> Node|None:
        """
        Returns the Node object if it exists, without removing it.
        O(1) operation.
        """
        return self._lookup.get(position)

    def contains(self, position: Tuple[int, int]) -> bool:
        """
        Checks if a position exists in the list.
        O(1) operation.
        """
        return position in self._lookup

    def move_node_to(self, target_list: 'NodeList', position: Tuple[int, int]) -> bool:
        """
        Atomically transfers a node from this list to another NodeList.
        Example: OpenList -> ClosedList
        """
        node = self.remove(position)
        if node:
            target_list.push(node)
            return True
        return False

    def __repr__(self):
        return f"NodeList(name={self.name}, unique_count={len(self)})"