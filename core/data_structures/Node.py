class Node:
    """
    Represents a specific state (cell) in the search grid.
    Holds coordinate info and cost values (f, g, h).
    """

    def __init__(self, position: tuple, parent=None, generation_iteration=None, md=(0, 0, 0)):
        """
        Args:
            position (tuple): (row, col)
            parent (Node): The parent node
            generation_iteration (int): Used for MXA* lazy evaluation tag
            md (tuple): A tuple containing (Manhattan Cost, Min Delta, Max Delta)
        """
        self.position = position
        self.parent = parent

        self.g = 0
        self.h = 0
        self.f = 0

        # md = (Manhattan Distance, Min(dx, dy), Max(dx, dy))
        self.md = md
        self.generation_iteration = generation_iteration

    def __eq__(self, other):
        if not isinstance(other, Node):
            return False
        return self.position == other.position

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
        if self.f != other.f:
            return self.f < other.f

        if self.md[0] != other.md[0]:
            return self.md[0] < other.md[0]

        if self.md[1] != other.md[1]:
            return self.md[1] < other.md[1]

        if self.md[2] != other.md[2]:
            return self.md[2] < other.md[2]

        if self.position[0] != other.position[0]:
            return self.position[0] < other.position[0]

        return self.position[1] <= other.position[1]

    def __hash__(self):
        return hash(self.position)

    def __repr__(self):
        return f"Node({self.position}, F={self.f}, H={self.h})"