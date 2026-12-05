import math
from typing import Generator, Tuple
from algorithms.BidirectionalSearchAlgorithm import BidirectionalSearchAlgorithm
from algorithms.MXBA_Star.base.LowLevelMxbaStar import LowLevelMxbaStar
from core.data_structures.Node import Node
from core.data_structures.Open_list import Open_list
from core.debug.heuristic_watch import HeuristicWatch
from core.debug.admissibility_verifier import AdmissibilityVerifier


class MxbaStar(BidirectionalSearchAlgorithm):
    """
    MXBA* GC (Generation Collision Variant)
    Identical to MXBA* except check_collision is called at neighbor-generation
    time rather than at expansion time.
    """
    def __init__(self, grid, start_pos, goal_pos, dimensions: Tuple = None):
        super().__init__(grid, start_pos, goal_pos, dimensions)
        self.last_iteration_f = 0    # like in MXA* used to check (if, need to call calc_h)
        self.last_iteration_b = 0

        # calc_h cache per direction: position -> (wall_count, g, path_len).
        # See _cache_lookup for when an entry may be reused.
        self.cache_f = {}
        self.cache_b = {}

        self.latest_oracle_path = []
        self.latest_oracle_open_blocked = set()
        # (query_pos, query_g, reported_h) for the last oracle call that ran.
        self.latest_oracle_query = None
        self.h_drop_caption = None
        self.dimensions = dimensions

    def check_collision(self, node: Node,other_open:Open_list ,other_closed: dict) -> bool:
        """
        Only updates UP using closed-list g-values (proven optimal with consistent heuristics).
        Open-list g-values are tentative and can cause premature UP <= LB termination.
        """
        opp_node = other_closed.get(node.position)
        if not opp_node:
            opp_node = other_open.get(node.position)
        if opp_node:
            cost = node.g + opp_node.g
            if cost < self.UP:
                self.UP = cost
                self.meeting_node = node
                return True

        return False

    def decide_direction(self) -> int:
        """
        Abstract: Logic to choose which frontier to expand next.
        Returns 0 (Forward) or 1 (Backward).
        """
        return 1 if self.direction == 0 else 0

        # 1. Handle Empty Lists
        if self.open_f.is_empty(): return 1
        if self.open_b.is_empty(): return 0

        # 2. Lowest F-Score
        f_val = self.open_f.peek().f
        b_val = self.open_b.peek().f

        if f_val < b_val:
            return 0
        elif b_val < f_val:
            return 1

        # 3. Smallest Open List Size
        if len(self.open_f) < len(self.open_b):
            return 0
        elif len(self.open_b) < len(self.open_f):
            return 1

        # 4. Momentum (Keep current direction, default to Forward if starting)
        return 0 if self.direction == -1 else self.direction

    def add_to_open_dir(self, vn: Node, direction: int) -> None:
        super().add_to_open_dir(vn, direction)

    def add_to_close_dir(self, vn: Node, direction: int, is_expended: bool = True, check_opp_closed: bool = True):
        super().add_to_close_dir(vn, direction, is_expended, check_opp_closed)
        if is_expended:
            if direction == 0:
                self.last_iteration_f += 1
            else:
                self.last_iteration_b += 1

    def is_wall(self,position:Tuple[int, ...]) ->bool:
        """
        Overrides base is_wall to track when a NEW wall is discovered.
        If a new wall is found, both caches are invalidated.
        """
        was_known = position in self.sensing

        is_obstacle = super().is_wall(position)

        if is_obstacle and not was_known:
            self.last_iteration_f += 1
            self.last_iteration_b += 1

        return is_obstacle

    def _is_pruned_h(self, node: Node) -> bool:
        """True when the latest calc_h for node used a pruned oracle (raw path_len < 0)."""
        cache = self.cache_f if self.direction == 0 else self.cache_b
        entry = cache.get(node.position)
        if entry is None:
            return False
        wall_count, _, path_len = entry
        return wall_count == len(self.wall_list) and path_len < 0

    def _cache_lookup(self, cache: dict, v1: Node):
        """
        Return the cached h for v1, or None if the oracle must run again.

        An entry is reused only if no new wall was found and v1.g is not
        smaller than the g it was computed with. With open-as-wall, a smaller
        g can lower h, so the old value could be too high.
        """
        entry = cache.get(v1.position)
        if entry is None:
            return None
        wall_count, g_at_store, path_len = entry
        if wall_count != len(self.wall_list) or v1.g < g_at_store:
            return None
        if path_len <= 0 or path_len == math.inf:
            return None
        return path_len

    def _cache_store(self, cache: dict, v1: Node, path_len) -> None:
        """Store the raw oracle result (negative when pruned) with the g it was computed for."""
        cache[v1.position] = (len(self.wall_list), v1.g, path_len)

    def _bump_lazy_iteration(self) -> None:
        if self.direction == 0:
            self.last_iteration_f += 1
        else:
            self.last_iteration_b += 1
        self.lazy_switch += 1

    def _apply_pop_calc_h(self, candidate: Node, target_node: Node) -> None:
        """Apply calc_h result to a batch candidate at pop time."""
        result = self.calc_h(candidate, target_node)
        if isinstance(result, tuple):
            new_h, new_gap = result
            candidate.frontier_gap = new_gap
        else:
            new_h = result
        candidate.h = new_h
        candidate.f = candidate.g + new_h

    def get_next_expansion_node_multi_eval(self) -> Node | None:
        """
        Brute-force multi-evaluation node selection.

        Pops ALL nodes sharing the current minimum f-value, recomputes calc_h for
        each, walks candidates in tie-break order and returns the first with an
        exact (non-pruned) h. If every candidate in the batch is pruned, pushes
        all back and retries.
        """

        def _key(n: Node):
            gap = n.frontier_gap if n.frontier_gap is not None else math.inf
            return (n.f, gap, n.h)

        while True:
            self.update_direction_stats(self.decide_direction())

            curr_open, _, _, _ = self.get_lists(self.direction)
            if curr_open.is_empty():
                return None

            min_f = curr_open.peek().f
            candidates = []
            while not curr_open.is_empty() and curr_open.peek().f == min_f:
                candidates.append(curr_open.pop())

            if not candidates:
                return None

            target_node = Node(self.goal_pos) if self.direction == 0 else Node(self.start_pos)
            for c in candidates:
                self._apply_pop_calc_h(c, target_node)

            sorted_candidates = sorted(candidates, key=_key)
            winner = None
            for c in sorted_candidates:
                if not self._is_pruned_h(c):
                    if c.f == min_f:
                        winner = c
                        break

            if winner is None:
                for c in candidates:
                    self.add_to_open_dir(c, self.direction)
                self._bump_lazy_iteration()
                self.update_direction_stats(self.decide_direction())
                curr_open, _, _, _ = self.get_lists(self.direction)
                if curr_open.is_empty():
                    return None
                continue

            for c in candidates:
                if c is not winner:
                    self.add_to_open_dir(c, self.direction)

            last_iteration_dir = (
                self.last_iteration_f if self.direction == 0 else self.last_iteration_b
            )
            winner.generation_iteration = last_iteration_dir
            return winner

    def get_low_level(self):
        curr_open, curr_closed, opp_open, opp_closed = self.get_lists(self.direction)
        obstacles = set(curr_closed.keys()) | self.wall_list
        return self.with_deadline(
            LowLevelMxbaStar(
                self.grid, obstacles, curr_open, opp_open, opp_closed, self.dimensions
            )
        )

    def _watch_calc_context(self, v1: Node, source: str, oracle=None, oracle_result=None) -> None:
        """Stash calc_h context for the watched cell (no-op when not watching)."""
        if not HeuristicWatch.is_watching(v1.position):
            return
        _, _, opp_open, _ = self.get_lists(self.direction)
        HeuristicWatch.set_calc_context(
            source=source,
            direction=self.direction,
            wall_count=len(self.wall_list),
            iter_f=self.last_iteration_f,
            iter_b=self.last_iteration_b,
            oracle_result=oracle_result,
            collision=oracle._last_collision if oracle is not None else None,
            opp_at_watch=opp_open.get(v1.position),
        )

    @staticmethod
    def _assign_h(node: Node, new_h, reason: str) -> None:
        """Assign node.h while recording the change for the watched cell."""
        old_h = node.h
        node.h = new_h
        HeuristicWatch.on_h_assigned(node, old_h, new_h, reason)

    def calc_h(self, v1: Node,v2: Node) -> float:

        # If no walls known yet, use standard Manhattan
        if len(self.wall_list) == 0:
            self._watch_calc_context(v1, source="manhattan")
            return self.base_h_func_min_max(v1.position, v2.position)[0]

        if self.direction == 0:
            target_pos, cache = self.goal_pos, self.cache_f
        else:
            target_pos, cache = self.start_pos, self.cache_b

        cached_h = self._cache_lookup(cache, v1)
        if cached_h is not None:
            self._watch_calc_context(v1, source="cache")
            return cached_h

        curr_open, _, _, _ = self.get_lists(self.direction)
        next_best_node = curr_open.peek()
        pruning_bound = next_best_node.f if next_best_node is not None else math.inf
        # pruning_bound =  pruning_bound
        pruning_bound =  math.inf

        # Run search to find exact cost to goal from v1
        oracle = self.get_low_level()
        path_len , path = oracle.search(v1, v2, v1.g, pruning_bound)
        self._watch_calc_context(v1, source="oracle", oracle=oracle, oracle_result=path_len)

        # Update local stats from the sub-search
        self.local_generated += oracle.nodes_generated
        self.local_expanded += oracle.nodes_expanded
        self.local_walls += len(oracle.wall_list)

        self._cache_store(cache, v1, path_len)
        # Oracle may return [] when pruned (min_f) or unreachable; do not wipe a
        # drawable ghost from an earlier calc_h in the same expand_d neighbor loop.
        if len(path) >= 2:
            self.latest_oracle_path = path
        elif path_len == math.inf:
            self.latest_oracle_path = []

        # Handle pruning/infinity results
        if path_len < 0:
            path_len = path_len * -1

        self.latest_oracle_open_blocked = set(getattr(oracle, "open_blocked", set()))
        self.latest_oracle_query = (v1.position, v1.g, path_len)

        AdmissibilityVerifier.verify(
            position=v1.position,
            reported_h=path_len,
            target_pos=v2.position,
            direction=self.direction,
            wall_count=len(self.wall_list),
            source="oracle",
            oracle=oracle,
        )

        if path_len == math.inf:
            return math.inf

        return path_len

    def get_next_expansion_node(self) -> Node | None:
        """
        Picks direction, pops the best node, and verifies its heuristic.
        If the heuristic increases, it updates the node, pushes it back,
        and restarts the selection process.
        """

        # Pick initial direction and pop
        self.update_direction_stats(self.decide_direction())

        curr_open, _, _, _ = self.get_lists(self.direction)
        vn: Node = curr_open.pop()

        if vn is None:
            return None

        last_iteration_dir = self.last_iteration_f if self.direction == 0 else self.last_iteration_b
        done = (vn.generation_iteration == last_iteration_dir)

        while not done:
            curr_h = vn.h

            #  Target depends on direction!
            target_node = Node(self.goal_pos) if self.direction == 0 else Node(self.start_pos)
            new_h = self.calc_h(vn, target_node)

            # Case A: Path blocked (Inf)
            if new_h == math.inf:
                self._assign_h(vn, math.inf, reason="lazy_reeval")
                vn.f = math.inf
                self.generated_before.add(vn.position)
                self.add_to_open_dir(vn, self.direction)

                # Update the GLOBAL class counters
                if self.direction == 0:
                    self.last_iteration_f += 1
                else:
                    self.last_iteration_b += 1

                self.lazy_switch += 1

                # Re-pick direction and pop again
                self.update_direction_stats(self.decide_direction())
                curr_open, _, _, _ = self.get_lists(self.direction)
                last_iteration_dir = self.last_iteration_f if self.direction == 0 else self.last_iteration_b

                vn = curr_open.pop()
                if vn is None: return None
                done = (vn.generation_iteration == last_iteration_dir)

            # Case B: Heuristic Increased (found a wall/obstacle)
            elif curr_h < new_h:
                self._assign_h(vn, new_h, reason="lazy_reeval")
                vn.f = vn.g + vn.h
                self.add_to_open_dir(vn, self.direction)

                # Update the GLOBAL class counters
                if self.direction == 0:
                    self.last_iteration_f += 1
                else:
                    self.last_iteration_b += 1

                self.lazy_switch += 1

                # Re-pick direction and pop again
                self.update_direction_stats(self.decide_direction())
                curr_open, _, _, _ = self.get_lists(self.direction)
                last_iteration_dir = self.last_iteration_f if self.direction == 0 else self.last_iteration_b

                vn = curr_open.pop()
                if vn is None: return None
                done = (vn.generation_iteration == last_iteration_dir)

            else:
                # Case C: Heuristic consistent
                # Stamp the node with the fresh iteration so it is fully valid
                vn.generation_iteration = last_iteration_dir
                done = True

        return vn

    def expand_d(self, vn: Node, direction: int) -> None:
        """
        Expand `vn` in the given direction (0 = forward, 1 = backward).
        Generates neighbors, performs early sensor + collision checks,
        computes heuristics, and pushes valid neighbors onto the
        corresponding open list. The Generation-Collision variant calls
        `check_collision` at neighbor-generation time.

        Heuristics are computed for every free neighbor before any of them
        is inserted into open. Inserting mid-loop lets LowLevelMxbaStar's
        open-list pruning treat a sibling as a wall and falsely return h=inf.
        """
        curr_open, curr_closed, opp_open, opp_closed = self.get_lists(direction)
        target_pos = self.goal_pos if direction == 0 else self.start_pos

        # Pass 1: sense + calc_h for all free neighbors (no open inserts yet).
        candidates = []
        for neighbor in self.get_neighbors_dir(vn, direction):
            if self.is_wall(neighbor.position):
                continue

            target_node = Node(target_pos)
            self._assign_h(neighbor, self.calc_h(neighbor, target_node), reason="neighbor_gen")
            if direction == 0:
                neighbor.generation_iteration = self.last_iteration_f
            else:
                neighbor.generation_iteration = self.last_iteration_b
            candidates.append(neighbor)

        # Pass 2: prune and insert once every sibling has a stable h.
        for neighbor in candidates:
            if neighbor.g + neighbor.h >= self.UP:
                continue
            existing_in_open = curr_open.get(neighbor.position)
            if existing_in_open and neighbor.g >= existing_in_open.g:
                continue
            if self.assert_no_closed_reopen(curr_closed, neighbor, direction):
                continue

            self.check_collision(neighbor, opp_open, opp_closed)
            self.add_to_open_dir(neighbor, direction)

    def check_node_in_opp_closed(self, vn: Node, direction: int) -> bool:
        """
        Checks if the node is in the opposite closed list and updates UP if so.
        Returns True if a collision was found, False otherwise.
        """
        _, curr_closed, _, opp_closed = self.get_lists(direction)
        opp_node = opp_closed.get(vn.position)
        if opp_node:
            return True
        else:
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
        self._assign_h(self.vs, self.vs.md[0], reason="init")
        self.vs.generation_iteration = self.last_iteration_f
        self.add_to_open_dir(self.vs, direction=0)
        self.start_h = self.vs.h

        # 3. Setup Backward Start Node
        self.vg.g = 0
        self.vg.md = self.base_h_func_min_max(self.vg.position, self.vs.position)
        self._assign_h(self.vg, self.vg.md[0], reason="init")
        self.vg.generation_iteration = self.last_iteration_b
        self.add_to_open_dir(self.vg, direction=1)

        # Initial state yield: shows vs/vg in their open lists before any EXP
        if self.visualize:
            yield {
                'current_node': None,
                'path': None
            }
        self.UP = math.inf
        self.LB = 0
        # 4. Main Bidirectional Loop
        while not self.open_f.is_empty() and not self.open_b.is_empty():
            if self.UP <= self.LB:
                break
            vn = self.get_next_expansion_node()
            if vn is None:
                break
            if self.check_node_in_opp_closed(vn, direction=self.direction):
                # vn is closed by both sides. Stopping is valid only if UP <= LB with
                # the current LB (the loop-top check uses the previous iteration's LB).
                _, _, opp_open, _ = self.get_lists(self.direction)
                opp_best = opp_open.peek()
                lb_now = max(vn.f, opp_best.f if opp_best is not None else math.inf)
                if self.UP <= lb_now:
                    break
                raise Exception(
                    f"ALGORITHM ERROR: stop at {vn.position} (closed by both sides) before UP <= LB: "
                    f"dir={'F' if self.direction == 0 else 'B'}, g={vn.g}, f={vn.f}, "
                    f"UP={self.UP}, LB_now={lb_now}"
                )
            # 5. Expand Node
            self.add_to_close_dir(vn, self.direction)
            self.expand_d(vn, self.direction)

            #  Update Bound LB & Halt Check
            if not self.open_f.is_empty() and not self.open_b.is_empty():
                f_min_f = self.open_f.peek().f
                b_min_f = self.open_b.peek().f
                self.LB = max(f_min_f, b_min_f)

            # Yield AFTER full expansion: pop + all neighbors visible in one step
            if self.visualize:
                yield {
                    'current_node': vn,
                    'path': None
                }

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

        # Yield final path for GUI
        if self.visualize:
            yield final_state

        return final_state
