from typing import Dict, Optional, Set, Tuple, Union
import math

import numpy as np

from algorithms.MxaOE.anisotropic_mrf import (
    compute_mrf_probabilities,
    compute_mrf_probabilities_3d,
)
from core.data_structures.Node import Node

# 2D: dense (rows, cols) float array. 3D: sparse {(x, y, z): prob} dict,
# where absent positions mean probability 0.
ProbField = Union[np.ndarray, Dict[Tuple[int, ...], float]]


class MxaOEMixin:
    """Oracle-evaluation (MRF probing along the oracle path) for MXA*.

    LE closes a popped wall in search(); eager sensing never puts a wall in OPEN.
    """

    SENSE_POPPED_NODE: bool = True

    def __init__(self, grid, start_pos, goal_pos, dimensions: Tuple = None):
        super().__init__(grid, start_pos, goal_pos, dimensions)
        self.num_of_times_visited_same_node = 0
        self.last_pos_visited: Optional[Tuple[int, ...]] = None
        self.empty_list: Set[Tuple[int, ...]] = set()
        self.prob_matrix: Optional[ProbField] = None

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

    def get_prob_matrix(self) -> Optional[ProbField]:
        """Return the cached MRF probability field, recomputing if stale.

        2D: dense (rows, cols) array. 3D: sparse {(x, y, z): prob} dict.
        """
        if self.prob_matrix is None:
            if self.is_3d:
                field = compute_mrf_probabilities_3d(
                    self.wall_list, (self.cols, self.rows, self.depth)
                )
                for pos in self.empty_list:
                    field[pos] = 0.0
                for pos in self.wall_list:
                    field[pos] = 1.0
                self.prob_matrix = field
            else:
                walls = np.zeros((self.rows, self.cols), dtype=np.uint8)
                for row, col in self.wall_list:
                    walls[row, col] = 1

                self.prob_matrix = compute_mrf_probabilities(walls)

                for row, col in self.empty_list:
                    self.prob_matrix[row, col] = 0.0
                for row, col in self.wall_list:
                    self.prob_matrix[row, col] = 1.0
        return self.prob_matrix

    def get_prob(self, pos: Tuple[int, ...], field: Optional[ProbField] = None) -> float:
        """Read the wall probability for pos from field (or the cached one).

        Accepting an explicit field preserves the existing loop semantics:
        the caller keeps using the snapshot it captured even after is_wall()
        invalidates the cache mid-iteration.
        """
        if field is None:
            field = self.get_prob_matrix()
        if self.is_3d:
            return field.get(pos, 0.0)
        return float(field[pos[0], pos[1]])

    def get_next_expansion_node(self) -> Node:
        vn: Node = self.open_list.pop()

        if self.SENSE_POPPED_NODE and self.is_wall(vn.position):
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
                    if prob_matrix is not None and self.get_prob(pos, prob_matrix) > 0.1:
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
