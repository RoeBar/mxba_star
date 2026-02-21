import math
from typing import Optional, Dict, Tuple
from algorithms.SearchAlgorithm import SearchAlgorithm
from core.data_structures.Node import Node
from core.data_structures.node_list import NodeList


class BidirectionalSearchAlgorithm(SearchAlgorithm):
    """
    Abstract base class for Bidirectional search algorithms.
    Manages two frontiers (Forward/Backward), collision detection via Open List,
    bounds (UP/LB), and direction tracking statistics.
    """

    def __init__(self, grid, start_pos, goal_pos):
        super().__init__(grid, start_pos, goal_pos)

        # Dual Open Lists
        self.open_f: Optional[NodeList] = None
        self.open_b: Optional[NodeList] = None

        # Dual Closed Lists
        self.closed_f: Dict[tuple, Node] = {}
        self.closed_b: Dict[tuple, Node] = {}

        # Connection state
        self.meeting_node: Optional[Node] = None  # Single variable for the meeting point

        # Bounds
        self.UP = math.inf  # Upper Bound (Cost of best path found so far)
        self.LB = 0  # Lower Bound (Estimated min cost to solve)

        # Direction Control
        self.last_expanded_direction = -1  # 0 for Forward, 1 for Backward
        self.direction_flip_count = 0

    def init_bidirectional_structures(self):
        """Helper to initialize lists and stats before search."""
        self.init_stats()  # From base class
        self.open_f = NodeList("Open-Forward")
        self.open_b = NodeList("Open-Backward")
        self.closed_f = {}
        self.closed_b = {}

        self.UP = math.inf
        self.LB = 0
        self.meeting_node = None

        self.last_expanded_direction = -1
        self.direction_flip_count = 0

    def get_lists(self, direction: int) -> Tuple[NodeList, Dict[tuple, Node], NodeList, Dict[tuple, Node]]:
        """
        Returns (current_open, current_closed, other_open, other_closed) based on direction.
        0: Forward, 1: Backward
        """
        if direction == 0:
            return self.open_f, self.closed_f, self.open_b, self.closed_b
        else:
            return self.open_b, self.closed_b, self.open_f, self.closed_f

    def update_direction_stats(self, direction: int):
        """
        Updates flip counter and last direction.
        """
        if self.last_expanded_direction != -1 and self.last_expanded_direction != direction:
            self.direction_flip_count += 1
        self.last_expanded_direction = direction

    def check_collision(self, node: Node, other_open: NodeList) -> bool:
        """
        Checks if the expanded node exists in the opposing OPEN list.
        If yes, and cost is lower than UP, updates UP and meeting node.
        """
        # NodeList.get is O(1)
        other_node = other_open.get(node.position)

        if other_node:
            total_cost = node.g + other_node.g

            if total_cost < self.UP:
                self.UP = total_cost
                self.meeting_node = node  # Keep only one reference
                return True
        return False

    def merge_paths(self) -> list:
        """
        Stitches the path from Start -> MeetingNode -> Goal.
        Uses the position of 'self.meeting_node' to look up the actual nodes
        in both trees to trace parents.
        """
        if self.meeting_node is None:
            return []

        meet_pos = self.meeting_node.position

        # 1. Retrieve the corresponding nodes from both trees
        # The meeting node could be in Open OR Closed, so we check both.
        # Forward Tree Node:
        node_f = self.open_f.get(meet_pos)
        if not node_f:
            node_f = self.closed_f.get(meet_pos)

        # Backward Tree Node:
        node_b = self.open_b.get(meet_pos)
        if not node_b:
            node_b = self.closed_b.get(meet_pos)

        if not node_f or not node_b:
            # Should not happen if logic is correct, but safe fallback
            return []

        # 2. Trace Forward: Start -> Meeting
        path_f = []
        curr = node_f
        while curr:
            path_f.append(curr.position)
            curr = curr.parent
        path_f.reverse()  # Start is now first

        # 3. Trace Backward: Goal -> Meeting
        # Note: In backward search, 'parent' points towards the Goal
        path_b = []
        curr = node_b
        # Skip the first one (meeting point) to avoid duplication
        curr = curr.parent
        while curr:
            path_b.append(curr.position)
            curr = curr.parent

        # 4. Combine
        return path_f + path_b

    def decide_direction(self):
        """
        Abstract: Logic to choose which frontier to expand next.
        Returns 0 (Forward) or 1 (Backward).
        """
        raise NotImplementedError("Subclasses must implement decide_direction.")

    def search(self, vs, vg):
        """
        Abstract: The main loop.
        """
        raise NotImplementedError("Subclasses must implement the search loop.")