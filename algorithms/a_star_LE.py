from typing import Optional
from algorithms.AStar import AStar
from core.data_structures.Node import Node


class SensingAStar(AStar):
    """
    Sensing A* (Lazy A*).
    unlike Standard A*, this algorithm assumes all nodes are traversable
    during neighbor generation. It only 'senses' (checks for walls)
    when it attempts to expand a node (pop from Open List).
    """

    def get_neighbors(self, node: Node) -> list[Node]:
        """
        Overrides SearchAlgorithm.get_neighbors.
        Generates neighbors WITHOUT checking is_wall().
        This is the 'Lazy' part: we assume valid movement until proven otherwise.
        """
        neighbors = []
        directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]

        current_r, current_c = node.position

        for dr, dc in directions:
            new_r, new_c = current_r + dr, current_c + dc

            # 1. Check Grid Boundaries ONLY (no, is_wall check here)
            if 0 <= new_r < self.rows and 0 <= new_c < self.cols:
                new_g = node.g + 1
                new_pos = (new_r, new_c)

                # Calculate heuristic tuple (md)
                # We use the same heuristic function as the base class for consistency
                new_md = self.base_h_func_min_max(new_pos, self.goal_pos)

                new_node = Node(new_pos, parent=node, md=new_md)
                new_node.g = new_g

                self.generated_before.add(new_pos)
                neighbors.append(new_node)

        return neighbors

    def get_next_expansion_node(self) -> Optional[Node]:
        """
        Overrides AStar.get_next_expansion_node.
        Performs the 'Sensing' logic:
        1. Pop the best node.
        2. Check if it is a wall.
        3. If wall -> Add to closed/stats and repeat.
        4. If free -> Return it.
        """
        while not self.open_list.is_empty():
            current_node = self.open_list.pop()

            # Lazy Deletion check (handled inside NodeList.pop typically, but safe to double check if needed)
            # NodeList.pop() already handles the 'is_valid' check against the hash map.

            if current_node is None:
                return None

            # --- SENSING MOMENT ---
            # Check if the node is actually a wall
            if self.is_wall(current_node.position):
                # It's a wall. We can't expand it.
                # Treat as "visited" (Closed) so we don't process it again.
                self.closed_list[current_node.position] = current_node
                self.wall_list.add(current_node.position)
                # Loop again to get the next best node
                continue

            # If we are here, the node is valid and traversable
            return current_node

        return None

    def calc_h(self, v1: Node, v2: Node) -> int:
        """
        Calculates heuristic.
        Reuses the base logic but defined explicitly to satisfy the AStar.search call.
        """
        return self.base_h_func_min_max(v1.position, v2.position)[0]