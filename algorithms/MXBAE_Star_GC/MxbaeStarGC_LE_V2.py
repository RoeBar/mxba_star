import math
from typing import Generator, Tuple

from algorithms.MXBAE_Star_GC.MxbaeStarGC import MxbaeStarGC
from core.data_structures.Node import Node
from core.data_structures.Open_list import Open_list


class MxbaeStarGC_LE_V2(MxbaeStarGC):
    """
    MXBAE* GC with Late Evaluation (V2 - eager wall verification at collision).

    Same LE pattern as MxbaeStarGC_LE (wall sensing on neighbors is deferred
    out of the generation loop and performed at expansion time), but without
    the UP_Queue heap.

    Whenever a generation-time collision is detected, is_wall is called
    eagerly on the meeting position:
      - If the position is a wall, UP is NOT updated (so the search can
        never terminate on a path that goes through a wall).
      - Otherwise UP and meeting_node are updated as in the parent class.

    Because UP is only ever updated after successful non-wall verification,
    no deferred queue / just-in-time draining is required.

    Three additional adjustments are required for soundness under the
    frontier-aware Oracle heuristic, which is inadmissible (it can
    overestimate when opposite-side closed nodes are treated as obstacles):

    1. Strict UP < LB termination. The parent's UP <= LB can stop one
       expansion before the optimal collision when LB has overshot the
       true optimum.
    2. f-pruning compares against the admissible Manhattan distance
       (`neighbor.md[0]`), not against `neighbor.h`. Otherwise nodes on
       the true optimal path can be discarded.
    3. The opposite-frontier collision lookup consults `opp_closed` as a
       fallback to `opp_open`, and a position re-discovered in `curr_closed`
       with a strictly better g updates that closed entry and triggers a
       collision check. Without this the optimal meeting position can be
       silently dropped once either side has popped+closed it.

    `neighbor.h` (Oracle) is still used for f-priority ordering to retain
    the convergence speed of the Oracle.
    """

    def __init__(self, grid, start_pos, goal_pos, dimensions: Tuple = None):
        super().__init__(grid, start_pos, goal_pos, dimensions)

    def get_next_expansion_node(self) -> Node | None:
        """
        Strict-termination override: same as the parent's expansion logic but
        terminates only when UP is *strictly* less than LB. The parent uses
        UP <= LB which (under an inadmissible Oracle heuristic, where LB can
        overshoot the true optimal) drops the optimal collision in cases
        where it is one expansion away. Strict UP < LB keeps the parent's
        efficiency while granting the search the extra iteration needed to
        detect such collisions.

        The body is a copy of the parent implementation with that single
        condition flipped; the lazy h-update loop is preserved verbatim.
        """
        if not self.open_f.is_empty() and not self.open_b.is_empty():
            f_min_f = self.open_f.peek().f
            b_min_f = self.open_b.peek().f
            self.LB = max(f_min_f, b_min_f)

        if self.UP < self.LB:
            return None

        self.update_direction_stats(self.decide_direction())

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

                self.update_direction_stats(self.decide_direction())
                curr_open, _, _, _ = self.get_lists(self.direction)
                last_iteration_dir = self.last_iteration_f if self.direction == 0 else self.last_iteration_b

                vn = curr_open.pop()
                if vn is None:
                    return None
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

                self.update_direction_stats(self.decide_direction())
                curr_open, _, _, _ = self.get_lists(self.direction)
                last_iteration_dir = self.last_iteration_f if self.direction == 0 else self.last_iteration_b

                vn = curr_open.pop()
                if vn is None:
                    return None
                done = (vn.generation_iteration == last_iteration_dir)

            else:
                vn.generation_iteration = last_iteration_dir
                done = True

        return vn

    def check_collision(self, node: Node, other_open: Open_list, other_closed: dict) -> bool:
        """
        Eager-verification collision check.

        Looks up the candidate meeting node in the opposite open list, then
        falls back to the opposite closed list. The closed-list fallback is
        required because under the inadmissible Oracle heuristic the
        opposite side can pop+close the optimal meeting position before
        this side regenerates it; opp_open alone would miss those
        collisions.

        On a candidate improvement, is_wall is called eagerly on the
        meeting position; UP is updated only when the position is non-wall.
        """
        if node.position in self.wall_list:
            return False

        opp_node = other_open.get(node.position)
        if opp_node is None:
            opp_node = other_closed.get(node.position)
        if opp_node is None:
            return False

        cost = node.g + opp_node.g
        if cost < self.UP:
            if not self.is_wall(node.position):
                self.UP = cost
                self.meeting_node = node
                return True
            # else: meeting point is a wall, leave UP unchanged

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

        # Initial state yield: shows vs/vg in their open lists before any EXP
        if self.visualize:
            yield {
                'current_node': None,
                'path': None
            }

        # 4. Main Bidirectional Loop
        while not self.open_f.is_empty() and not self.open_b.is_empty():

            vn = self.get_next_expansion_node()

            if vn is None:
                break

            # LATE EVALUATION: sense walls only at expansion time
            if self.is_wall(vn.position):
                self.add_to_close_dir(vn, self.direction, is_expended=False)
                if self.visualize:
                    yield {
                        'current_node': vn,
                        'path': None
                    }
                continue

            curr_open, curr_closed, opp_open, opp_closed = self.get_lists(self.direction)

            # Defensive guard: LE may pop a position already closed by the
            # opposite direction; skip to avoid the double-expansion error.
            if vn.position in opp_closed:
                if self.visualize:
                    yield {
                        'current_node': vn,
                        'path': None
                    }
                continue

            # 5. Expand Node
            self.add_to_close_dir(vn, self.direction)

            # 6. Generate Neighbors - LE: no active is_wall sensing here.
            for neighbor in self.get_neighbors_dir(vn, self.direction):
                # Free skip of already-known walls (no sensing cost charged)
                if neighbor.position in self.wall_list:
                    continue

                # Re-discovery of a position already in curr_closed.
                # Under the inconsistent Oracle h, the first pop can lock in
                # a sub-optimal g. If a strictly better g is found later,
                # update the closed entry so the opposite side's
                # check_collision picks up the improved value, and run our
                # own collision check with the new g (no re-expansion).
                if neighbor.position in curr_closed:
                    existing_closed = curr_closed[neighbor.position]
                    if neighbor.g < existing_closed.g:
                        target_node = Node(self.goal_pos) if self.direction == 0 else Node(self.start_pos)
                        neighbor.h = self.calc_h(neighbor, target_node)
                        existing_closed.g = neighbor.g
                        existing_closed.f = neighbor.g + existing_closed.h
                        self.check_collision(neighbor, opp_open, opp_closed)
                    continue

                target_node = Node(self.goal_pos) if self.direction == 0 else Node(self.start_pos)
                neighbor.h = self.calc_h(neighbor, target_node)

                if self.direction == 0:
                    neighbor.generation_iteration = self.last_iteration_f
                else:
                    neighbor.generation_iteration = self.last_iteration_b

                # f-pruning uses the admissible Manhattan distance
                # (neighbor.md[0]) rather than the Oracle h. The Oracle is
                # frontier-aware and can overestimate, which would otherwise
                # discard nodes on the true optimal path. neighbor.h
                # remains in use as the f-priority key.
                _md0 = neighbor.md[0] if neighbor.md is not None else neighbor.h
                if neighbor.g + _md0 >= self.UP:
                    continue

                existing_in_open = curr_open.get(neighbor.position)
                if existing_in_open and neighbor.g >= existing_in_open.g:
                    continue

                # COLLISION CHECK AT GENERATION TIME (with eager is_wall)
                self.check_collision(neighbor, opp_open, opp_closed)
                self.add_to_open_dir(neighbor, self.direction)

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

        if self.visualize:
            yield final_state

        return final_state
