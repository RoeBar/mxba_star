from core.data_structures.Node import Node
class SearchAlgorithm:
    """
    Base class for all pathfinding algorithms.
    """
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
        self.lazy_switch = 0    # how meany recalculations of the heuristic function we have done
        # Sets for tracking specific states
        self.sensing = set()    # nodes that we call is_wall on // can be walls or not walls
        self.wall_list = set()  # positions identified as walls
        self.generated_before = set()   # positions of all nodes ever generated

    def init_stats(self):
        """
        Resets performance counters before a new search.
        """
        self.nodes_expanded = 0
        self.nodes_generated = 0
        self.sensing = set()
        self.wall_list = set()
        self.generated_before = set()
    @staticmethod
    def base_h_func_min_max( v1_pos:tuple, v2_pos:tuple)-> tuple[int, int, int]:
        """
        Returns a tuple for advanced tie-breaking:
        (Manhattan Distance, Min(dx, dy), Max(dx, dy))
        """
        x = abs(v1_pos[0] - v2_pos[0])
        y = abs(v1_pos[1] - v2_pos[1])
        return (x + y), min(x, y), max(x, y)

    def is_wall(self, pos):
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

        return is_obstacle

    def get_neighbors(self, node: Node)-> list[Node]:
        """
        Returns a list of valid neighbor Nodes.
        Uses is_wall() to check for obstacles.
        """
        neighbors = []
        directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]

        current_r, current_c = node.position

        for dr, dc in directions:
            new_r, new_c = current_r + dr, current_c + dc

            # 1. Check Grid Boundaries
            if 0 <= new_r < self.rows and 0 <= new_c < self.cols:

                # 2. Check Obstacles using the tracked is_wall method
                # We want neighbors that are NOT walls.
                if not self.is_wall((new_r, new_c)):
                    # Calculate costs for the new node
                    new_g = node.g + 1  # Assuming uniform cost
                    new_pos = (new_r, new_c)

                    # todo in bidirectional self.goal_pos for backward will not work correctly. need to be changed to the other direction start_pos.
                    # Calculate heuristic tuple (md)
                    new_md = self.base_h_func_min_max(new_pos, self.goal_pos)

                    new_node = Node(new_pos, parent=node, md=new_md)

                    # Explicitly set g as required
                    new_node.g = new_g

                    self.generated_before.add(new_pos)  # Track generation

                    neighbors.append(new_node)

        return neighbors
    @staticmethod
    def reconstruct_path(current_node: Node):
        path = []
        temp = current_node
        while temp is not None:
            path.append(temp.position)
            temp = temp.parent
        return path[::-1]

    def get_next_expansion_node(self)->Node|None:
        raise NotImplementedError("Subclasses must implement the get_next_expansion_node method.")
    def calc_h(self,v1:Node,v2:Node):
        raise NotImplementedError("Subclasses must implement the calc_h method.")
    def search(self, vs, vg, start_g=0):
        raise NotImplementedError("Subclasses must implement the search method.")
