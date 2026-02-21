import heapq
import sys
from heapq import heapify, heappush, heappop


class MinHeap:
    """
    A custom wrapper around Python's heapq to implement a Priority Queue for A*.
    It supports standard push/pop operations and a specific 'get' operation
    to remove/update arbitrary nodes from the middle of the heap.
    """

    def __init__(self):
        # The underlying list representing the binary heap
        self.heap = []
        heapify(self.heap)

    @property
    def size(self):
        """
        Returns the number of elements in the heap.
        Allows usage of .size instead of len(heap.heap).
        """
        return len(self.heap)
    # ------------------------------------------------------------------
    # Manual Heap Helper Functions (Index Calculations)
    # ------------------------------------------------------------------

    # Returns the index of the parent node
    def parent(self, pos):
        return pos // 2

    # Returns the index of the left child
    def leftChild(self, pos):
        return 2 * pos

    # Returns the index of the right child
    def rightChild(self, pos):
        return (2 * pos) + 1

    # Checks if the node at 'pos' is a leaf node (has no children)
    def isLeaf(self, pos):
        if pos >= (self.size // 2) and pos <= self.size:
            return True
        return False

    # Swaps two nodes in the heap at positions fpos and spos
    def swap(self, fpos, spos):
        self.Heap[fpos], self.Heap[spos] = self.Heap[spos], self.Heap[fpos]

    # ------------------------------------------------------------------
    # Heap Maintenance
    # ------------------------------------------------------------------

    def minHeapify(self, pos):
        """
        Manually restores the heap property starting from 'pos' downwards.
        Ensures the parent is smaller than its children.
        """
        # If the node is a non-leaf node and greater than any of its children
        if not self.isLeaf(pos):
            if self.lessThen(self.Heap[self.leftChild(pos)], self.Heap[pos]) or \
                    self.lessThen(self.Heap[self.rightChild(pos)], self.Heap[pos]):

                # Swap with the left child if it's smaller than the right child
                if self.lessThen(self.Heap[self.leftChild(pos)], self.Heap[self.rightChild(pos)]):
                    self.swap(pos, self.leftChild(pos))
                    self.minHeapify(self.leftChild(pos))

                # Otherwise, swap with the right child
                else:
                    self.swap(pos, self.rightChild(pos))
                    self.minHeapify(self.rightChild(pos))

    def lessThen(self, element1, element2):
        """
        Custom comparison logic wrapper.
        Checks if element1 has higher priority (lower f cost) than element2.
        """
        return element1 < element2

    # ------------------------------------------------------------------
    # Core Operations
    # ------------------------------------------------------------------

    def insert(self, element):
        """
        Inserts a new node into the heap using Python's optimized C-implementation.
        """
        heappush(self.heap, element)

    def get(self, pos):
        """
        Searches for a node with a specific position (coordinates), removes it,
        and repairs the heap.

        Note: This is an O(N) operation because it scans the list linearly.
        Used when a node needs to be re-evaluated (updated in the Open List).
        """
        for i in range(len(self.heap)):
            if self.heap[i].position == pos:
                element = self.heap[i]

                # Move the last element to the current position to fill the gap
                self.heap[i] = self.heap[-1]
                self.heap.pop()

                # If we didn't just pop the last element itself, we need to re-balance
                if i < len(self.heap):
                    # Use internal heapq functions to fix the heap order
                    heapq._siftup(self.heap, i)
                    heapq._siftdown(self.heap, 0, i)
                break
        return element

    def Print(self):
        """
        Debug function to print the heap structure.
        """
        for i in range(1, (self.size // 2) + 1):
            print(" PARENT : " + str(self.Heap[i]) + " LEFT CHILD : " +
                  str(self.Heap[2 * i]) + " RIGHT CHILD : " +
                  str(self.Heap[2 * i + 1]))

    def minHeap(self):
        """
        Builds the min heap manually from the bottom up.
        """
        for pos in range(self.size // 2, 0, -1):
            self.minHeapify(pos)

    def remove(self):
        """
        Extracts and returns the node with the lowest cost (root of the heap).
        """
        return heappop(self.heap)