import os

# Runners
from gui.visualization_runner import VisualizationRunner
from gui.debug_visualization_runner import DebuggerVisualizationRunner
from core.fast_runner import FastRunner
# 1. Import BOTH loaders
from core.map_loader import load_map_to_grid, load_3d_vxl_to_1d_array

# Algorithms
# A*
from algorithms.AStar import AStar
#MXA
from algorithms.MXA_Star.MxaStar import MxaStar
from algorithms.MXA_Star.MxaStarLE import MxaStarLE
from algorithms.MxaOE.MxaOE import MxaOE
#MXBAE
from algorithms.MXBAE_Star.MxbaeStar import MxbaeStar
from algorithms.MXBAE_Star.MxbaeStarLE import MxbaeStarLE
from algorithms.MXBAE_Star.MxbaeStar_MultiEval.MxbaeStar_MultiEval import MxbaeStar_MultiEval
from algorithms.MXBAE_Star.MxbaeStar_MultiEval.MxbaeStar_MultiEvalLE import MxbaeStar_MultiEvalLE
from algorithms.MXBAE_Star.MXBAE_TD.MxbaeStar_TD import MxbaeStar_TD
from algorithms.MXBAE_Star.MXBAE_TD.MxbaeStar_TDLE import MxbaeStar_TDLE
from algorithms.MXBAE_Star.MXBAE_MG.MxbaeMG import MxbaeMG, MxbaeMGFullOpen
from algorithms.MXBAE_Star.MXBAE_MG.MxbaeMGLE import MxbaeMGLE, MxbaeMGFullOpenLE
from algorithms.MXBAE_Star.MG_MultiEval.MG_MultiEval import MG_MultiEval
from algorithms.MXBAE_Star.MG_MultiEval.MG_MultiEvalLE import MG_MultiEvalLE
from algorithms.MXBAE_Star.MXBAE_DIG.MxbaeDIG import MxbaeDIG
from algorithms.MXBAE_Star.MXBAE_DIG.MxbaeDIGLE import MxbaeDIGLE
from algorithms.MXBAE_Star.DIG_MultiEval.DIG_MultiEval import DIG_MultiEval
from algorithms.MXBAE_Star.DIG_MultiEval.DIG_MultiEvalLE import DIG_MultiEvalLE
from algorithms.MXBAE_Star.TD_MultiEval.TD_MultiEval import TD_MultiEval
from algorithms.MXBAE_Star.TD_MultiEval.TD_MultiEvalLE import TD_MultiEvalLE
# Temporary debug tool: watch high-level h changes for a single (row, col).
# Set to None to disable.
from core.data_structures.Node import Node
from core.heuristic_watch import HeuristicWatch
from core.admissibility_verifier import AdmissibilityVerifier

WATCH_NODE = (14, 21)  # open-as-wall h-drop story cell (see reopen_demo_tiny_story.txt)
algorithm_class = MxaOE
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

# map_file= r"maps/random/random_map/random512-35-3.map"
# start_pos= (386,281) # optimal 171
# goal_pos=(397,397)


# map_file = r"maps/random/random_map/random512-20-8.map" # optimal 197
# start_pos = (416, 507) # open return (401,457) but need (405,460) # when (405, 461) expand , (405, 460) not go to open.
# goal_pos = (377, 353)  # in close see (401, 457) but return (405, 463)

# MxbaeMG not optimal.
# map_file = r"maps/random/random_map/random512-30-1.map"
# start_pos =(4,407) # optimal 194
# goal_pos =(140,385)

# map_file = r"maps/random/random_map/random512-40-9.map"
# start_pos = (226,424)
# goal_pos = (269,334)

# map_file = r"maps/random/random_map/random512-20-5.map"
# start_pos = (414,356) # optimal 139
# goal_pos = (381,256)

# map_file = r"maps/maze/maze_map/maze512-1-8.map"
# start_pos = (379,225) # optimal 98
# goal_pos = (357,217)

# map_file = r"maps/random/random_map/random512-30-8.map"
# start_pos = (219,60) # optimal 143 (216, 126)
# goal_pos = (221,173)

# map_file = r"maps/maze/maze_map/maze512-1-8.map"
# start_pos = (327,95) # optimal 76
# goal_pos = (333,85)

# map_file = r"maps/maze/maze_map/maze512-1-8.map"
# start_pos = (455,339) # optimal
# goal_pos = (439,323)

# map_file = r"maps/random/random_map/random512-30-6.map"
# start_pos = (355,210) # optimal 143 (216, 126)
# goal_pos = (271,231)

# ,159_198,232_186

# map_file = r"maps/maze/maze_map/maze512-32-3.map"
# start_pos = (109,367) # optimal 76 , bug re-open (167, 453)
# goal_pos = (172,451)

map_file = r"maps/custom/custom_map/maze512-32-3_snapshot_scaled2.map"
start_pos = (8, 4)      # bug reopen (38, 48) snapshot
goal_pos = (39, 46)

# map_file = r"maps/maze/maze_map/maze512-2-6.map"
# start_pos = (142,243) # optimal 76 , (167, 453)
# goal_pos = (122,266)

# map_file = r"maps/room/room_map/32room_002.map"
# start_pos = (444,468) # optimal 76 , (167, 453)
# goal_pos = (418,365)

# map_file = "maps/custom/custom_map/custom_small.map"
# start_pos = (0, 0)
# goal_pos = (3, 3)

# map_file = r"maps/maze/maze_map/maze512-2-6.map"
# start_pos = (434,116) # optimal 143 , (449, 76) re-open TD_multiEval
# goal_pos = (446,73)

# map_file = r"maps/warframe/warframe_map/FA1.3dmap"
# start_pos = (267,235,476) # optimal 166
# goal_pos = (241,273,374)

# map_file = r"maps/maze/maze_map/maze512-2-6.map"
# start_pos = (490,149) # re open (506, 124) optimal 104
# goal_pos = (501,112)
# start_pos =(203,4)
# goal_pos =(172,12)

# map_file = r"maps/warframe/warframe_map/A2.3dmap"
# start_pos = (267, 125, 147)  # optimal
# goal_pos = (270, 157, 135)

# map_file = "maps/maze/maze_map/maze512-2-9.map"
# start_pos = (148,145)       # MxbaeStar_MultiEval and mxbaele reopen error
# goal_pos = (158,145)

# map_file = "maps/maze/maze_map/maze512-2-9.map"
# start_pos = (104,152)
# goal_pos = (105,113)

map_file = "maps/custom/custom_map/reopen_demo_tiny.map"
start_pos = (15, 12)      # open-as-wall demo: watch (14,21), virtual wall (13,21)
goal_pos = (25, 12)

# TD_MultiEvalLE
# map_file = "maps/warframe/warframe_map/FA1.3dmap"
# start_pos = (192,254,307)
# goal_pos = (260,248,383)
# start_pos = (328,301,412)
# goal_pos = (334,230,300)


def run_gui_mode():
    runner = VisualizationRunner(width=1200, height=800, cell_size=28)
    runner.load_map(map_file)
    runner.set_start_goal(start_pos, goal_pos)
    runner.run(algorithm_class)


def run_debug_mode():
    runner = DebuggerVisualizationRunner(
        width=1200, height=800, cell_size=28, watch_pos=WATCH_NODE
    )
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


def run_watch_mode():
    """Run a single search and print live heuristic changes for WATCH_NODE.

    Each h change for the watched cell is printed as it happens. If the search
    hangs, Ctrl+C prints a partial history recap and exits cleanly.
    """
    is_3d = len(start_pos) == 3
    if is_3d:
        grid_map, dimensions = load_3d_vxl_to_1d_array(map_file)
    else:
        grid_map = load_map_to_grid(map_file)
        dimensions = (len(grid_map[0]) if grid_map else 0, len(grid_map))

    algo = algorithm_class(grid_map, start_pos, goal_pos, dimensions)
    algo.visualize = False

    HeuristicWatch.enable(WATCH_NODE)
    try:
        try:
            for _ in algo.search(Node(start_pos), Node(goal_pos)):
                pass
        except KeyboardInterrupt:
            print("\n[HeuristicWatch] Interrupted — partial history:")
        HeuristicWatch.dump()
    finally:
        HeuristicWatch.disable()


def run_admissibility_mode():
    """Run a single search with the AdmissibilityVerifier enabled.

    Flags every node whose Oracle heuristic exceeds the real-map shortest-path
    cost, then prints a summary and writes the violations to CSV.
    """
    is_3d = len(start_pos) == 3
    if is_3d:
        grid_map, dimensions = load_3d_vxl_to_1d_array(map_file)
        cols, rows, depth = dimensions
    else:
        grid_map = load_map_to_grid(map_file)
        rows = len(grid_map)
        cols = len(grid_map[0]) if grid_map else 0
        depth = 0
        dimensions = (cols, rows)

    algo = algorithm_class(grid_map, start_pos, goal_pos, dimensions)
    algo.visualize = False

    AdmissibilityVerifier.enable(grid_map, rows, cols, depth, is_3d)
    try:
        for _ in algo.search(Node(start_pos), Node(goal_pos)):
            pass
        AdmissibilityVerifier.dump()
        AdmissibilityVerifier.to_csv("tests/admissibility_violations.csv")
    finally:
        AdmissibilityVerifier.disable()


def run_fast_batch():
    scen_file = r"C:\Users\Roe\OneDrive\Desktop\Final degree project\mxbae_star02\maps\dao\dao_scan\lak304d.map.scen"
    maps_dir = "maps/"

    algorithms_to_compare = [MxaOE, MxaStar, MxbaeStar, MxbaeStar_TD, MxbaeMG, MG_MultiEval, MG_MultiEvalLE, MxbaeDIG, MxbaeDIGLE, DIG_MultiEval, DIG_MultiEvalLE]

    runner = FastRunner(csv_filename="tests/results.csv", timeout_seconds=600)
    runner.run_batch(scen_file, maps_dir, algorithms_to_compare)


def run_map_editor():
    import pygame
    from gui.algo_picker_runner import AlgoPickerRunner
    from gui.map_editor_runner import MapEditorRunner
    from gui.visualization_runner import VisualizationRunner

    custom_map_dir = os.path.join("maps", "custom", "custom_map")
    os.makedirs(custom_map_dir, exist_ok=True)

    session = None
    while True:
        session = MapEditorRunner(width=1200, height=800, session=session).run()
        if session is None:
            break

        while True:
            algo_class = AlgoPickerRunner(width=1200, height=800).run(session)
            if algo_class is None:
                break

            viz = VisualizationRunner(width=1200, height=800, cell_size=4)
            viz.load_grid(session.grid_map, session.map_name)
            viz.set_start_goal(session.start_pos, session.goal_pos)
            viz.run(algo_class, quit_pygame=False)

    if pygame.get_init():
        pygame.quit()


if __name__ == "__main__":
    if not os.path.exists("maps"):
        os.makedirs("maps")

    # run_watch_mode()
    # run_admissibility_mode()
    run_debug_mode()
    # run_gui_mode()
    # run_fast_single()
    # run_fast_batch()
    # run_map_editor()