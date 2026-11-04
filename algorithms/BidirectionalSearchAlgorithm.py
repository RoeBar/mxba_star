import math
from typing import Optional, Dict, Tuple, List
from algorithms.SearchAlgorithm import SearchAlgorithm
from core.data_structures.Node import Node
from core.data_structures.Open_list import Open_list


class BidirectionalSearchAlgorithm(SearchAlgorithm):
    """
    Abstract base class for Bidirectional search algorithms.
    Manages two frontiers (Forward/Backward), collision detection, and direction-specific stats.
    Automatically supports both 2D (x,y) and 3D (x,y,z) environments.
    """

    # 1. Added dimensions to constructor
    def __init__(self, grid, start_pos, goal_pos, dimensions: Tuple = None):
        super().__init__(grid, start_pos, goal_pos, dimensions)

        # Dual Open Lists
        self.open_f: Open_list = None
        self.open_b: Open_list = None
        # Dual Closed Lists
        self.closed_f: Dict[tuple, Node] = {}
        self.closed_b: Dict[tuple, Node] = {}

        # Direction-specific statistics (Required by FastRunner & GUI)
        self.expanded_f = 0
        self.expanded_b = 0
        self.generated_f = 0
        self.generated_b = 0

        # Connection state
        self.meeting_node: Node = None
        # Bounds
        self.UP = math.inf
        self.LB = 0
        # Direction Control
        self.last_iteration_f = 0
        self.last_iteration_b = 0
        self.direction = -1  # 0 for Forward, 1 for Backward
        self.direction_flip_count = 0

    def init_stats(self):
        """Helper to initialize lists and stats before a new search."""
        super().init_stats()

        # Reset Bidirectional Counters
        self.expanded_f = 0
        self.expanded_b = 0
        self.generated_f = 0
        self.generated_b = 0

        # Reset Bidirectional State & Bounds
        self.meeting_node = None
        self.UP = math.inf
        self.LB = 0

        # Reset Direction Control
        self.direction = -1
        self.direction_flip_count = 0

        # Reset Lists
        self.open_f = Open_list("Open_Forward")
        self.open_b = Open_list("Open_Backward")
        self.closed_f = {}
        self.closed_b = {}

    def get_lists(self, direction: int) -> Tuple[Open_list, Dict[tuple, Node], Open_list, Dict[tuple, Node]]:
        """ Returns (current_open, current_closed, other_open, other_closed) """
        if direction == 0:
            return self.open_f, self.closed_f, self.open_b, self.closed_b
        else:
            return self.open_b, self.closed_b, self.open_f, self.closed_f

    def update_direction_stats(self, new_direction: int) -> None:
        if self.direction != -1 and self.direction != new_direction:
            self.direction_flip_count += 1
        self.direction = new_direction

    def add_to_open_dir(self, vn: Node, direction: int) -> None:
        """Direction-aware addition to Open lists, managing stats."""
        vn.f = vn.g + vn.h

        # Track unique generation per direction so stats don't undercount
        state_key = (vn.position, direction)

        if state_key not in self.generated_before:
            self.nodes_generated += 1
            self.generated_before.add(state_key)
            # Update specific stats
            if direction == 0:
                self.generated_f += 1
            else:
                self.generated_b += 1

        curr_open, _, _, _ = self.get_lists(direction)
        curr_open.push(vn)

    def add_to_close_dir(self, vn: Node, direction: int, is_expended: bool = True, check_opp_closed: bool = True):
        """Direction-aware addition to Closed lists, managing stats."""
        _, curr_closed, _, opp_closed = self.get_lists(direction)
        # --- SAFEGUARD: Double Expansion Check ---
        if is_expended and check_opp_closed and vn.position in opp_closed:
            dir_name = "Forward" if direction == 0 else "Backward"
            raise Exception(f"ALGORITHM ERROR: Node {vn.position} was just expanded by {dir_name}, "
                            f"but it was ALREADY expanded by the other side!")
        # Only increment expansion stats if it's a real node (not a sensed wall in LE)
        if is_expended:
            if vn.position not in curr_closed:
                if direction == 0:
                    self.expanded_f += 1
                else:
                    self.expanded_b += 1
                self.nodes_expanded += 1

        curr_closed[vn.position] = vn

    def assert_no_closed_reopen(self, curr_closed: dict, neighbor: Node, direction: int) -> bool:
        """
        If neighbor is in curr_closed with same/worse g -> return True (caller should skip).
        If neighbor is a known sensed wall -> return True (LE closed it with a junk g).
        If neighbor would strictly improve closed g on a free cell -> raise.
        If not in closed -> return False.
        """
        existing = curr_closed.get(neighbor.position)
        if existing is None:
            return False
        # LE stores sensed walls in closed with a junk g (never expanded).
        # A later shorter route to the same obstacle is not a real reopen.
        if neighbor.position in self.wall_list:
            return True
        if neighbor.g < existing.g:
            dir_name = "Forward" if direction == 0 else "Backward"
            raise Exception(
                f"ALGORITHM ERROR: {dir_name} would reopen closed node {neighbor.position}: "
                f"closed g={existing.g}, new g={neighbor.g}"
            )
        return True

    # 2. Upgraded to Dimension-Agnostic Neighbor Generation
    def get_neighbors_dir(self, vn: Node, direction: int) -> List[Node]:
        """
        Overrides neighbor generation to ensure the tie-breaking heuristic (md)
        is calculated towards the correct target. Supports both 2D and 3D.
        """
        neighbors = []

        # Forward search targets goal_pos. Backward search targets start_pos.
        if direction == 0:
            target_pos = self.goal_pos
            last_iteration_dir = self.last_iteration_f
        else:
            target_pos = self.start_pos
            last_iteration_dir = self.last_iteration_b

        if self.is_3d:
            x, y, z = vn.position
            # 6-way 3D directions
            directions = [(-1, 0, 0), (1, 0, 0), (0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1)]

            for dx, dy, dz in directions:
                new_x, new_y, new_z = x + dx, y + dy, z + dz

                # Bounds check using width(cols), height(rows), depth
                if 0 <= new_x < self.cols and 0 <= new_y < self.rows and 0 <= new_z < self.depth:
                    new_pos = (new_x, new_y, new_z)
                    new_node = Node(new_pos, parent=vn, generation_iteration=last_iteration_dir)
                    new_node.g = vn.g + 1
                    new_node.md = self.base_h_func_min_max(new_pos, target_pos)
                    neighbors.append(new_node)
        else:
            r, c = vn.position
            # 4-way 2D directions
            directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]

            for dr, dc in directions:
                new_r, new_c = r + dr, c + dc

                # Bounds check for 2D
                if 0 <= new_r < self.rows and 0 <= new_c < self.cols:
                    new_pos = (new_r, new_c)
                    new_node = Node(new_pos, parent=vn, generation_iteration=last_iteration_dir)
                    new_node.g = vn.g + 1
                    new_node.md = self.base_h_func_min_max(new_pos, target_pos)
                    neighbors.append(new_node)

        return neighbors

    def merge_paths(self) -> list:
        """
        Stitches the path from Start -> MeetingNode -> Goal.
        """
        if self.meeting_node is None:
            return []

        meet_pos = self.meeting_node.position

        # 1. Retrieve the corresponding nodes from both trees
        node_f = self.open_f.get(meet_pos) or self.closed_f.get(meet_pos)
        node_b = self.open_b.get(meet_pos) or self.closed_b.get(meet_pos)

        # meeting_node may have been popped from open but not yet added to
        # closed when the search terminated early (UP <= LB right after
        # collision).  Use it directly as the missing side's node.
        if not node_f and node_b:
            node_f = self.meeting_node
        elif not node_b and node_f:
            node_b = self.meeting_node

        if not node_f or not node_b:
            return []

        # 2. Trace Forward: Start -> Meeting
        path_f = []
        curr = node_f
        while curr:
            path_f.append(curr.position)
            curr = curr.parent
        path_f.reverse()  # Start is now first

        # 3. Trace Backward: Goal -> Meeting
        path_b = []
        curr = node_b
        # Skip the first one (meeting point) to avoid duplication
        curr = curr.parent
        while curr:
            path_b.append(curr.position)
            curr = curr.parent

        # 4. Combine
        return path_f + path_b

    def check_collision(self, node: Node, other_closed: Dict[tuple, Node]) -> bool:
        raise NotImplementedError("Subclasses must implement check_collision.")

    def decide_direction(self) -> int:
        raise NotImplementedError("Subclasses must implement decide_direction.")