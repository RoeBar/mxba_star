from core.data_structures import Node
from core.data_structures.my_heap import MinHeap
from typing import Dict, List, Tuple, Optional
import copy
class Open_list:
    def __init__(self,name:str="Open_List"):
        self.name = name
        self._heap = MinHeap()
        self._hash : Dict[Tuple[int, int], Node] = {}

    def __len__(self)->int:
        """Returns the number of UNIQUE nodes in the list."""
        return len(self._hash)

    def __contains__(self, position:Tuple[int,int])->bool:
        """Checks if a position is in the open list."""
        return position in self._hash

    def is_open(self,vn:Node):
        return vn.position in self._hash

    def is_empty(self)->bool:
        return len(self._hash)==0

    def push(self,vn:Node)->None:
        self._hash[vn.position]=vn
        self._heap.insert(vn)
    def pop(self)->Node:
        """
        Extracts the best node (lowest f) from the heap.
        Handles 'lazy removal': skips nodes that are no longer valid
        (e.g., if a better path to the same node was found and inserted later).
        """
        vn = self._heap.remove()     # Node or None

        # Verify if the popped node is the most up-to-date version in hash_open
        while vn.position not in self._hash or vn.g > self._hash[vn.position].g:
            if self.is_empty():
                return None

            # Clean up stale entries
            if vn.position in self._hash and vn.g == self._hash[vn.position].g:
                del self._hash[vn.position]

            vn = self._heap.remove()

        # Remove from hash map as it moves to closed/processing
        if vn.position in self._hash and vn.g == self._hash[vn.position].g:
            del self._hash[vn.position]

        return vn

    def peek(self)->Node:
        """
        Returns the node with the lowest F-score WITHOUT removing it.
        Cleans up ghosts at the top of the heap if necessary.
        """
        while self._heap.size>0:
            vn = self._heap.heap[0]
            if vn.position in self._hash and self._hash[vn.position]==vn:
                return vn
            #if it's old pop it and keep looking
            self._heap.remove() # remove top node which is vn
        return None

    def get(self,position:Tuple[int,int])->Node:
        """Returns the Node object if it exists, O(1)."""
        return self._hash.get(position)

    def get_min_f_nodes(self):
        """
        Returns a list of shallow copies of all nodes possessing the minimum f-value
        currently present in the open list.
        """
        if self.is_empty():
            return []

        min_f = self.peek().f
        min_nodes = []

        for node in self._hash.values():
            if node.f == min_f:
                min_nodes.append(copy.copy(node))

        return min_nodes

    def get_all_nodes(self) -> List[Node]:
        """Return shallow copies of every live node in the open list."""
        if self.is_empty():
            return []

        return [copy.copy(node) for node in self._hash.values()]