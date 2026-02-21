from typing import Generator
from algorithms.SearchAlgorithm import SearchAlgorithm
from core.data_structures.Node import Node

class AStar(SearchAlgorithm):
    """
    Standard A* Implementation.
    Inherits grid management and neighbor generation from SearchAlgorithm.
    Uses NodeList for the Open List to ensure performance and correctness.
    """

    def search(self, vs: Node, vg: Node, start_g: int = 0) -> Generator:
        """
        Executes the A* search.
        Yields state for GUI visualization, and returns final state for FastRunner.
        """
        # 1. Initialization
        self.goal_pos = vg.position
        self.init_stats()

        # Setup Start Node (vs)
        vs.g = start_g
        vs.md = self.base_h_func_min_max(vs.position, vg.position)
        vs.h = self.calc_h(vs, vg)
        self.start_h = vs.h  # Tracked for CSV reporting
        self.vg = vg
        self.vs = vs
        # Add to open list using the base class method
        self.add_to_open(vs)

        # 2. Main Loop
        while not self.open_list.is_empty():

            # Get the node with the lowest F score
            current_node = self.get_next_expansion_node()

            # --- YIELD STATE FOR GUI ---
            if self.visualize:
                yield {
                    'open_list': self.open_list,
                    'closed_list': self.closed_list,
                    'current_node': current_node,
                    'path': None
                }

            if current_node is None:
                break

            # 3. Goal Test
            if current_node.position == self.goal_pos:
                final_path = self.reconstruct_path(current_node)

                final_state = {
                    'path': final_path,
                    'cost': current_node.g
                }

                # Yield final state with path for GUI
                if self.visualize:
                    yield {
                        'open_list': self.open_list,
                        'closed_list': self.closed_list,
                        'current_node': current_node,
                        'path': final_path,
                        'cost': current_node.g
                    }

                # Return final state for FastRunner
                return final_state

            # 4. Move to Closed List
            self.add_2_close(current_node)

            # 5. Expand Neighbors
            neighbors = self.get_neighbors(current_node)

            for neighbor in neighbors:

                # A. Wall Check (Incurs sensing cost if not checked before)
                if self.is_wall(neighbor.position):
                    continue

                # B. Check Closed List
                if neighbor.position in self.closed_list:
                    continue

                # Calculate heuristic for the valid neighbor
                neighbor.h = self.calc_h(neighbor, vg)

                # C. Check Open List
                existing_node = self.open_list.get(neighbor.position)

                # If it's a new node OR we found a shorter path to an existing node
                if not existing_node or neighbor.g < existing_node.g:
                    # Base class method calculates 'f', adds to list, and tracks generated nodes
                    self.add_to_open(neighbor)

        # 6. Failure State (No path found)
        failure_state = {
            'path': [],
            'cost': -1
        }

        if self.visualize:
            yield failure_state

        return failure_state

    def calc_h(self,v1:Node,v2:Node)-> int:
        return self.base_h_func_min_max(v1.position, v2.position)[0]

    def get_next_expansion_node(self)-> Node|None:
        return self.open_list.pop()