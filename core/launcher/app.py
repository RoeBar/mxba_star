"""Launcher loop: open the multi-screen GUI and dispatch runs from it.

The pygame window in gui/launcher/app_window.py owns the screen stack. Runs are
executed inside try/except so a failed search lands on the error screen.
"""

from dataclasses import dataclass
from typing import Optional, Type

from core.launcher.library import Scenario, load_library

MODE_VISUALIZE = "visualize"
MODE_FAST = "fast"


@dataclass
class LaunchRequest:
    """What the run-setup screen asked for."""

    scenario: Scenario
    algorithm_class: Type
    algorithm_name: str
    mode: str = MODE_FAST
    watch_enabled: bool = False
    verify_admissibility: bool = False
    timeout_seconds: int = 600


def run_launcher(library_path: Optional[str] = None) -> None:
    """Entry point behind `python main.py`."""
    from gui.launcher.app_window import AppWindow

    library = load_library(library_path) if library_path else load_library()
    AppWindow(library).run()
