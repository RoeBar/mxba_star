import math
from typing import Generator, Dict, Tuple, List, Optional, Set
from algorithms.BidirectionalSearchAlgorithm import BidirectionalSearchAlgorithm
from algorithms.AStar import AStar
from core.data_structures.Node import Node


class OracleNode(Node):
    """
    Local wrapper used only by the TD Oracle open list.
    Overrides ordering so that, on an f-tie, a HIGH h value is preferred
    (f ascending, then h descending). Position-keyed lookups are unaffected
    because __hash__/position are inherited from Node.
    """

    def __lt__(self, other: 'Node'):
        if self.f != other.f:
            return self.f < other.f

        if self.h != other.h:
            return self.h > other.h  # high h wins on an f-tie

        if self.md[2] != other.md[2]:
            return self.md[2] < other.md[2]

        return self.position < other.position


class LowLevelMxbaStar_TD(AStar):
    """
        TD Low-Level Search (Oracle) for MXBA*.
        Identical to LowLevelMxbaStar except:
          - Open-list nodes are wrapped as OracleNode (f asc, h desc tie-break).
          - search() returns a 3-tuple (heuristic_price, path, gap_cost), where
            gap_cost is the exact internal g of the collision node.
        Stops immediately when it intersects any node in the opposing frontier.
    """

    def __init__(self, grid, known_obstacles, high_level_open_list, opp_open, opp_closed, dimensions: Tuple = None):

        dummy_pos = (0, 0, 0) if (dimensions and len(dimensions) == 3) else (0, 0)
        super().__init__(grid, dummy_pos, dummy_pos, dimensions)

        self.known_obstacles = known_obstacles
        self.high_level_open_list = high_level_open_list
        self.opp_open = opp_open
        self.opp_closed = opp_closed
        self.visualize = False
        self.start_g = 0
        # Open-list cells blocked by the g-domination rule (not real obstacles).
        self.open_blocked: Set[Tuple[int, ...]] = set()

    def get_neighbors(self, vn: Node) -> List[Node]:
        """
        Re-wrap the base neighbors as OracleNode so the Oracle open list
        orders them with the custom (f asc, h desc) tie-break.
        """
        wrapped = []
        for n in super().get_neighbors(vn):
            on = OracleNode(n.position, parent=n.parent, generation_iteration=n.generation_iteration)
            on.g = n.g
            on.md = n.md
            wrapped.append(on)
        return wrapped

    def is_wall(self, vn: Node) -> bool:
        # Walls = revealed obstacles + same-side Closed (passed in as known_obstacles)
        # + high-level Open nodes that this path cannot reach more cheaply
        # (MXA*-style open-as-wall rule).
        if vn.position in self.known_obstacles:
            return True
        if self.high_level_open_list.is_empty():
            return False
        current_hl_node = self.high_level_open_list.get(vn.position)
        if current_hl_node is None:
            return False
        if vn.g + self.start_g >= current_hl_node.g:
            self.open_blocked.add(vn.position)
            return True
        return False

    def search(self, vs: Node, vg: Node, start_g: int = 0, min_f=math.inf) -> Tuple[float, List[Tuple[int, ...]], Optional[float]]:
        self.init_stats()
        self.open_blocked = set()
        vs = OracleNode(vs.position)
        vg = Node(vg.position)
        vs.g = 0
        self.start_g = start_g
        self.goal_pos = vg.position
        vs.md = self.base_h_func_min_max(vs.position, vg.position)
        vs.h = vs.md[0]
        self.add_to_open(vs)
        self.check_deadline(force=True)
        while not self.open_list.is_empty():
            self.check_deadline()
            vn: Node = self.open_list.pop()

            if vn is None:
                return math.inf, [], None

            self.add_to_close(vn)

            if vn.position == self.goal_pos:
                return float(vn.g), self.reconstruct_path(vn), float(vn.g)

            opp_node = self.opp_closed.get(vn.position)
            if opp_node:
                heuristic_price = vn.g + opp_node.g
                return float(heuristic_price), self.reconstruct_path(vn), float(vn.g)

            elif min_f != math.inf and vn.f + self.start_g > min_f:
                return vn.f * -1, [], None
            else:
                for neighbor in self.get_neighbors(vn):
                    neighbor.g = vn.g + 1
                    neighbor.parent = vn
                    if self.is_wall(neighbor):
                        self.wall_list.add(neighbor.position)
                        continue
                    elif not self.open_list.is_open(neighbor) and neighbor.position not in self.closed_list:
                        neighbor.h = self.base_h_func_min_max(neighbor.position, vg.position)[0]
                        self.add_to_open(neighbor)
                    elif self.open_list.is_open(neighbor) and self.open_list.get(neighbor.position).g > vn.g + 1:
                        neighbor.h = self.base_h_func_min_max(neighbor.position, vg.position)[0]
                        self.add_to_open(neighbor)
                    # elif neighbor.position in self.closed_list and self.closed_list[neighbor.position].g > vn.g + 1:
                    #     print("Error: Reopening closed node")
                    #     raise Exception("reopen")
        return math.inf, [], None

    def base_h_func_min_max(self, p1: Tuple, p2: Tuple) -> Tuple[int, int, int]:
        base_md = super().base_h_func_min_max(p1, p2)
        opp_node = self.opp_closed.get(p1)
        if opp_node:
            return opp_node.g, base_md[1], base_md[2]

        return base_md
