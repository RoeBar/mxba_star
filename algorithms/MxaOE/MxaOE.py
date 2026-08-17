from typing import Optional, Set, Tuple
import math

import numpy as np

from algorithms.MXA_Star.MxaStarLE import MxaStarLE
from algorithms.MxaOE.anisotropic_mrf import compute_mrf_probabilities
from core.data_structures.Node import Node


class MxaOE(MxaStarLE):
    def __init__(self, grid, start_pos, goal_pos, dimensions: Tuple = None):
        super().__init__(grid, start_pos, goal_pos, dimensions)
        self.num_of_times_visited_same_node = 0
        self.last_pos_visited: Optional[Tuple[int, ...]] = None
        self.empty_list: Set[Tuple[int, ...]] = set()
        self.prob_matrix: Optional[np.ndarray] = None

    def init_stats(self) -> None:
        super().init_stats()
        self.empty_list = set()
        self.prob_matrix = None

    def is_wall(self, position: Tuple) -> bool:
        already_sensed = position in self.sensing
        result = super().is_wall(position)
        if not already_sensed:
            if not result:
                self.empty_list.add(position)
            self.prob_matrix = None
        return result

    def get_prob_matrix(self) -> Optional[np.ndarray]:
        """Return the cached MRF probability matrix, recomputing if stale.

        OE path sensing is 2D-only; 3D maps skip MRF and return None.
        """
        if self.is_3d:
            return None
        if self.prob_matrix is None:
            walls = np.zeros((self.rows, self.cols), dtype=np.uint8)
            for row, col in self.wall_list:
                walls[row, col] = 1

            self.prob_matrix = compute_mrf_probabilities(walls)

            for row, col in self.empty_list:
                self.prob_matrix[row, col] = 0.0
            for row, col in self.wall_list:
                self.prob_matrix[row, col] = 1.0
        return self.prob_matrix

    def get_next_expansion_node(self) -> Node:
        vn: Node = self.open_list.pop()

        if self.is_wall(vn.position):
            return vn

        done = (vn.generation_iteration == self.last_iteration)

        while not done:
            old_h = vn.h
            new_h = self.calc_h(vn, self.vg)

            # Case A: Path blocked (Inf)
            if new_h == math.inf:
                vn.h = new_h
                vn.f = math.inf
                self.generated_before.add(vn.position)
                self.add_to_open(vn)  # this is for gui, will not inc stats
                self.last_iteration += 1
                vn = self.open_list.pop()
                self.lazy_switch += 1
            # Case B: Heuristic Increased (found a wall/obstacle)
            elif old_h < new_h:
                vn.h = new_h
                vn.f = vn.g + vn.h
                self.add_to_open(vn)
                vn = self.open_list.pop()
                self.lazy_switch += 1
            elif self.is_3d:
                # OE path sensing is 2D-only; fall back to MXA*-style expand
                done = True
            else:
                if self.last_pos_visited == vn.position:
                    self.num_of_times_visited_same_node += 1
                    if self.num_of_times_visited_same_node > 5:
                        return vn
                else:
                    self.num_of_times_visited_same_node = 1
                    self.last_pos_visited = vn.position

                path = self.latest_oracle_path
                prob_matrix = self.get_prob_matrix()

                wall_found = False
                for pos in path:
                    if pos == vn.position:
                        continue
                    r, c = pos
                    if prob_matrix is not None and prob_matrix[r, c] > 0.1:
                        if self.is_wall(pos):
                            self.add_to_open(vn)
                            vn = self.open_list.pop()
                            self.lazy_switch += 1
                            wall_found = True
                            break

                # Case C: Heuristic consistent (no blocking wall found along path)
                if not wall_found:
                    done = True
        return vn
