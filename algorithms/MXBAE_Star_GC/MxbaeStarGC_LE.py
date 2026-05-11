import heapq
import math
from typing import Generator, Tuple

from algorithms.MXBAE_Star_GC.MxbaeStarGC import MxbaeStarGC
from core.data_structures.Node import Node
from core.data_structures.Open_list import Open_list


class MxbaeStarGC_LE(MxbaeStarGC):
    """
    MXBAE* GC with Late Evaluation (LE) — no f-pruning in the GEN loop.

    Late Evaluation defers all is_wall sensing out of the neighbor-generation
    loop. is_wall is only invoked when:
      1. A node is popped for expansion (main loop).
      2. The min-cost candidate at the top of UP_Queue is verified just-in-time
         when its cost falls below the lower bound.

    The scalar self.UP from MxbaeStarGC is replaced by a Min-Heap (UP_Queue)
    of (cost, meeting_node) tuples. self.UP is kept in sync with the heap top
    so that inherited code that reads it still observes the effective bound.
    self.meeting_node is set ONLY after just-in-time verification confirms the
    candidate is not a wall, so a path through an unsensed (potentially wall)
    meeting point can never be reconstructed.

    The GEN loop omits the `if neighbor.g + neighbor.h >= self.UP: continue`
    pruning entirely — when an unverified UP later turns out to point at a
    wall, no node that might lie on the true optimal path has been pruned.
    """

    def __init__(self, grid, start_pos, goal_pos, dimensions: Tuple = None):
        super().__init__(grid, start_pos, goal_pos, dimensions)
        self.UP_Queue: list = []

    def init_stats(self) -> None:
        super().init_stats()
        self.UP_Queue = []

    def check_collision(self, node: Node, other_open: Open_list, other_closed: dict) -> bool:
        """
        LE collision check: pushes (cost, meeting_node) into UP_Queue.
        Uses opp_open (matching the original MxbaeStarGC GC variant).
        Filters known walls for free so they never become meeting candidates.
        """
        if node.position in self.wall_list:
            return False

        opp_node = other_open.get(node.position)
        if opp_node is None:
            return False

        cost = node.g + opp_node.g
        if cost < self.UP:
            heapq.heappush(self.UP_Queue, (cost, node))
            self.UP = cost
            return True

        return False

    def get_next_expansion_node(self) -> Node | None:
        """
        Just-in-Time Verification + lazy heuristic update.

        Replaces the parent's `if self.UP <= self.LB: return None` early-exit
        with a verification loop that drains wall entries from the top of
        UP_Queue. If the top is verified as not-a-wall, the search terminates
        with that meeting_node. Otherwise the wall is recorded and the next
        best candidate is examined.
        """
        if not self.open_f.is_empty() and not self.open_b.is_empty():
            self.LB = max(self.open_f.peek().f, self.open_b.peek().f)

        while self.UP_Queue and self.UP_Queue[0][0] <= self.LB:
            cost, mn = heapq.heappop(self.UP_Queue)

            if mn.position in self.wall_list:
                self.UP = self.UP_Queue[0][0] if self.UP_Queue else math.inf
                continue

            if not self.is_wall(mn.position):
                self.meeting_node = mn
                self.UP = cost
                return None

            self.add_to_close_dir(mn, 0, is_expended=False)
            self.add_to_close_dir(mn, 1, is_expended=False)
            self.UP = self.UP_Queue[0][0] if self.UP_Queue else math.inf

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

        # Initial state yield: shows vs/vg in their open lists before any EXP
        if self.visualize:
            yield {
                'current_node': None,
                'path': None
            }

        while not self.open_f.is_empty() and not self.open_b.is_empty():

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

            curr_open, curr_closed, opp_open, opp_closed = self.get_lists(self.direction)

            if vn.position in opp_closed:
                if self.visualize:
                    yield {
                        'current_node': vn,
                        'path': None
                    }
                continue

            self.add_to_close_dir(vn, self.direction)

            for neighbor in self.get_neighbors_dir(vn, self.direction):
                if neighbor.position in self.wall_list:
                    continue
                if neighbor.position in curr_closed:
                    continue

                target_node = Node(self.goal_pos) if self.direction == 0 else Node(self.start_pos)
                neighbor.h = self.calc_h(neighbor, target_node)

                if self.direction == 0:
                    neighbor.generation_iteration = self.last_iteration_f
                else:
                    neighbor.generation_iteration = self.last_iteration_b

                existing_in_open = curr_open.get(neighbor.position)
                if existing_in_open and neighbor.g >= existing_in_open.g:
                    continue

                self.check_collision(neighbor, opp_open, opp_closed)
                self.add_to_open_dir(neighbor, self.direction)

            # Yield AFTER full expansion: pop + all neighbors visible in one step
            if self.visualize:
                yield {
                    'current_node': vn,
                    'path': None
                }

        if self.meeting_node is not None:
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
