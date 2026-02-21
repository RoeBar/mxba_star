class Node:
    """
    Represents a specific state (cell) in the search grid.
    Holds coordinate info and cost values (f, g, h).
    """

    def __init__(self, position, parent=None, generation_iteration=None, md=(0, 0, 0)):
        """
        Args:
            position (tuple): (row, col)
            parent (Node): The parent node
            g (float): Cost from start
            md (tuple): A tuple containing (Manhattan Cost, Min Delta, Max Delta)
                        md[0] is used as the 'h' value.
                        md[2] is used for tie-breaking.
        """
        self.position = position
        self.parent = parent

        self.g = None
        self.h = None
        self.f = None

        # md = (Manhattan Distance, Min(dx, dy), Max(dx, dy))
        self.md = md
        self.generation_iteration = generation_iteration    # used for lazy evaluation in some algorithms

    def __eq__(self, other):
        return self.position == other.position

    def __lt__(self, other):
        """
        Custom tie-breaking logic as requested:
        1. f-score (smaller is better)
        2. h-score (smaller is better)
        3. Max Delta (md[2]) (smaller is better)
        4. Row index (smaller is better)
        5. Column index (smaller is better or equal)
        """
        if self.f != other.f:
            return self.f < other.f

        if self.h != other.h:
            return self.h < other.h

        if self.md[2] != other.md[2]:
            return self.md[2] < other.md[2]

        if self.position[0] != other.position[0]:
            return self.position[0] < other.position[0]

        return self.position[1] <= other.position[1]

    def __hash__(self):
        return hash(self.position)

    def __repr__(self):
        return f"Node({self.position}, F={self.f}, H={self.h})"
