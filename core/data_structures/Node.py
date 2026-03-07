from typing import Tuple
class Node:
    def __init__(self, position:Tuple[int,int], parent:'Node' = None, generation_iteration:int=0):
        """
        Initialize the node.

        Args:
            position (tuple): The (x, y) coordinates on the map.
            prev (g_node, optional): The parent node that led to this node. Used for path reconstruction.
            generation_iteration (int, optional): A counter used in some lazy algorithms (like MXA*)
                                                  to track validity across iterations.
        """
        self.position:Tuple[int,int] = position
        self.parent:Tuple[int,int] = parent
        self.f = None  # f = g + h (Total estimated cost)
        self.g = None  # g = Cost from start node to this node
        self.h = None  # h = Heuristic cost estimate from this node to goal

        self.md = None          # md = (Manhattan Distance, Min(dx, dy), Max(dx, dy))
        self.generation_iteration = generation_iteration
    def __lt__(self, other):
        """
        Custom tie-breaking logic based strictly on the original code's requirements:
        1. f-score (smaller is better)
        2. md[0] / h-score (smaller is better)
        3. md[1] / Min Delta (smaller is better)
        4. md[2] / Max Delta (smaller is better)
        5. Row index (smaller is better)
        6. Column index (smaller is better or equal)
        """
        # if self.f != other.f:
        #     return self.f < other.f
        #
        # if self.md[0] != other.md[0]:
        #     return self.md[0] < other.md[0]
        #
        # if self.md[1] != other.md[1]:
        #     return self.md[1] < other.md[1]
        #
        # if self.md[2] != other.md[2]:
        #     return self.md[2] < other.md[2]
        #
        # if self.position[0] != other.position[0]:
        #     return self.position[0] < other.position[0]
        #
        # return self.position[1] <= other.position[1]

        return self.f < other.f or \
            (self.f == other.f and self.h < other.h) or \
            (self.f == other.f and self.h == other.h and self.md[2] < other.md[2]) or \
            (self.f == other.f and self.h == other.h and self.md[2] == other.md[2] and self.position[0] <
             other.position[0]) or \
            (self.f == other.f and self.h == other.h and self.md[2] == other.md[2] and
             self.position[0] == other.position[0] and self.position[1] <= other.position[1])
    def __hash__(self):
        return hash(self.position)

    def __repr__(self):
        return f"Node({self.position}, F={self.f}, H={self.h})"