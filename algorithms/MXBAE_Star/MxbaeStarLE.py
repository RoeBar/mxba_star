import math
from typing import Generator, Tuple
from algorithms.MXBAE_Star.MxbaeStar import MxbaeStar
from core.data_structures.Node import Node
from core.data_structures.Open_list import Open_list

class MxbaeStarLE(MxbaeStar):
    """
    MXBAE* with Late Evaluation (Sensing).
    Inherits from MxbaeStar for the Oracle and bidirectional logic.
    Overrides search() to perform sensing ONLY when a node is popped for expansion,
    rather than when it is generated as a neighbor.
    Checks collision at both expansion and generation time.
    """

    def get_next_expansion_node(self) -> Node | None:
        """
        Override: defers UP <= LB termination to the search loop so that
        generation-time collisions cannot cause premature termination.
        The search loop checks UP <= LB only after the expansion-time
        collision has had a chance to improve UP.
        """
        if not self.open_f.is_empty() and not self.open_b.is_empty():
            f_min_f = self.open_f.peek().f
            b_min_f = self.open_b.peek().f
            self.LB = max(f_min_f, b_min_f)

        self.direction = self.decide_direction()
        self.update_direction_stats(self.direction)

        curr_open, _, _, _ = self.get_lists(self.direction)
        vn: Node = curr_open.pop()

        if vn is None:
            return None

        last_iteration_dir = self.last_iteration_f if self.direction == 0 else self.last_iteration_b
        done = (vn.generation_iteration == last_iteration_dir)

        while not done:
            curr_h = vn.h

            target_node = Node(self.goal_pos) if self.direction == 0 else Node(self.start_pos)
            new_h = self.calc_h(vn, target_node)

            if new_h == math.inf:
                vn.h = math.inf
                vn.f = math.inf
                self.generated_before.add(vn.position)
                self.add_to_open_dir(vn, self.direction)

                if self.direction == 0:
                    self.last_iteration_f += 1
                else:
                    self.last_iteration_b += 1

                self.lazy_switch += 1

                self.direction = self.decide_direction()
                self.update_direction_stats(self.direction)
                curr_open, _, _, _ = self.get_lists(self.direction)
                last_iteration_dir = self.last_iteration_f if self.direction == 0 else self.last_iteration_b

                vn = curr_open.pop()
                if vn is None: return None
                done = (vn.generation_iteration == last_iteration_dir)

            elif curr_h < new_h:
                vn.h = new_h
                vn.f = vn.g + vn.h
                self.add_to_open_dir(vn, self.direction)

                if self.direction == 0:
                    self.last_iteration_f += 1
                else:
                    self.last_iteration_b += 1

                self.lazy_switch += 1

                self.direction = self.decide_direction()
                self.update_direction_stats(self.direction)
                curr_open, _, _, _ = self.get_lists(self.direction)
                last_iteration_dir = self.last_iteration_f if self.direction == 0 else self.last_iteration_b

                vn = curr_open.pop()
                if vn is None: return None
                done = (vn.generation_iteration == last_iteration_dir)

            else:
                vn.generation_iteration = last_iteration_dir
                done = True

        return vn

    def check_collision(self, node: Node, other_open: Open_list, other_closed: dict) -> bool:
        """
        Only updates UP using closed-list g-values (proven optimal with consistent heuristics).
        Rejects wall positions — they are in closed (for GUI) but not valid meeting points.
        """
        if node.position in self.wall_list:
            return False

        opp_node = other_closed.get(node.position)

        if opp_node and opp_node.position not in self.wall_list:
            cost = node.g + opp_node.g
            if cost < self.UP:
                self.UP = cost
                self.meeting_node = node
                return True

        return False

    def search(self, vs: Node, vg: Node, start_g: int = 0) -> Generator:
        # 1. Initialize stats and bidirectional structures
        self.init_stats()
        self.start_g = start_g
        self.vs = Node(vs.position)
        self.vg = Node(vg.position)

        # 2. Setup Forward Start Node
        self.vs.g = 0
        self.vs.md = self.base_h_func_min_max(self.vs.position, self.vg.position)
        self.vs.h = self.vs.md[0]
        self.vs.generation_iteration = self.last_iteration_f
        self.add_to_open_dir(self.vs, direction=0)
        self.start_h = self.vs.h

        # 3. Setup Backward Start Node
        self.vg.g = 0
        self.vg.md = self.base_h_func_min_max(self.vg.position, self.vs.position)
        self.vg.h = self.vg.md[0]
        self.vg.generation_iteration = self.last_iteration_b
        self.add_to_open_dir(self.vg, direction=1)

        # 4. Main Bidirectional Loop
        while not self.open_f.is_empty() and not self.open_b.is_empty():

            vn = self.get_next_expansion_node()

            if self.visualize:
                yield {
                    'current_node': vn,
                    'path': None
                }

            if vn is None:
                break

            # LATE EVALUATION: sense the wall only at expansion time
            if self.is_wall(vn.position):
                self.add_to_close_dir(vn, self.direction, is_expended=False)
                continue

            curr_open, curr_closed, opp_open, opp_closed = self.get_lists(self.direction)

            # Expansion-time collision: may improve UP set by earlier gen-time collisions
            self.check_collision(vn, opp_open, opp_closed)
            vn_in_opp = vn.position in opp_closed and vn.position not in self.wall_list
            if vn_in_opp:
                if self.UP <= self.LB:
                    break
                continue
            # 5. Expand Node
            self.add_to_close_dir(vn, self.direction)

            # 6. Generate Neighbors — NO is_wall check here (LE defers to expansion)
            for neighbor in self.get_neighbors_dir(vn, self.direction):
                if neighbor.position in curr_closed:
                    continue
                # COLLISION CHECK AT GENERATION TIME
                self.check_collision(neighbor, opp_open, opp_closed)
                # calculate heuristic for the neighbor (depends on direction)
                target_node = Node(self.goal_pos) if self.direction == 0 else Node(self.start_pos)
                neighbor.h = self.calc_h(neighbor, target_node)
                # Stamp with the freshest iteration counter
                if self.direction == 0:
                    neighbor.generation_iteration = self.last_iteration_f
                else:
                    neighbor.generation_iteration = self.last_iteration_b
                if neighbor.g + neighbor.h >= self.UP:
                    continue
                existing_in_open = curr_open.get(neighbor.position)
                if existing_in_open and neighbor.g >= existing_in_open.g:
                    continue
                self.add_to_open_dir(neighbor, self.direction)

        # 7. Search Complete - Format Output
        if self.UP < math.inf:
            final_path = self.merge_paths()
            final_state = {
                'path': final_path,
                'cost': self.UP
            }
        else:
            final_state = {
                'path': [],
                'cost': -1
            }

        if self.visualize:
            yield final_state

        return final_state

