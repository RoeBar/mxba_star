import math
from typing import Generator, Dict, Tuple, List ,Optional
from algorithms.BidirectionalSearchAlgorithm import BidirectionalSearchAlgorithm
from algorithms.AStar import AStar
from core.data_structures.Node import Node

class LowLevelMxbaeStar(AStar):
    """
        Specialized Low-Level Search (Oracle) for MXBAE*.
        Stops immediately when it intersects any node in the opposing frontier.
    """

    def __init__(self, grid, known_obstacles, high_level_open_list, opp_open, opp_closed):
        super().__init__(grid, (0, 0), (0, 0))
        self.known_obstacles = known_obstacles
        self.high_level_open_list = high_level_open_list
        self.opp_open = opp_open
        self.opp_closed = opp_closed
        self.visualize = False

    def is_wall(self,vn:Node) ->bool:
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
    def search(self,vs: Node, vg: Node, start_g: int = 0,min_f=math.inf)-> Tuple[float, List[Tuple[int, int]]]:
        self.init_stats()
        vs = Node(vs.position)
        vg = Node(vg.position)
        vs.g = 0
        self.start_g = start_g
        self.goal_pos = vg.position
        vs.md = self.base_h_func_min_max(vs.position, vg.position)
        vs.h = vs.md[0]
        self.add_to_open(vs)
        while not  self.open_list.is_empty():
            vn: Node = self.open_list.pop()
            if vn is None:
                return math.inf, []
            self.add_to_close(vn)

            #todo this is original code

            # if vn.position in self.opp_closed:
            #     raise Exception(
            #         f"Critical Error: Node {vn.position} reached opposing closed list without hitting open list first! ")
            # if vn.position in self.opp_open:
            #     vn_opp: Node = self.opp_open.get(vn.position)
            #     heuristic_price = vn.g + vn_opp.g
            #     return heuristic_price , self.reconstruct_path(vn)
            # --- SENSOR: Reached Opposing Frontier OR Opposing Closed List ---
            #todo ########################################################################################
            #todo this is a fix by chet need to see if ok
            opp_node = self.opp_open.get(vn.position)
            if not opp_node:
                opp_node = self.opp_closed.get(vn.position)

            if opp_node:
                heuristic_price = vn.g + opp_node.g
                return float(heuristic_price), self.reconstruct_path(vn)
            #todo ########################################################################################

            # from now same as LowLevelSearch of MXA*.
            elif min_f != math.inf and vn.f + self.start_g > min_f:
                return vn.f * -1, []
            else:
                for neighbor in self.get_neighbors(vn):
                    neighbor.g = vn.g + 1
                    neighbor.parent = vn
                    # Check if neighbor is obstacle
                    if self.is_wall(neighbor):
                        self.wall_list.add(neighbor.position)
                        continue
                    elif not self.open_list.is_open(neighbor) and neighbor.position not in self.closed_list:
                        neighbor.h = self.base_h_func_min_max(neighbor.position, vg.position)[0]
                        self.add_to_open(neighbor)
                    elif self.open_list.is_open(neighbor) and self.open_list.get(neighbor.position).g > vn.g + 1:
                        neighbor.h = self.base_h_func_min_max(neighbor.position, vg.position)[0]
                        self.add_to_open(neighbor)
                    elif neighbor.position in self.closed_list and self.closed_list[neighbor.position].g > vn.g + 1:
                        print("Error: Reopening closed node")
                        raise Exception("reopen")
        return math.inf, []