from core.data_structures.Node import Node
from typing import Dict, Generator, List, Tuple
from core.data_structures.node_list import NodeList


class SearchAlgorithm:
    def __init__(self, grid, start_pos, goal_pos):
        self.visualize = True

        self.grid = grid
        self.rows = len(grid)
        self.cols = len(grid[0])
        self.start_pos = start_pos
        self.goal_pos = goal_pos

        self.nodes_expanded = 0
        self.nodes_generated = 0

        # sum of lowLevel statistics. used only for oracle using algorithms
        self.local_generated = 0
        self.local_expanded = 0
        self.local_walls = 0
        self.lazy_switch = 0  # how meany recalculations of the heuristic function we have done

        # Sets for tracking specific states
        self.sensing = set()  # nodes that we call is_wall on // can be walls or not walls
        self.wall_list = set()  # positions identified as walls
        self.generated_before = set()  # positions of all nodes ever generated

        # data structures for the search
        self.open_list = NodeList("Open")
        self.closed_list: Dict[tuple, Node] = {}

    def init_stats(self):
        """
        Resets performance counters before a new search.
        """
        self.nodes_expanded = 0
        self.nodes_generated = 0
        self.sensing = set()
        self.wall_list = set()
        self.generated_before = set()

    def is_wall(self, pos) -> bool:
        """
        Checks if a position is a wall (obstacle).
        Manages 'sensing' (cost) and 'wall_list' (knowledge).
        """
        # If we already checked this position, return result without incurring sensing cost
        if pos in self.sensing:
            r, c = pos
            return self.grid[r][c] != 0

        # First time check (incur sensing cost)
        self.sensing.add(pos)
        r, c = pos
        is_obstacle = (self.grid[r][c] != 0)

        if is_obstacle:
            self.wall_list.add(pos)
            self.add_2_close(Node(pos,parent="not_enterd",md=(0,0,0)))  # Add wall to closed list to prevent future expansions

        return is_obstacle

    def get_neighbors(self, node: Node) -> List[Node]:
        """
        Returns a list of all valid adjacent neighbors (Up, Down, Left, Right).
        Does NOT check for walls (obstacles). The specific search algorithm
        must handle wall checking using self.is_wall(pos).
        Calculates 'g' (path cost) and 'md' (tie-breaking heuristic tuple) for each neighbor.
        """
        neighbors = []
        directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]
        r, c = node.position

        for dr, dc in directions:
            new_r, new_c = r + dr, c + dc

            # Check grid boundaries
            if 0 <= new_r < self.rows and 0 <= new_c < self.cols:
                new_pos = (new_r, new_c)

                # Calculate the tie-breaking tuple (Manhattan Distance, Min, Max)
                new_md = self.base_h_func_min_max(new_pos, self.goal_pos)

                # Create the new node with parent and md
                new_node = Node(new_pos, parent=node, md=new_md)

                # Calculate g-cost (parent's g + 1 for standard grid)
                new_node.g = node.g + 1

                neighbors.append(new_node)

        return neighbors

    def add_2_close(self, node: Node) -> None:
        """
        Adds a node to the closed list and increments the expanded counter.
        Subclasses can override this to add custom logic.
        """
        if node.position not in self.closed_list:
            self.nodes_expanded += 1

        self.closed_list[node.position] = node

    def add_to_open(self, node: Node) -> None:
        """
        Calculates the f-cost (g + h), adds the node to the open list,
        and increments the generated counter.
        Tracks that the position has been generated.
        Subclasses can override this to add custom logic.
        """
        # Calculate f-cost before adding to the open list
        node.f = node.g + node.h
        self.open_list.push(node)

        if node.position not in self.generated_before:
            self.nodes_generated += 1
            self.generated_before.add(node.position)

    @staticmethod
    def reconstruct_path(current_node: Node) -> List[tuple]:
        path = []
        temp = current_node
        while temp is not None:
            path.append(temp.position)
            temp = temp.parent
        return path[::-1]

    @staticmethod
    def base_h_func_min_max(v1_pos: tuple, v2_pos: tuple) -> Tuple[int, int, int]:
        """
        Returns a tuple for advanced tie-breaking:
        (Manhattan Distance, Min(dx, dy), Max(dx, dy))
        """
        x = abs(v1_pos[0] - v2_pos[0])
        y = abs(v1_pos[1] - v2_pos[1])
        return (x + y), min(x, y), max(x, y)

    def search(self, vs: Node, vg: Node, start_g: int = 0) -> Generator:
        raise NotImplementedError("Subclasses must implement the search method.")

    def calc_h(self, v1: Node, v2: Node) -> int:
        raise NotImplementedError("Subclasses must implement the calc_h method.")

    def get_next_expansion_node(self) -> Node | None:
        raise NotImplementedError("Subclasses must implement the get_next_expansion_node method.")