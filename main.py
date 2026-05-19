import importlib
import os

# Runners
from gui.visualization_runner import VisualizationRunner
from gui.debug_visualization_runner import DebuggerVisualizationRunner
from core.fast_runner import FastRunner
# 1. Import BOTH loaders
from core.map_loader import load_map_to_grid, load_3d_vxl_to_1d_array

# Algorithms
from algorithms.MXA_Star.MxaStar import MxaStar
from algorithms.MXA_Star.MxaStarLE import MxaStarLE
from algorithms.MXBAE_Star.MxbaeStar import MxbaeStar
from algorithms.MXBAE_Star.MxbaeStarLE import MxbaeStarLE
from algorithms.MXBAE_Star.MxbaeMG import MxbaeMG
from algorithms.MXBAE_Star.MxbaeMG import MxbaeMGFullOpen
from algorithms.AStar import AStar

_mxbae_est_mod = importlib.import_module("algorithms.MXBAE_Star.MXBAE-Est")
MXBAE_Est = _mxbae_est_mod.MXBAE_Est
MXBAE_EstFullOpen = _mxbae_est_mod.MXBAE_EstFullOpen

algorithm_class = MxbaeMG

# map_file = "maps/debug_trap_10x10.map"
# start_pos = (4, 1)
# goal_pos = (4, 7)

# map_file = r"C:\Users\Roe\OneDrive\Desktop\Final degree project\mxbae_star02\maps\dao\dao_maps\den009d.map"
# start_pos = (2, 5)
# goal_pos = (2, 27)

# map_file = r"C:\Users\Roe\OneDrive\Desktop\Final degree project\mxbae_star02\maps\dao\dao_maps\lak304d.map"
# start_pos = (68, 21)
# goal_pos = (150, 147)

# start_pos = (185, 82)
# goal_pos = (1, 80)

# start_pos = (1, 80)
# goal_pos = (185, 82)

# start_pos = (45, 117)
# goal_pos = (74, 143)

# map_file = r"maps/random/random_map/random512-25-8.map"
# start_pos = (257,147) # optimal 171
# goal_pos = (240,285)

# map_file =r"maps/random/random_map/random512-35-4.map"
# start_pos = (374, 72) # optimal 297
# goal_pos = (297, 23)

# map_file = r"maps/random/random_map/random512-35-9.map"
# start_pos = (114, 35) # optimal 168
# goal_pos = (124, 149)

# map_file = r"maps/random/random_map/random512-15-6.map"
# start_pos = (324,57) # optimal 176
# goal_pos = (485,56)

# map_file ="maps/random/random_map/random512-40-6.map"
# start_pos =(475, 352) # optimal
# goal_pos = (475, 352)

# map_file = r"maps/random/random_map/random512-25-0.map"
# start_pos = (410,314) # optimal 167
# goal_pos = (443,188)

# map_file = r"maps/random/random_map/random512-30-1.map"
# start_pos =(4,407) # optimal 194
# goal_pos =(140,385)

# map_file = r"maps/random/random_map/random512-20-8.map" # optimal 197
# start_pos = (416, 507) # open return (401,457) but need (405,460) # when (405, 461) expand , (405, 460) not go to open.
# goal_pos = (377, 353)  # in close see (401, 457) but return (405, 463)

map_file= r"maps/random/random_map/random512-35-3.map"
start_pos= (386,281)
goal_pos=(397,397)

def run_gui_mode():
    runner = VisualizationRunner(width=1200, height=800, cell_size=4)
    runner.load_map(map_file)
    runner.set_start_goal(start_pos, goal_pos)
    runner.run(algorithm_class)


def run_debug_mode():
    runner = DebuggerVisualizationRunner(width=1200, height=800, cell_size=4)
    runner.load_map(map_file)
    runner.set_start_goal(start_pos, goal_pos)
    runner.run(algorithm_class)


def run_fast_single():
    # 2. Auto-detect dimensions based on the tuple length
    is_3d = len(start_pos) == 3

    if is_3d:
        grid_map, dimensions = load_3d_vxl_to_1d_array(map_file)
    else:
        grid_map = load_map_to_grid(map_file)
        dimensions = (len(grid_map[0]) if grid_map else 0, len(grid_map))

    runner = FastRunner(csv_filename="tests/results.csv", timeout_seconds=600)

    # 3. Pass dimensions into the runner
    runner.run_single(1, map_file, grid_map, start_pos, goal_pos, algorithm_class, dimensions=dimensions)


def run_fast_batch():
    scen_file = r"C:\Users\Roe\OneDrive\Desktop\Final degree project\mxbae_star02\maps\dao\dao_scan\lak304d.map.scen"
    maps_dir = "maps/"

    algorithms_to_compare = [MxaStar, MxbaeStar, MxbaeStarLE, MxbaeMG, MXBAE_Est]

    runner = FastRunner(csv_filename="tests/results.csv", timeout_seconds=600)
    runner.run_batch(scen_file, maps_dir, algorithms_to_compare)


if __name__ == "__main__":
    if not os.path.exists("maps"):
        os.makedirs("maps")

    run_debug_mode()
    # run_gui_mode()
    # run_fast_single()
    # run_fast_batch()