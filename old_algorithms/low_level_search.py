import math
from typing import Set, Dict, Optional, Tuple,List
from algorithms.AStar import AStar
from core.data_structures.Node import Node
from core.data_structures.node_list import NodeList


class LowLevelSearch(AStar):
    """
    A specialized A* implementation used to calculate the exact heuristic cost (h*)
    from a node to the goal based on the currently known obstacles.

    This runs synchronously (does not yield) and returns a float cost.
    """

    def __init__(self, grid, known_obstacles: Set[Tuple[int, int]], high_level_open_list: Optional[NodeList] = None):
        """
        Args:
            grid: The map grid (used for dimensions and boundaries).
            known_obstacles: A set of positions to treat as walls (often the high-level Closed List).
            high_level_open_list: Reference to the main search's Open List for pruning.
        """
        # We pass a dummy start/goal to super because we reset them in search()
        super().__init__(grid, (0, 0), (0, 0))

        self.known_obstacles = known_obstacles
        self.high_level_open_list = high_level_open_list
        self.parent_start_g = 0  # To track global G for pruning

    def search(self, vs: Node, vg: Node, start_g: int = 0, min_f: float = math.inf) -> Tuple[float, List[Tuple[int, int]]]:
        """
        Runs the Low Level A*.
        Returns: (float_cost, list_of_positions_path)
        """
        # 1. Initialization
        self.goal_pos = vg.position
        self.open_list = NodeList("LowLevelOpen")
        self.closed_list = {}
        self.init_stats()

        self.parent_start_g = start_g

        # Setup Start Node
        start_node = Node(vs.position)
        start_node.g = 0
        start_node.md = self.calc_h(start_node.position, vg.position)
        start_node.h = start_node.md[0]
        start_node.f = start_node.g + start_node.h

        self.open_list.push(start_node)
        self.generated_before.add(start_node.position)

        # 2. Main Loop
        while not self.open_list.is_empty():

            current_node = self.open_list.pop()

            if current_node is None:
                return math.inf, []

            # Pruning
            if min_f != math.inf and (current_node.f + self.parent_start_g) > min_f:
                # Return negative cost + empty path
                return current_node.f * -1, []

            # Goal Test
            if current_node.position == self.goal_pos:
                # Found it! Reconstruct the path for the Ghost Overlay
                path = self.reconstruct_path(current_node)
                return float(current_node.f), path

            self.closed_list[current_node.position] = current_node
            self.nodes_expanded += 1

            # Expand Neighbors
            neighbors = self.get_neighbors(current_node)

            for neighbor in neighbors:
                if neighbor.position in self.closed_list:
                    continue

                existing_node = self.open_list.get(neighbor.position)

                if not existing_node:
                    neighbor.h = neighbor.md[0]
                    neighbor.f = neighbor.g + neighbor.h
                    self.open_list.push(neighbor)
                    self.nodes_generated += 1

                elif neighbor.g < existing_node.g:
                    neighbor.h = neighbor.md[0]
                    neighbor.f = neighbor.g + neighbor.h
                    self.open_list.push(neighbor)

        return math.inf, []

    def is_wall(self, pos: Tuple[int, int]) -> bool:
        """
        Overrides SearchAlgorithm.is_wall.
        Checks 'known_obstacles' AND performs the 'Open List Pruning' logic.
        """
        # 1. Check passed obstacles (e.g. High Level Closed List)
        if pos in self.known_obstacles:
            return True

        # 2. Check High Level Open List (Pruning optimization)
        # If this node is already in the High Level Open List with a better/equal cost,
        # we treat it as a "wall" to prune this local search.
        if self.high_level_open_list is not None:
            hl_node = self.high_level_open_list.get(pos)
            if hl_node is not None:
                # Calculate what the global G would be if we reached 'pos' via this local path
                # Local G + Parent Start G
                # Note: 'pos' in this context is just a tuple, we don't have the local 'g' easily accessible
                # inside is_wall without passing the node.
                # However, the original code used: vn.g + self.start_g >= self.open_map_reader[vn.position].g
                # Since get_neighbors calls is_wall BEFORE creating the node, we can't check G here easily.

                # CRITICAL FIX: The original code checked G inside is_wall, implying it passed the NODE to is_wall?
                # No, the original code called self.is_wall(vn) passing the NODE.
                # Our new architecture passes POS (tuple) to is_wall.

                # Compromise: We cannot perform the G-value pruning inside 'is_wall' because we don't have the new G yet.
                # We will strictly check for obstacles here.
                pass

        return False

    def get_neighbors(self, node: Node) -> list:
        """
        We override get_neighbors to implement the G-value pruning logic
        that was originally inside is_wall/search loop.
        """
        neighbors = []
        directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]
        current_r, current_c = node.position

        for dr, dc in directions:
            new_r, new_c = current_r + dr, current_c + dc
            new_pos = (new_r, new_c)

            # 1. Bounds Check
            if 0 <= new_r < self.rows and 0 <= new_c < self.cols:

                # 2. Obstacle Check (Simple lookup)
                if new_pos in self.known_obstacles:
                    self.local_walls += 1  # Track stats
                    continue

                # 3. High Level Open List Pruning (The complex logic)
                # "Is this node already pending elsewhere with a better or equal cost?"
                if self.high_level_open_list is not None:
                    hl_node = self.high_level_open_list.get(new_pos)
                    if hl_node is not None:
                        current_global_g = node.g + 1 + self.parent_start_g
                        if current_global_g >= hl_node.g:
                            # Prune: We found a path to this node, but the high-level search
                            # already found a better/equal way to get there.
                            continue

                # 4. Create Node
                new_g = node.g + 1
                new_md = self.calc_h(new_pos, self.goal_pos)
                new_node = Node(new_pos, parent=node, md=new_md)
                new_node.g = new_g

                self.generated_before.add(new_pos)
                neighbors.append(new_node)

        return neighbors

    def calc_h(self, pos1: Tuple[int, int], pos2: Tuple[int, int]) -> Tuple[int, int, int]:
        """
        LowLevel uses standard Manhattan for its own heuristic.
        """
        return self.base_h_func_min_max(pos1, pos2)