"""The two ways to run a scenario: step through it in the GUI, or time it headlessly.

Both apply the launcher's optional debug tools (HeuristicWatch on the scenario's
watch node, AdmissibilityVerifier on the Oracle heuristic) around the search.
"""

import os
from typing import Any, Dict, List, Optional, Tuple, Type

from core.debug.admissibility_verifier import AdmissibilityVerifier
from core.debug.heuristic_watch import HeuristicWatch
from core.fast_runner import FastRunner
from core.launcher.library import PROJECT_ROOT, Scenario
from core.map_loader import load_3d_vxl_to_1d_array, load_map_to_grid

RESULTS_CSV = "tests/results.csv"
VIOLATIONS_CSV = os.path.join(PROJECT_ROOT, "tests", "admissibility_violations.csv")
DEFAULT_TIMEOUT_SECONDS = 600


def load_scenario_grid(scenario: Scenario) -> Tuple[List, Tuple[int, ...]]:
    """Load a scenario's map, picking the loader from the coordinate length."""
    if scenario.is_3d:
        return load_3d_vxl_to_1d_array(scenario.map_path)

    grid_map = load_map_to_grid(scenario.map_path)
    dimensions = (len(grid_map[0]) if grid_map else 0, len(grid_map))
    return grid_map, dimensions


def gui_mode(
    scenario: Scenario,
    algorithm_class: Type,
    watch_enabled: bool = True,
) -> None:
    """Step through the search in the time-travel debug visualizer.

    2D only: the visualizer parses text .map files and has no voxel renderer.
    """
    from gui.debug_visualization_runner import DebuggerVisualizationRunner

    watch_pos = scenario.watch_node if watch_enabled else None
    runner = DebuggerVisualizationRunner(
        width=1200, height=800, cell_size=28, watch_pos=watch_pos
    )
    runner.load_map(scenario.map_path)
    runner.set_start_goal(scenario.start, scenario.goal)
    runner.run(algorithm_class)


def fast_single(
    scenario: Scenario,
    algorithm_class: Type,
    watch_enabled: bool = False,
    verify_admissibility: bool = False,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
) -> Dict[str, Any]:
    """Run the scenario headlessly and return the statistics dict.

    Results are appended to tests/results.csv by FastRunner.
    """
    grid_map, dimensions = load_scenario_grid(scenario)

    watch_pos: Optional[Tuple[int, ...]] = scenario.watch_node if watch_enabled else None
    if watch_pos is not None:
        HeuristicWatch.enable(watch_pos)

    if verify_admissibility:
        if scenario.is_3d:
            cols, rows, depth = dimensions
        else:
            cols, rows = dimensions
            depth = 0
        AdmissibilityVerifier.enable(grid_map, rows, cols, depth, scenario.is_3d)

    try:
        runner = FastRunner(csv_filename=RESULTS_CSV, timeout_seconds=timeout_seconds)
        stats = runner.run_single(
            1,
            scenario.map_name,
            grid_map,
            scenario.start,
            scenario.goal,
            algorithm_class,
            dimensions=dimensions,
        )

        if verify_admissibility:
            AdmissibilityVerifier.dump()
            AdmissibilityVerifier.to_csv(VIOLATIONS_CSV)
            stats = dict(stats)
            stats["admissibility_checks"] = AdmissibilityVerifier.checks
            stats["admissibility_violations"] = AdmissibilityVerifier.flagged

        if watch_pos is not None:
            HeuristicWatch.dump()

        return stats
    except KeyboardInterrupt:
        print("\n[launcher] Run interrupted.")
        if watch_pos is not None:
            HeuristicWatch.dump()
        return {"algorithm": algorithm_class.__name__, "cost": "INTERRUPTED"}
    finally:
        if watch_pos is not None:
            HeuristicWatch.disable()
        if verify_admissibility:
            AdmissibilityVerifier.disable()
