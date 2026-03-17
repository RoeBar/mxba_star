from typing import Generator
from algorithms.MXA_Star.MxaStar import MxaStar
from core.data_structures.Node import Node


class MxaStarLE(MxaStar):
    """
    MXA* with Late Evaluation (Sensing).
    Inherits from MxaStar for the Oracle and Lazy Evaluation logic.
    Overrides search() to perform sensing ONLY when a node is popped for expansion,
    rather than when it is generated.
    """

    def search(self, vs: Node, vg: Node, start_g: int = 0) -> Generator:
        # 0. check that start/goal not wall
        if not self.are_start_and_goal_valid(vs, vg):
            yield {'cost': -1, 'path': [], 'status': 'INVALID_SCENARIO'}
            return
        # 1. Initialization
        self.start_g = start_g
        self.start_h = self.calc_h(vs, vg)
        self.init_stats()
        self.vs = vs
        self.vg = vg

        # 2. Setup start node
        self.vs.h = self.start_h
        self.vs.md = self.base_h_func_min_max(self.vs.position, self.vg.position)
        if self.vs.g is None:
            self.vs.g = 0
        self.add_to_open(self.vs)

        # 3. Main Loop
        while not self.open_list.is_empty():

            # This automatically handles Lazy Evaluation recalculations via MxaStar
            vn = self.get_next_expansion_node()

            if vn is None:
                break

            # --- YIELD STATE FOR GUI ---
            if self.visualize:
                yield {
                    'open_list': self.open_list,
                    'closed_list': self.closed_list,
                    'current_node': vn,
                    'path': None
                }

            # SENSING / LATE EVALUATION
            # We check if the node is a wall ONLY when we are about to expand it
            if self.is_wall(vn.position):
                # We hit a wall! 
                # add_to_close in MxaStar increments last_iteration, invalidating stale nodes!
                # We pass is_expended=False so we don't falsely inflate our expanded count.
                self.add_to_close(vn, is_expended=False)
                continue

            # 4. Goal Test
            if vn.position == self.vg.position:
                final_path = self.reconstruct_path(vn)

                final_state = {
                    'path': final_path,
                    'cost': vn.g
                }
                if self.visualize:
                    yield {
                        'open_list': self.open_list,
                        'closed_list': self.closed_list,
                        'current_node': vn,
                        'path': final_path,
                        'cost': vn.g
                    }
                return final_state

            # 5. Move to close (it is a valid free cell)
            self.add_to_close(vn)

            # 6. Expand
            for neighbor in self.get_neighbors(vn):
                # NO WALL CHECK HERE! (This is the core of Sensing / Late Eval)

                if neighbor.position in self.closed_list:
                    continue

                # Valid new neighbor (assuming it's free space for now)
                neighbor.h = self.calc_h(neighbor, self.vg)
                existing_node = self.open_list.get(neighbor.position)

                if not existing_node or neighbor.g < existing_node.g:
                    self.add_to_open(neighbor)

        # 7. Failure State
        failure_state = {
            'path': [],
            'cost': -1
        }

        if self.visualize:
            yield failure_state

        return failure_state