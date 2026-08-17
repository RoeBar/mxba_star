import math
from typing import Generator
from algorithms.MXBAE_Star.MxbaeStar import MxbaeStar
from core.data_structures.Node import Node
from core.data_structures.Open_list import Open_list


class MxbaeStarLE(MxbaeStar):
    """
    MXBAE* LE (Late-Evaluation / Sensing Variant).

    Inherits all bidirectional logic from MxbaeStar. The only difference is WHEN
    a cell is sensed for obstacle status:
      - MxbaeStar (GC) calls is_wall on every generated neighbor (in expand_d).
      - MxbaeStarLE defers sensing: is_wall is called only when a node is popped
        for expansion (in search) and when an improving collision is found
        (in check_collision).

    calc_h is still evaluated at neighbor-generation time, exactly like the
    unidirectional MxaStarLE.
    """

    def check_collision(self, node: Node, other_open: Open_list, other_closed: dict) -> bool:
        """
        LE collision: only commit an improving UP update once the meeting cell is
        confirmed free. In LE the meeting cell may be unsensed (opp_node came
        from the opposite open list) or even a wall recorded in the opposite
        closed list (LE stores sensed walls via add_to_close_dir is_expended=False).
        A single is_wall gate on node.position handles both cases; if the cell was
        already sensed free at expansion it is a cached lookup (no extra cost).
        """
        opp_node = other_closed.get(node.position)
        if not opp_node:
            opp_node = other_open.get(node.position)
        if opp_node:
            cost = node.g + opp_node.g
            if cost < self.UP:
                if self.is_wall(node.position):
                    return False
                self.UP = cost
                self.meeting_node = node
                return True

        return False

    def expand_d(self, vn: Node, direction: int) -> None:
        """
        Expand `vn` in the given direction (0 = forward, 1 = backward).
        Identical to MxbaeStar.expand_d except the is_wall sensing check on each
        neighbor is removed (deferred to expansion time in search()).

        Heuristics are computed for every candidate neighbor before any of them
        is inserted into open. Inserting mid-loop lets LowLevelMxbaeStar's
        open-list pruning treat a sibling as a wall and falsely return h=inf.
        """
        curr_open, curr_closed, opp_open, opp_closed = self.get_lists(direction)
        target_pos = self.goal_pos if direction == 0 else self.start_pos

        # Pass 1: calc_h for all non-closed neighbors (no open inserts yet).
        candidates = []
        for neighbor in self.get_neighbors_dir(vn, direction):
            target_node = Node(target_pos)
            self._assign_h(neighbor, self.calc_h(neighbor, target_node), reason="neighbor_gen")
            if direction == 0:
                neighbor.generation_iteration = self.last_iteration_f
            else:
                neighbor.generation_iteration = self.last_iteration_b
            candidates.append(neighbor)

        # Pass 2: prune and insert once every sibling has a stable h.
        for neighbor in candidates:
            if self.assert_no_closed_reopen(curr_closed, neighbor, direction):
                continue
            if neighbor.g + neighbor.h >= self.UP:
                continue
            existing_in_open = curr_open.get(neighbor.position)
            if existing_in_open and neighbor.g >= existing_in_open.g:
                continue

            self.check_collision(neighbor, opp_open, opp_closed)
            self.add_to_open_dir(neighbor, direction)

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

            # LATE EVALUATION sensing: check is_wall ONLY when about to expand.
            if self.is_wall(vn.position):
                # Record the sensed wall without inflating expansion stats.
                # add_to_close_dir bumps no expansion counters when is_expended=False;
                # is_wall already invalidated stale open nodes via last_iteration.
                self.add_to_close_dir(vn, self.direction, is_expended=False)
                continue

            if self.check_node_in_opp_closed(vn, direction=self.direction):
                self.add_to_close_dir(vn, self.direction, is_expended=False)
            else:
                self.add_to_close_dir(vn, self.direction, is_expended=True)
            # self.add_to_close_dir(vn, self.direction, is_expended=True)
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
