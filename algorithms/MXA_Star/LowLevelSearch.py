import math
from algorithms.AStar import AStar
from core.data_structures.Node import Node
from core.data_structures.Open_list import Open_list
from typing import Set, Tuple, List

class LowLevelSearch(AStar):
    # 1. Added dimensions to signature
    def __init__(self, grid, known_obstacles: Set[Tuple[int, ...]], high_level_open_list: Open_list,
                 dimensions: Tuple = None):

        # 2. Dynamically create a 3D dummy position so the base class auto-detects 3D correctly!
        dummy_pos = (0, 0, 0) if (dimensions and len(dimensions) == 3) else (0, 0)
        super().__init__(grid, dummy_pos, dummy_pos, dimensions)

        self.known_obstacles = known_obstacles
        self.high_level_open_list = high_level_open_list

    def is_wall(self, vn: Node) -> bool:
        if vn.position in self.known_obstacles:
            return True
        else:
            if not self.high_level_open_list.is_empty():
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

    def search(self, vs: Node, vg: Node, start_g: int = 0, min_f=math.inf) -> Tuple[float, List[Tuple[int, ...]]]:
        self.init_stats()
        vs = Node(vs.position)
        vg = Node(vg.position)
        self.vs = vs
        self.vg = vg
        self.start_g = start_g
        self.goal_pos = vg.position
        if vs.g is None:
            vs.g = 0
        vs.md = self.base_h_func_min_max(vs.position, vg.position)
        vs.h = vs.md[0]
        self.add_to_open(vs)

        self.check_deadline(force=True)
        while not self.open_list.is_empty():
            self.check_deadline()
            vn: Node = self.open_list.pop()
            if vn is None:
                return math.inf, []
            self.add_to_close(vn)
            # Goal reached: return the cost + path
            if vn.position == vg.position:
                return vn.f, self.reconstruct_path(vn)  # may need to return vn.g?
            # Pruning: If current total cost exceeds the bound, stop early.
            elif min_f != math.inf and vn.f + self.start_g > min_f:
                # Return negative value to indicate cutoff (implementation specific convention)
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