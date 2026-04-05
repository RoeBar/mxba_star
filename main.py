import os

# Runners
from gui.visualization_runner import VisualizationRunner
from core.fast_runner import FastRunner
# 1. Import BOTH loaders
from core.map_loader import load_map_to_grid, load_3d_vxl_to_1d_array

# Algorithms
from algorithms.MXA_Star.MxaStar import MxaStar
from algorithms.MXA_Star.MxaStarLE import MxaStarLE
from algorithms.MXBAE_Star.MxbaeStar import MxbaeStar
from algorithms.AStar import AStar


algorithm_class = MxbaeStar

# map_file = "maps/debug_trap_10x10.map"
# start_pos = (4, 1)
# goal_pos = (4, 7)

# map_file = r"C:\Users\Roe\OneDrive\Desktop\Final degree project\mxbae_star02\maps\dao\dao_maps\den009d.map"
# start_pos = (2, 5)
# goal_pos = (2, 27)

map_file = r"C:\Users\Roe\OneDrive\Desktop\Final degree project\mxbae_star02\maps\dao\dao_maps\lak304d.map"
start_pos = (68, 21)
goal_pos = (150, 147)

# start_pos = (185, 82)
# goal_pos = (1, 80)

# start_pos = (1, 80)
# goal_pos = (185, 82)

# start_pos = (45, 117)
# goal_pos = (74, 143)

# map_file = "C:\Users\Roe\OneDrive\Desktop\Final degree project\mxbae_star02\maps\random\random_map\random512-35-6.map"
# start_pos = (166, 176)  #73_214,176_166
# goal_pos = (214,73)

# start_pos = (73,214)
# goal_pos = (176,166)


# map_file ="C:\Users\Roe\OneDrive\Desktop\Final degree project\mxbae_star02\maps\room\room_map\8room_005.map"
# start_pos =(35,255)
# goal_pos = (60,124)


# map_file ="C:\Users\Roe\OneDrive\Desktop\Final degree project\mxbae_star02\maps\random\random_map\random512-35-4.map" # start is wall
# start_pos =(119,457)
# goal_pos = (169,343)


# map_file =r"C:\Users\Roe\OneDrive\Desktop\Final degree project\mxbae_star02\maps\random\random_map\random512-15-1.map"
# start_pos =(171,249)
# goal_pos = (189,460)

# start_pos = (368,124)
# goal_pos = (504,171)
# map_file = r"C:\Users\Roe\OneDrive\Desktop\Final degree project\mxbae_star02\maps\random\random_map\random512-30-9.map"
# start_pos =(27,	351) #416
# goal_pos =(149,	337)

# map_file = r"C:\Users\Roe\OneDrive\Desktop\Final degree project\mxbae_star02\maps\random\random_map\random512-35-3.map"
# start_pos = (268,384)
# goal_pos =(254,477)

# start_pos = (384,268)
# goal_pos =(477,254)

# map_file =r"C:\Users\Roe\OneDrive\Desktop\Final degree project\mxbae_star02\maps\random\random_map\random512-40-2.map"
# start_pos = (58,86)     # optimal 161 , old failed on this one.
# goal_pos =(102,87)

# newMxbaeStar fails on this map, but not the original MXBAE*.
# map_file = r"C:\Users\Roe\OneDrive\Desktop\Final degree project\mxbae_star02\maps\random\random_map\random512-25-0.map"
# start_pos =(410,314)    # optimal 167
# goal_pos =(443,188)

# map_file = r"C:\Users\Roe\OneDrive\Desktop\Final degree project\mxbae_star02\maps\random\random_map\random512-30-6.map"
# start_pos = (136,76)  # optimal 238
# goal_pos = (278,158)

# map_file = r"C:\Users\Roe\OneDrive\Desktop\Final degree project\mxbae_star02\maps\random\random_map\random512-35-0.map"
# start_pos = (232,253)   # optimal 227
# goal_pos =(174,400)

# start_pos = (213,263) # this no problem
# goal_pos = (353,257)
# start_pos = (384,459) # this no problem
# goal_pos = (245,414)
# map_file = "maps/random/random_map/random512-25-0.map"
# start_pos = (410,314) # optimal 167
# goal_pos = (443,188)

# map_file = "maps/random/random_map/random512-30-1.map"
# start_pos = (4,407) # optimal 194
# goal_pos =(140,385)

# --- 3D Map Setup ---

# map_file = r"C:\Users\Roe\OneDrive\Desktop\Final degree project\mxbae_star02\maps\warframe\warframe_map\DA3.3dmap"
# start_pos = (308, 212, 316)
# goal_pos = (194, 126, 189)

def run_gui_mode():
    runner = VisualizationRunner(width=1200, height=800, cell_size=4)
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

    algorithms_to_compare = [MxaStar, MxbaeStar]

    runner = FastRunner(csv_filename="tests/results.csv", timeout_seconds=600)
    runner.run_batch(scen_file, maps_dir, algorithms_to_compare)


if __name__ == "__main__":
    if not os.path.exists("maps"):
        os.makedirs("maps")

    # run_gui_mode()
    run_fast_single()
    # run_fast_batch()