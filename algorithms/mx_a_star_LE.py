import math
from typing import Optional
from algorithms.MxaStar import MXAStar
from core.data_structures.Node import Node


class MXAStarLE(MXAStar):
    """
    MXA* LE (Lazy Evaluation):
    Combines 'Sensing' (Lazy Wall Detection) with 'MXA*' (Lazy Heuristic Updates).

    1. Optimistic Generation: Assumes the grid is empty.
    2. Sensing: Checks for walls only when popping from Open List.
    3. Oracle: If a valid node is popped, checks if its H is stale. If so, updates H using the Oracle.
    """

    def get_neighbors(self, node: Node) -> list[Node]:
        """
        Overrides MXAStar.get_neighbors.
        Behaves like 'SensingAStar': Generates neighbors optimisticly WITHOUT checking is_wall().
        """
        neighbors = []
        directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]

        current_r, current_c = node.position

        for dr, dc in directions:
            new_r, new_c = current_r + dr, current_c + dc

            # 1. Check Grid Boundaries ONLY (No, is_wall check here)
            if 0 <= new_r < self.rows and 0 <= new_c < self.cols:
                new_g = node.g + 1
                new_pos = (new_r, new_c)

                # Calculate heuristic tuple (md) - Optimistic (Manhattan) initially
                new_md = self.base_h_func_min_max(new_pos, self.goal_pos)

                new_node = Node(new_pos, parent=node, md=new_md)
                new_node.g = new_g

                self.generated_before.add(new_pos)
                neighbors.append(new_node)

        return neighbors

    def get_next_expansion_node(self) -> Optional[Node]:
        """
        The Core Logic:
        Combines Sensing Loop (Wall Check) + Lazy Heuristic Loop (Oracle Check).
        """
        while not self.open_list.is_empty():

            # 1. Pop the best node (optimistic F)
            vn = self.open_list.pop()

            if vn is None:
                return None

            # --- PHASE 1: SENSING (Lazy Wall Check) ---
            # We assume it's free, but now we must physically "check" the grid.
            if self.is_wall(vn.position):
                # It is a wall!

                # A. Mark as visited/closed so we don't process again
                self.closed_list[vn.position] = vn

                # B. Add to global wall list (Critical for Oracle)
                self.wall_list.add(vn.position)

                # C. Increment Iteration
                # Finding a wall changes the map, so previous heuristics might be wrong.
                # MXAStar relies on last_iteration to know when to re-run the Oracle.
                self.last_iteration += 1

                # Loop again to get the next best node
                continue

            # --- PHASE 2: LAZY HEURISTIC (MXA* Logic) ---
            # If we are here, the node is valid (not a wall).
            # Now we check if its H-value is fresh relative to our knowledge of walls.

            gen_iter = getattr(vn, 'generation_iteration', -1)

            if gen_iter == self.last_iteration:
                # Fresh! Return it.
                return vn

            # Stale -> Recalculate H (Expensive Oracle)
            curr_h = vn.h
            new_h = self._calculate_oracle_h(vn)

            # Case A: Path blocked (Infinity)
            if new_h == math.inf:
                self.lazy_switch += 1
                # Discard and loop again (effectively closed)
                continue

            # Case B: Heuristic Increased (New obstacles make path longer)
            elif new_h > curr_h:
                vn.h = new_h
                vn.f = vn.g + vn.h
                # Update tie-breaking tuple
                vn.md = (new_h, vn.md[1], vn.md[2])

                # Tag as fresh for THIS iteration
                vn.generation_iteration = self.last_iteration

                # Re-insert into Open List (Lazy Push)
                self.open_list.push(vn)
                self.lazy_switch += 1

                # Loop again to find the true best node
                continue

            # Case C: Heuristic is consistent (or lower)
            else:
                # Valid. Update tag and return.
                vn.generation_iteration = self.last_iteration
                return vn

        return None