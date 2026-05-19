from typing import Tuple
class Node:
    def __init__(self, position: Tuple[int, ...], parent: 'Node' = None, generation_iteration: int = 0):
        """
        Initialize the node. Dimension-agnostic (supports 2D and 3D).

        Args:
            position (tuple): The (x, y) or (x, y, z) coordinates on the map.
            parent (Node, optional): The parent node that led to this node. Used for path reconstruction.
            generation_iteration (int, optional): A counter used in lazy algorithms to track validity.
        """
        self.position: Tuple[int, ...] = position
        self.parent: 'Node' = parent
        self.f = None  # f = g + h (Total estimated cost)
        self.g = None  # g = Cost from start node to this node
        self.h = None  # h = Heuristic cost estimate from this node to goal
        self.frontier_gap = None # min distance
        self.md = None          # md = (Manhattan Distance, Min(dx, dy,dz), Max(dx, dy,dz))
        self.generation_iteration = generation_iteration

    def __lt__(self, other: 'Node'):
        """
        Custom tie-breaking logic.
        Since self.position is a tuple, Python natively handles the
        lexicographical coordinate comparison whether it is 2D or 3D!
        """
        if self.f != other.f:
            return self.f < other.f

        if self.h != other.h:
            return self.h < other.h

        if self.frontier_gap is not None and other.frontier_gap is not None:
            if self.frontier_gap != other.frontier_gap:
                return self.frontier_gap < other.frontier_gap

        if self.md[2] != other.md[2]:
            return self.md[2] < other.md[2]

        # Natively breaks ties by X, then Y, (then Z if 3D) automatically
        return self.position < other.position

    def __hash__(self):
        return hash(self.position)

    def __repr__(self):
        return f"Node({self.position}, F={self.f}, H={self.h})"