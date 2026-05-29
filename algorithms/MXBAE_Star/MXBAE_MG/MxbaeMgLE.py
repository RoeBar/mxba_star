import math
from typing import Generator, Tuple

from algorithms.MXBAE_Star.MXBAE_MG.MxbaeMG import MxbaeMG
from core.data_structures.Node import Node
from core.data_structures.Open_list import Open_list


class MxbaeMgLE(MxbaeMG):
    """
    MXBAE* MG with Late Evaluation (LE).

    Defers is_wall sensing to expansion time. Neighbor generation skips only
    cells already in wall_list (no sensing). Inherits Manhattan-gap heuristics
    and lazy heuristic re-evaluation from MxbaeMG.
    """

    def check_collision(self, node: Node,other_closed: dict) -> bool:
        """
        Only updates UP using closed-list g-values (proven optimal with consistent heuristics).
        Open-list g-values are tentative and can cause premature UP <= LB termination.
        """
        if node.position in self.wall_list:
            return False
        if self.is_wall(node.position):
            self.add_to_close_dir(node, self.direction, is_expended=False)
            return False
        opp_node = other_closed.get(node.position)
        if opp_node:
            cost = node.g + opp_node.g
            if cost < self.UP:
                self.UP = cost
                self.meeting_node = node
                return True

        return False

    def expand_d(self, vn: Node, direction: int) -> None:
        """
        Expand `vn` without sensing neighbors. Known walls are skipped via
        wall_list only. check_collision still runs at generation time (GC).
        """
        curr_open, curr_closed, opp_open, opp_closed = self.get_lists(direction)
        target_pos = self.goal_pos if direction == 0 else self.start_pos

        for neighbor in self.get_neighbors_dir(vn, direction):
            if neighbor.position in self.wall_list:
                continue
            if neighbor.position in curr_closed:
                continue
            target_node = Node(target_pos)
            neighbor_h, m_gap = self.calc_h(neighbor, target_node)
            neighbor.h = neighbor_h
            neighbor.frontier_gap = m_gap
            if direction == 0:
                neighbor.generation_iteration = self.last_iteration_f
            else:
                neighbor.generation_iteration = self.last_iteration_b

            if neighbor.g + neighbor.h >= self.UP:
                continue

            existing_in_open = curr_open.get(neighbor.position)
            if existing_in_open and neighbor.g >= existing_in_open.g:
                continue
            existing_in_closed = curr_closed.get(neighbor.position)
            if existing_in_closed and neighbor.g >= existing_in_closed.g:
                continue

            self.check_collision(neighbor, opp_closed)
            self.add_to_open_dir(neighbor, direction)

    def search(self, vs: Node, vg: Node, start_g: int = 0) -> Generator:
        self.init_stats()
        self.start_g = start_g
        self.vs = Node(vs.position)
        self.vg = Node(vg.position)

        self.vs.g = 0
        self.vs.md = self.base_h_func_min_max(self.vs.position, self.vg.position)
        self.vs.h = self.vs.md[0]
        self.vs.generation_iteration = self.last_iteration_f
        self.add_to_open_dir(self.vs, direction=0)
        self.start_h = self.vs.h

        self.vg.g = 0
        self.vg.md = self.base_h_func_min_max(self.vg.position, self.vs.position)
        self.vg.h = self.vg.md[0]
        self.vg.generation_iteration = self.last_iteration_b
        self.add_to_open_dir(self.vg, direction=1)

        if self.visualize:
            yield {
                'current_node': None,
                'path': None
            }
        self.UP = math.inf
        self.LB = 0
        while not self.open_f.is_empty() and not self.open_b.is_empty():
            if self.UP <= self.LB:
                break
            vn = self.get_next_expansion_node()
            if vn is None:
                break

            if self.is_wall(vn.position):
                self.add_to_close_dir(vn, self.direction, is_expended=False)
                if self.visualize:
                    yield {
                        'current_node': vn,
                        'path': None
                    }
                continue

            self.add_to_close_dir(vn, self.direction)
            self.expand_d(vn, self.direction)

            if not self.open_f.is_empty() and not self.open_b.is_empty():
                f_min_f = self.open_f.peek().f
                b_min_f = self.open_b.peek().f
                self.LB = max(f_min_f, b_min_f)

            if self.visualize:
                yield {
                    'current_node': vn,
                    'path': None
                }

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


class MxbaeMGFullOpenLE(MxbaeMgLE):
    def __init__(self, grid, start_pos, goal_pos, dimensions: Tuple = None):
        super().__init__(grid, start_pos, goal_pos, dimensions, opposing_gap_use_full_open=True)
