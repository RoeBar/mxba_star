from typing import Dict, Generator
from algorithms.SearchAlgorithm import SearchAlgorithm
from core.data_structures.Node import Node
from core.data_structures.node_list import NodeList


class AStar(SearchAlgorithm):
    """
    Standard A* Implementation.
    Inherits grid management and neighbor generation from SearchAlgorithm.
    Uses NodeList for the Open List to ensure performance and correctness.
    """
    def search(self, vs: Node, vg: Node, start_g: int = 0) -> Generator:
        """
        Executes the A* search.

        Args:
            vs (Node): The start node.
            vg (Node): The goal node.
            start_g (int): Initial cost for the start node (default 0).

        Yields:
            dict: Current state of the search for visualization.
        """
        # 1. Initialization
        self.goal_pos = vg.position  # Sync goal position for heuristics
        self.open_list = NodeList("Open")
        self.closed_list: Dict[tuple, Node] = {}

        self.init_stats()  # Reset counters (from SearchAlgorithm/Base)

        # Setup Start Node (vs)
        # Note: In your Node class, g, h, f are None by default, so we set them.
        vs.g = start_g
        vs.md = self.base_h_func_min_max(vs.position, vg.position)
        vs.h = self.calc_h(vs, vg)
        vs.f = vs.g + vs.h
        self.start_h = vs.h # when print results can see start h value.

        self.open_list.push(vs)
        self.nodes_generated += 1
        self.generated_before.add(vs.position)

        # HOOK: Start node generated
        self._on_node_generated(vs)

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
                    'cost': current_node.g,
                    'nodes_expanded': self.nodes_expanded,
                    'nodes_generated': self.nodes_generated,
                    'open_list size': len(self.open_list),
                    'closed_list size': len(self.closed_list)
                }
                # Yield final state with path
                if self.visualize:
                    yield {
                        'open_list': self.open_list,
                        'closed_list': self.closed_list,
                        'current_node': current_node,
                        'path': final_path
                    }
                return final_state

            # 4. Move to Closed List
            self.closed_list[current_node.position] = current_node
            self.nodes_expanded += 1
            self._on_node_closed(current_node)

            # 5. Expand Neighbors
            # Using base class get_neighbors (standard A* logic: walls are filtered out)
            neighbors = self.get_neighbors(current_node)

            for neighbor in neighbors:

                # A. Check Closed List
                if neighbor.position in self.closed_list:
                    continue

                # B. Check Open List
                existing_node = self.open_list.get(neighbor.position)

                if not existing_node:
                    # Case: New Node -> Add to Open
                    # Calculate heuristic for the new node based on vg
                    # (Note: get_neighbors already computes 'md' relative to self.goal_pos)

                    # We need to manually ensure h/f are set since Node() init them to None
                    neighbor.h = self.calc_h(neighbor, vg)
                    neighbor.f = neighbor.g + neighbor.h

                    self.open_list.push(neighbor)
                    self.nodes_generated += 1
                    self._on_node_generated(neighbor)

                elif neighbor.g < existing_node.g:
                    # Case: Found a better path to an existing node -> Update
                    neighbor.h = self.calc_h(neighbor, vg)
                    neighbor.f = neighbor.g + neighbor.h

                    self.open_list.push(neighbor)
                    # HOOK: Existing node updated (re-generated)
                    self._on_node_generated(neighbor)
        return None

    def calc_h(self,v1:Node,v2:Node)-> int:
        return self.base_h_func_min_max(v1.position, v2.position)[0]

    def get_next_expansion_node(self)-> Node|None:
        return self.open_list.pop()

    def _on_node_closed(self, node: Node):
        """
        Called immediately after a node is added to the closed list.
        Override this to increment iteration counters or update constraints.
        """
        pass

    def _on_node_generated(self, node: Node):
        """
        Called immediately after a node is added or updated in the open list.
        Override this to tag nodes with the current generation iteration.
        """
        pass