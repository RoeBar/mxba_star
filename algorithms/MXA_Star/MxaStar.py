from typing import Generator, List, Tuple
import time
import math
from algorithms.AStar import AStar
from core.data_structures.Node import Node
from algorithms.MXA_Star.LowLevelSearch import LowLevelSearch
class MxaStar(AStar):
    def __init__(self, grid, start_pos, goal_pos, dimensions: Tuple = None):
        super().__init__(grid, start_pos, goal_pos, dimensions)
        # Tracks the iteration of the search (used to invalidate cached h-values)
        self.last_iteration = 0
        # Cache for heuristic values: {position: (wall_count_at_calc_time, h_value)}
        self.h_updated = {}
        self.latest_oracle_path: List[Tuple[int, ...]] = []
        self.dimensions = dimensions
    def calc_h(self, v1: Node, v2: Node) -> int:
        # If no walls known yet, use standard Manhattan
        if len(self.wall_list) == 0:
            return self.base_h_func_min_max(v1.position,v2.position)[0]

        # Check cache: if we already calculated h for this node with the current set of walls
        if v1.position in self.h_updated and \
                self.h_updated[v1.position][0] == len(self.wall_list) and \
                self.h_updated[v1.position][1] > 0 and \
                self.h_updated[v1.position][1] != math.inf:
            return self.h_updated[v1.position][1]

        # Run search to find exact cost to goal from v1
        oracle = self.get_low_level()
        next_best_node = self.open_list.peek()
        pruning_bound = next_best_node.f if next_best_node is not None else math.inf
        path_len, path = oracle.search(Node(v1.position), v2, v1.g, pruning_bound)

        # Update local stats from the sub-search
        self.local_generated += oracle.nodes_generated
        self.local_expanded += oracle.nodes_expanded
        self.local_walls += len(oracle.wall_list)

        # Cache the result
        self.h_updated[v1.position] = (len(self.wall_list), path_len)
        self.latest_oracle_path = path

        # Handle pruning/infinity results
        if path_len < 0:
            path_len = path_len * -1
        if path_len == math.inf:
            return math.inf

        return path_len
    def get_next_expansion_node(self) -> Node:
        vn: Node = self.open_list.pop()

        done = (vn.generation_iteration == self.last_iteration)

        while not done:
            curr_h = vn.h
            new_h = self.calc_h(vn, self.vg)

            # Case A: Path blocked (Inf)
            if new_h == math.inf:
                vn.h = new_h
                vn.f = math.inf
                self.generated_before.add(vn.position)
                self.add_to_open(vn) # this is for gui, will not inc stats
                self.last_iteration += 1
                vn = self.open_list.pop()
                self.lazy_switch += 1
            # Case B: Heuristic Increased (found a wall/obstacle)
            elif curr_h < new_h:
                vn.h = new_h
                vn.f = vn.g + vn.h
                self.add_to_open(vn)
                vn = self.open_list.pop()
                self.lazy_switch += 1
            else:
                # Case C: Heuristic consistent
                done = True
        return vn

    def search(self, vs: Node, vg: Node, start_g: int = 0) -> Generator:
        self.start_h = self.base_h_func_min_max(vs.position,vg.position)[0]
        vs = Node(vs.position)
        vg = Node(vg.position)
        return super().search(vs, vg, start_g)

    def add_to_open(self,vn:Node) ->None:
        super().add_to_open(vn)

    def add_to_close(self,vn:Node , is_expended:bool=True) ->None:
        super().add_to_close(vn,is_expended)
        self.last_iteration += 1

    def get_low_level(self):
        obstacles = set(self.closed_list.keys()) | self.wall_list
        return self.with_deadline(
            LowLevelSearch(self.grid, obstacles, self.open_list, self.dimensions)
        )