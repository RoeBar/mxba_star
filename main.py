import os

# Runners
from gui.visualization_runner import VisualizationRunner
from core.fast_runner import FastRunner
from core.map_loader import load_map_to_grid

# Algorithms
from algorithms.AStar import AStar
from algorithms.MxaStar import MxaStar
from algorithms.MxaStarLE import MxaStarLE

algorithm_class = MxaStarLE
map_file = "maps/lak304d.map"
start_pos = (68, 21)
goal_pos = (150, 147)

# start_pos = (185, 82)
# goal_pos = (1, 80)

# start_pos = (45, 117)
# goal_pos = (74, 143)
def run_gui_mode():
    runner = VisualizationRunner(width=1200, height=800, cell_size=4)
    runner.load_map(map_file)
    runner.set_start_goal(start_pos, goal_pos)
    runner.run(algorithm_class)

def run_fast_single():
    # Load map via helper
    grid_map = load_map_to_grid(map_file)

    runner = FastRunner(csv_filename="tests/results.csv", timeout_seconds=600)

    # Test two algorithms back-to-back
    runner.run_single(1, "lak304d.map", grid_map, start_pos, goal_pos,algorithm_class )

def run_fast_batch():
    # You need a .scen file in your maps folder for this to work
    scen_file = "maps/lak304d.map.scen"
    maps_dir = "maps/"

    algorithms_to_compare = [AStar] #[AStar, SensingAStar, MXAStarLE]

    runner = FastRunner(csv_filename="tests/results.csv", timeout_seconds=600)
    runner.run_batch(scen_file, maps_dir, algorithms_to_compare)

if __name__ == "__main__":
    if not os.path.exists("maps"):
        os.makedirs("maps")

    # --- MODE SELECTOR ---
    # Uncomment the mode you want to use:

    run_gui_mode()
    # run_fast_single()
    # run_fast_batch()