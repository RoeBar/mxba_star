from typing import Generator
from algorithms.SearchAlgorithm import SearchAlgorithm
from core.data_structures.Node import Node

class AStar(SearchAlgorithm):
    """
    Standard A* Implementation.
    Inherits grid management and neighbor generation from SearchAlgorithm.
    """

    def calc_h(self, v1: Node, v2: Node) -> int:
        v1_pos, v2_pos = v1.position, v2.position
        if self.is_3d:
            return abs(v1_pos[0] - v2_pos[0]) + abs(v1_pos[1] - v2_pos[1]) + abs(v1_pos[2] - v2_pos[2])
        else:
            return abs(v1_pos[0] - v2_pos[0]) + abs(v1_pos[1] - v2_pos[1])

    def get_next_expansion_node(self) -> Node:
       return self.open_list.pop()  # open list data structure make sure to pop best node + valid

    def search(self, vs: Node, vg: Node, start_g: int = 0) -> Generator:
        # check that start/goal not wall
        if not self.are_start_and_goal_valid(vs, vg):
            yield {'cost': -1, 'path': [], 'status': 'INVALID_SCENARIO'}
            return
        # 1. init
        self.start_g = start_g
        self.start_h = self.calc_h(vs,vg)
        self.init_stats()
        self.vs = vs
        self.vg = vg

        # 2. Setup start node
        self.vs.h = self.start_h
        self.vs.md = self.base_h_func_min_max(self.vs.position, self.vg.position)
        if self.vs.g is None:
            self.vs.g=0
        self.add_to_open(self.vs)

        # 3. Main Loop
        while not self.open_list.is_empty():

            vn = self.get_next_expansion_node()
            # --- YIELD STATE FOR GUI ---
            if self.visualize:
                yield {
                    'open_list': self.open_list,
                    'closed_list': self.closed_list,
                    'current_node': vn,
                    'path': None
                }
            # If open list is empty when pop, then no path
            if vn is None:
                break
            # 4. Goal Test
            if vn.position == self.vg.position:
                final_path = self.reconstruct_path(vn)

                final_state = {
                    'path': final_path,
                    'cost': vn.g
                }
                # Yield final state with path for GUI
                if self.visualize:
                    yield {
                        'open_list': self.open_list,
                        'closed_list': self.closed_list,
                        'current_node': vn,
                        'path': final_path,
                        'cost': vn.g
                    }

                # Return final state for FastRunner
                return final_state
            # 5. move to close this node will exp
            self.add_to_close(vn)
            # 6. Expand
            for neighbor in self.get_neighbors(vn):
                if self.is_wall(neighbor.position):
                    continue
                if neighbor.position in self.closed_list:
                    continue
                # valid new neighbor
                neighbor.h = self.calc_h(neighbor,self.vg)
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