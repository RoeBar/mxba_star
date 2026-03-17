import math
from typing import Generator, Dict, Tuple, List, Optional
from algorithms.BidirectionalSearchAlgorithm import BidirectionalSearchAlgorithm
from algorithms.AStar import AStar
from core.data_structures.Node import Node


class LowLevelMxbaeStar(AStar):
    """
        Specialized Low-Level Search (Oracle) for MXBAE*.
        Stops immediately when it intersects any node in the opposing frontier.
    """

    # 1. Added dimensions to signature
    def __init__(self, grid, known_obstacles, high_level_open_list, opp_open, opp_closed, dimensions: Tuple = None):

        # 2. Dynamically create a 3D dummy position so the base class auto-detects 3D correctly!
        dummy_pos = (0, 0, 0) if (dimensions and len(dimensions) == 3) else (0, 0)
        super().__init__(grid, dummy_pos, dummy_pos, dimensions)

        self.known_obstacles = known_obstacles
        self.high_level_open_list = high_level_open_list
        self.opp_open = opp_open
        self.opp_closed = opp_closed
        self.visualize = False

    def is_wall(self, vn: Node) -> bool:
        if vn.position in self.known_obstacles:
            return True
        elif not self.high_level_open_list.is_empty():
            if self.high_level_open_list.is_open(vn):
                if self.high_level_open_list.get(vn.position) is not None:
                    if vn.g + self.start_g >= self.high_level_open_list.get(vn.position).g:
                        return True
                    else:
                        return False
                else:
                    return False
            else:
                return False
        return False

    # 3. Updated return type hint for path to support 3D tuples
    # def search(self, vs: Node, vg: Node, start_g: int = 0, min_f=math.inf) -> Tuple[float, List[Tuple[int, ...]]]:
    #     self.init_stats()
    #     vs = Node(vs.position)
    #     vg = Node(vg.position)
    #     vs.g = 0
    #     self.start_g = start_g
    #     self.goal_pos = vg.position
    #     vs.md = self.base_h_func_min_max(vs.position, vg.position)
    #     vs.h = vs.md[0]
    #     self.add_to_open(vs)
    #     while not self.open_list.is_empty():
    #         vn: Node = self.open_list.pop()
    #         if vn is None:
    #             return math.inf, []
    #         self.add_to_close(vn)
    #
    #         opp_node = self.opp_open.get(vn.position)
    #         if not opp_node:
    #             opp_node = self.opp_closed.get(vn.position)
    #
    #         if opp_node:
    #             heuristic_price = vn.g + opp_node.g
    #             return float(heuristic_price), self.reconstruct_path(vn)
    #
    #         # from now same as LowLevelSearch of MXA*.
    #         elif min_f != math.inf and vn.f + self.start_g > min_f:
    #             return vn.f * -1, []
    #         else:
    #             for neighbor in self.get_neighbors(vn):
    #                 neighbor.g = vn.g + 1
    #                 neighbor.parent = vn
    #                 # Check if neighbor is obstacle
    #                 if self.is_wall(neighbor):
    #                     self.wall_list.add(neighbor.position)
    #                     continue
    #                 elif not self.open_list.is_open(neighbor) and neighbor.position not in self.closed_list:
    #                     neighbor.h = self.base_h_func_min_max(neighbor.position, vg.position)[0]
    #                     self.add_to_open(neighbor)
    #                 elif self.open_list.is_open(neighbor) and self.open_list.get(neighbor.position).g > vn.g + 1:
    #                     neighbor.h = self.base_h_func_min_max(neighbor.position, vg.position)[0]
    #                     self.add_to_open(neighbor)
    #                 elif neighbor.position in self.closed_list and self.closed_list[neighbor.position].g > vn.g + 1:
    #                     print("Error: Reopening closed node")
    #                     raise Exception("reopen")
    #     return math.inf, []

    def search(self, vs: Node, vg: Node, start_g: int = 0, min_f=math.inf) -> Tuple[float, List[Tuple[int, ...]]]:
        self.init_stats()
        vs = Node(vs.position)
        vg = Node(vg.position)
        vs.g = 0
        self.start_g = start_g
        self.goal_pos = vg.position
        vs.md = self.base_h_func_min_max(vs.position, vg.position)
        vs.h = vs.md[0]
        self.add_to_open(vs)

        # Track the absolute best connection found to the opposing frontier
        best_cost = math.inf
        best_path = []

        while not self.open_list.is_empty():
            vn: Node = self.open_list.pop()

            if vn is None:
                break

            # 1. OPTIMALITY GUARANTEE:
            # If the current node's theoretical minimum cost is >= our best found complete path,
            # we can safely terminate, mathematically guaranteeing we found the optimal meeting point.
            if vn.f >= best_cost:
                return float(best_cost), best_path

            self.add_to_close(vn)

            # 2. COLLISION CHECK: Check against the opposing high-level search
            opp_node_closed = self.opp_closed.get(vn.position)
            opp_node_open = self.opp_open.get(vn.position)

            # Case A: We hit a fully explored node.
            # Its g-value is proven optimal. We can safely record and prune.
            if opp_node_closed:
                heuristic_price = vn.g + opp_node_closed.g
                if heuristic_price < best_cost:
                    best_cost = heuristic_price
                    best_path = self.reconstruct_path(vn)
                continue  # SAFE TO PRUNE

            # Case B: We hit an unexplored node sitting in the opposing queue.
            # Its g-value is a guess and might be a massive detour.
            elif opp_node_open:
                heuristic_price = vn.g + opp_node_open.g
                if heuristic_price < best_cost:
                    best_cost = heuristic_price
                    best_path = self.reconstruct_path(vn)
                # CRITICAL: DO NOT 'continue' HERE!
                # We must allow the Oracle to expand vn's neighbors so it can
                # physically pathfind its way to the goal and find the true shortest path.

            # 3. HIGH-LEVEL PRUNING: Stop if we exceed the high-level bounds
            if min_f != math.inf and vn.f + self.start_g > min_f:
                if best_cost < math.inf:
                    return float(best_cost), best_path
                return float(vn.f * -1), []

            # 4. EXPAND NEIGHBORS
            for neighbor in self.get_neighbors(vn):
                neighbor.g = vn.g + 1
                neighbor.parent = vn

                # Check if neighbor is an obstacle (or pruned by high-level dominance)
                if self.is_wall(neighbor):
                    self.wall_list.add(neighbor.position)
                    continue

                if not self.open_list.is_open(neighbor) and neighbor.position not in self.closed_list:
                    neighbor.h = self.base_h_func_min_max(neighbor.position, vg.position)[0]
                    # Optimization: Only add to open list if it can potentially beat best_cost
                    if neighbor.g + neighbor.h < best_cost:
                        self.add_to_open(neighbor)

                elif self.open_list.is_open(neighbor) and self.open_list.get(neighbor.position).g > neighbor.g:
                    neighbor.h = self.base_h_func_min_max(neighbor.position, vg.position)[0]
                    if neighbor.g + neighbor.h < best_cost:
                        self.add_to_open(neighbor)

                elif neighbor.position in self.closed_list and self.closed_list[neighbor.position].g > neighbor.g:
                    # Should never happen with consistent heuristics in a standard grid
                    print("Error: Reopening closed node")
                    raise Exception("reopen")

        # If the queue empties but we found a collision, return it
        if best_cost < math.inf:
            return float(best_cost), best_path

        return math.inf, []

    def search1(self, vs: Node, vg: Node, start_g: int = 0, min_f=math.inf) -> Tuple[float, List[Tuple[int, ...]]]:
        self.init_stats()
        vs = Node(vs.position)
        vg = Node(vg.position)
        vs.g = 0
        self.start_g = start_g
        self.goal_pos = vg.position
        vs.md = self.base_h_func_min_max(vs.position, vg.position)
        vs.h = vs.md[0]
        self.add_to_open(vs)

        # Track the absolute best connection found to the opposing frontier
        best_cost = math.inf
        best_path = []

        while not self.open_list.is_empty():
            vn: Node = self.open_list.pop()
            if vn is None:
                break

            # 1. OPTIMALITY GUARANTEE:
            # If the current node's theoretical minimum cost is >= our best found complete path,
            # we can safely terminate, mathematically guaranteeing we found the optimal meeting point.
            if vn.f >= best_cost:
                return float(best_cost), best_path

            self.add_to_close(vn)

            # 2. COLLISION CHECK: Check against the opposing high-level search
            opp_node = self.opp_open.get(vn.position)
            if not opp_node:
                opp_node = self.opp_closed.get(vn.position)

            if opp_node:
                heuristic_price = vn.g + opp_node.g
                if heuristic_price < best_cost:
                    best_cost = heuristic_price
                    best_path = self.reconstruct_path(vn)

                # We skip expanding this node's neighbors. The path from this node
                # to the goal is already factored into `best_cost` via opp_node.g.
                continue

                # 3. HIGH-LEVEL PRUNING: Stop if we exceed the high-level bounds
            elif min_f != math.inf and vn.f + self.start_g > min_f:
                if best_cost < math.inf:
                    return float(best_cost), best_path
                return float(vn.f * -1), []

            # 4. EXPAND NEIGHBORS
            else:
                for neighbor in self.get_neighbors(vn):
                    neighbor.g = vn.g + 1
                    neighbor.parent = vn

                    # Check if neighbor is an obstacle (or pruned by high-level dominance)
                    if self.is_wall(neighbor):
                        self.wall_list.add(neighbor.position)
                        continue

                    if not self.open_list.is_open(neighbor) and neighbor.position not in self.closed_list:
                        neighbor.h = self.base_h_func_min_max(neighbor.position, vg.position)[0]
                        # Optimization: Only add to open list if it can potentially beat best_cost
                        if neighbor.g + neighbor.h < best_cost:
                            self.add_to_open(neighbor)

                    elif self.open_list.is_open(neighbor) and self.open_list.get(neighbor.position).g > neighbor.g:
                        neighbor.h = self.base_h_func_min_max(neighbor.position, vg.position)[0]
                        if neighbor.g + neighbor.h < best_cost:
                            self.add_to_open(neighbor)

                    elif neighbor.position in self.closed_list and self.closed_list[neighbor.position].g > neighbor.g:
                        # Should never happen with consistent heuristics in a standard grid
                        print("Error: Reopening closed node")
                        raise Exception("reopen")

        # If the queue empties but we found a collision, return it
        if best_cost < math.inf:
            return float(best_cost), best_path

        return math.inf, []