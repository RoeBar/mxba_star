import math
from typing import Generator, List, Tuple

from algorithms.MXBAE_Star.MXBAE_LL2.high_level_node_ll2 import HighLevelNodeLL2
from algorithms.MXBAE_Star.MxbaeStar import MxbaeStar
from algorithms.MXBAE_Star.MXBAE_LL2.low_level_mxbae_ll2 import LowLevelMxbaeLL2
from core.data_structures.Node import Node


class MxbaeLL2(MxbaeStar):
    """
    MXBAE-LL2:
    - Low-level collides only with opposing closed list.
    - Low-level tie-breaker is f ASC then h DESC (isolated in low-level node).
    - High-level keeps its own queue, with tie support through frontier_gap.
    """

    def __init__(self, grid, start_pos, goal_pos, dimensions: Tuple = None):
        super().__init__(grid, start_pos, goal_pos, dimensions)

    def get_neighbors_dir(self, vn: HighLevelNodeLL2, direction: int) -> List[HighLevelNodeLL2]:
        neighbors: List[HighLevelNodeLL2] = []

        if direction == 0:
            target_pos = self.goal_pos
            last_iteration_dir = self.last_iteration_f
        else:
            target_pos = self.start_pos
            last_iteration_dir = self.last_iteration_b

        if self.is_3d:
            x, y, z = vn.position
            directions = [(-1, 0, 0), (1, 0, 0), (0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1)]
            for dx, dy, dz in directions:
                nx, ny, nz = x + dx, y + dy, z + dz
                if 0 <= nx < self.cols and 0 <= ny < self.rows and 0 <= nz < self.depth:
                    new_pos = (nx, ny, nz)
                    node = HighLevelNodeLL2(new_pos, parent=vn, generation_iteration=last_iteration_dir)
                    node.g = vn.g + 1
                    node.md = self.base_h_func_min_max(new_pos, target_pos)
                    neighbors.append(node)
        else:
            r, c = vn.position
            directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]
            for dr, dc in directions:
                nr, nc = r + dr, c + dc
                if 0 <= nr < self.rows and 0 <= nc < self.cols:
                    new_pos = (nr, nc)
                    node = HighLevelNodeLL2(new_pos, parent=vn, generation_iteration=last_iteration_dir)
                    node.g = vn.g + 1
                    node.md = self.base_h_func_min_max(new_pos, target_pos)
                    neighbors.append(node)

        return neighbors

    def get_low_level(self):
        curr_open, curr_closed, opp_open, opp_closed = self.get_lists(self.direction)
        obstacles = set(curr_closed.keys()) | self.wall_list
        return LowLevelMxbaeLL2(
            self.grid,
            obstacles,
            curr_open,
            opp_open,
            opp_closed,
            self.dimensions,
        )

    def calc_h(self, v1: Node, v2: Node) -> float:
        if len(self.wall_list) == 0:
            v1.frontier_gap = 0
            return self.base_h_func_min_max(v1.position, v2.position)[0]

        curr_open, _, _, _ = self.get_lists(self.direction)
        next_best_node = curr_open.peek()
        pruning_bound = next_best_node.f if next_best_node is not None else math.inf

        oracle = self.get_low_level()
        path_len, gap, path = oracle.search(v1, v2, v1.g, pruning_bound)

        self.local_generated += oracle.nodes_generated
        self.local_expanded += oracle.nodes_expanded
        self.local_walls += len(oracle.wall_list)

        if len(path) >= 2:
            self.latest_oracle_path = path
        elif path_len == math.inf:
            self.latest_oracle_path = []

        if path_len < 0:
            path_len = path_len * -1
            gap = math.inf

        if path_len == math.inf:
            v1.frontier_gap = math.inf
            return math.inf

        v1.frontier_gap = gap
        return path_len

    def get_next_expansion_node(self) -> Node | None:
        self.update_direction_stats(self.decide_direction())
        curr_open, _, _, _ = self.get_lists(self.direction)
        vn: Node = curr_open.pop()

        if vn is None:
            return None

        last_iteration_dir = self.last_iteration_f if self.direction == 0 else self.last_iteration_b
        done = vn.generation_iteration == last_iteration_dir

        while not done:
            curr_h = vn.h
            target_node = HighLevelNodeLL2(self.goal_pos) if self.direction == 0 else HighLevelNodeLL2(self.start_pos)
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
                self.update_direction_stats(self.decide_direction())
                curr_open, _, _, _ = self.get_lists(self.direction)
                last_iteration_dir = self.last_iteration_f if self.direction == 0 else self.last_iteration_b
                vn = curr_open.pop()
                if vn is None:
                    return None
                done = vn.generation_iteration == last_iteration_dir
            elif curr_h < new_h:
                vn.h = new_h
                vn.f = vn.g + vn.h
                self.add_to_open_dir(vn, self.direction)

                if self.direction == 0:
                    self.last_iteration_f += 1
                else:
                    self.last_iteration_b += 1

                self.lazy_switch += 1
                self.update_direction_stats(self.decide_direction())
                curr_open, _, _, _ = self.get_lists(self.direction)
                last_iteration_dir = self.last_iteration_f if self.direction == 0 else self.last_iteration_b
                vn = curr_open.pop()
                if vn is None:
                    return None
                done = vn.generation_iteration == last_iteration_dir
            else:
                vn.generation_iteration = last_iteration_dir
                done = True

        return vn

    def search(self, vs: Node, vg: Node, start_g: int = 0) -> Generator:
        self.init_stats()
        self.start_g = start_g
        self.vs = HighLevelNodeLL2(vs.position)
        self.vg = HighLevelNodeLL2(vg.position)

        self.vs.g = 0
        self.vs.md = self.base_h_func_min_max(self.vs.position, self.vg.position)
        self.vs.h = self.vs.md[0]
        self.vs.frontier_gap = 0
        self.vs.generation_iteration = self.last_iteration_f
        self.add_to_open_dir(self.vs, direction=0)
        self.start_h = self.vs.h

        self.vg.g = 0
        self.vg.md = self.base_h_func_min_max(self.vg.position, self.vs.position)
        self.vg.h = self.vg.md[0]
        self.vg.frontier_gap = 0
        self.vg.generation_iteration = self.last_iteration_b
        self.add_to_open_dir(self.vg, direction=1)

        if self.visualize:
            yield {"current_node": None, "path": None}

        self.UP = math.inf
        self.LB = 0
        while not self.open_f.is_empty() and not self.open_b.is_empty():
            if self.UP <= self.LB:
                break
            vn = self.get_next_expansion_node()
            if vn is None:
                break
            self.add_to_close_dir(vn, self.direction)
            self.expand_d(vn, self.direction)

            if not self.open_f.is_empty() and not self.open_b.is_empty():
                f_min_f = self.open_f.peek().f
                b_min_f = self.open_b.peek().f
                self.LB = max(f_min_f, b_min_f)

            if self.visualize:
                yield {"current_node": vn, "path": None}

        if self.UP < math.inf:
            final_path = self.merge_paths()
            final_state = {"path": final_path, "cost": self.UP}
        else:
            final_state = {"path": [], "cost": -1}

        if self.visualize:
            yield final_state
        return final_state
