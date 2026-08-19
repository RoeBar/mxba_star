from typing import Dict, Optional, Set, Tuple, Union

import numpy as np

from algorithms.MxaOE.anisotropic_mrf import (
    compute_mrf_probabilities,
    compute_mrf_probabilities_3d,
)
from core.data_structures.Node import Node

# 2D: dense (rows, cols) float array. 3D: sparse {(x, y, z): prob} dict,
# where absent positions mean probability 0.
ProbField = Union[np.ndarray, Dict[Tuple[int, ...], float]]

PROB_PROBE_THRESHOLD = 0.1
MAX_REVISITS_SAME_NODE = 5


class MxbaOEMixin:
    """
    Oracle-Evaluation (OE) mixin for the bidirectional MXBA* MultiEval LE
    variants: the anisotropic-MRF mechanism of MxaOE ported to MXBA*.

    Must be listed FIRST in the bases of any concrete class so that
    get_next_expansion_node / is_wall / _apply_pop_calc_h resolve here while
    calc_h, expand_d and search keep coming from the MXBA* LE chain.

    Two additions over plain LE:
      1. MRF bookkeeping - sensed-free cells are tracked in `empty_list` and a
         wall-probability field is cached until new sensing invalidates it.
      2. Oracle-path probing - once the multi-eval batch produces a winner, the
         cells along its oracle path with a high wall probability are sensed. A
         newly discovered wall invalidates the winner (both directions' lazy
         iteration counters are bumped by MxbaStar.is_wall), so the node is
         pushed back and the batch is re-evaluated.
    """

    def __init__(self, grid, start_pos, goal_pos, dimensions: Tuple = None):
        super().__init__(grid, start_pos, goal_pos, dimensions)
        self.num_of_times_visited_same_node = 0
        # (position, direction) of the last node the probe loop looked at.
        self.last_pos_visited: Optional[Tuple[Tuple[int, ...], int]] = None
        self.empty_list: Set[Tuple[int, ...]] = set()
        self.prob_matrix: Optional[ProbField] = None

    def init_stats(self) -> None:
        super().init_stats()
        self.empty_list = set()
        self.prob_matrix = None
        self.num_of_times_visited_same_node = 0
        self.last_pos_visited = None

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

    def _apply_pop_calc_h(self, candidate: Node, target_node: Node) -> None:
        """Apply calc_h to a batch candidate and snapshot its oracle path.

        calc_h runs for every candidate in the min-f batch, so by the time a
        winner is picked self.latest_oracle_path belongs to whichever candidate
        was evaluated last. Attaching the path to the node it was computed for
        keeps the probe loop aimed at the winner's own path.
        """
        super()._apply_pop_calc_h(candidate, target_node)
        path = self.latest_oracle_path
        if path and candidate.position in (path[0], path[-1]):
            candidate.oracle_path = path
        else:
            candidate.oracle_path = None

    def get_next_expansion_node(self) -> Node | None:
        while True:
            vn = self.get_next_expansion_node_multi_eval()
            if vn is None:
                return None

            # A sensed wall is handled by MxbaStarLE.search(), which closes it
            # without inflating the expansion stats.
            if self.is_wall(vn.position):
                return vn

            # The guard is keyed per frontier: decide_direction() flips on every
            # selector call, so a plain position comparison would never see two
            # consecutive visits to the same cell.
            visit_key = (vn.position, self.direction)
            if self.last_pos_visited == visit_key:
                self.num_of_times_visited_same_node += 1
                if self.num_of_times_visited_same_node > MAX_REVISITS_SAME_NODE:
                    return vn
            else:
                self.num_of_times_visited_same_node = 1
                self.last_pos_visited = visit_key

            path = getattr(vn, "oracle_path", None) or self.latest_oracle_path
            prob_field = self.get_prob_matrix()

            wall_found = False
            for pos in path:
                # Only unsensed cells are probed: an already known wall is
                # already part of the Oracle's obstacle set, so re-reporting it
                # would push vn back forever without changing any heuristic.
                if pos == vn.position or pos in self.sensing:
                    continue
                if prob_field is not None and self.get_prob(pos, prob_field) > PROB_PROBE_THRESHOLD:
                    if self.is_wall(pos):
                        self.add_to_open_dir(vn, self.direction)
                        self.lazy_switch += 1
                        wall_found = True
                        break

            if not wall_found:
                return vn
