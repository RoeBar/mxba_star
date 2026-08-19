"""Entry point: opens the launcher GUI.

Pick a saved scenario, an algorithm and a mode (step through it in the debug
visualizer, or time it headlessly), then read the statistics back in the launcher.
Scenarios live in tests/scenario_lists/library.json.
"""

from core.launcher.app import run_launcher

if __name__ == "__main__":
    run_launcher()
