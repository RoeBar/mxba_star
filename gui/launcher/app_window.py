"""Owns the pygame window and walks the launcher screen stack."""

import traceback
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple

import pygame

from core.launcher.app import LaunchRequest
from core.launcher.benchmark_control import BenchmarkConfig, BenchmarkProcess
from core.launcher.library import Library, Scenario, save_library
from core.launcher.runners import fast_single, gui_mode
from core.launcher.scen_browser import MapInfo
from gui.launcher import theme as T
from gui.launcher.benchmark_screens import (
    BenchNewListScreen,
    BenchPickScreen,
    BenchRetryTimeoutScreen,
    BenchRunningScreen,
    BenchSetupScreen,
    BenchStatsScreen,
)
from gui.launcher.screens import (
    ErrorScreen,
    HomeScreen,
    PickMapScreen,
    PickScenScreen,
    RunDoneScreen,
    RunSetupScreen,
    RunningScreen,
    StatsScreen,
    StoredScreen,
)


@dataclass
class Session:
    scenario: Optional[Scenario] = None
    from_new: bool = False
    map_info: Optional[MapInfo] = None
    request: Optional[LaunchRequest] = None
    last_stats: Optional[Dict[str, Any]] = None
    error_message: str = ""
    error_traceback: str = ""
    library_dirty: bool = False
    stored_index: int = 0
    modal_rects: Tuple[pygame.Rect, pygame.Rect] = field(default_factory=lambda: (pygame.Rect(0, 0, 0, 0), pygame.Rect(0, 0, 0, 0)))
    bench_config: Optional[BenchmarkConfig] = None
    bench_process: Optional[BenchmarkProcess] = None
    bench_resume: bool = False
    bench_list_file: str = ""
    bench_pick_banner: str = ""
    bench_pick_banner_kind: str = "info"
    bench_retry_run: str = ""


class AppWindow:
    """One window, many screens. Esc goes back; only Home Quit leaves the app."""

    def __init__(self, library: Library, width: int = 1200, height: int = 800) -> None:
        self.library = library
        self.width = width
        self.height = height
        self.session = Session()
        self.running = True
        self.current = "home"
        self.surface: Optional[pygame.Surface] = None
        self.clock: Optional[pygame.time.Clock] = None
        self.fonts: Dict[str, pygame.font.Font] = {}
        self.screens = {
            "home": HomeScreen(self),
            "stored": StoredScreen(self),
            "pick_map": PickMapScreen(self),
            "pick_scen": PickScenScreen(self),
            "setup": RunSetupScreen(self),
            "running": RunningScreen(self),
            "run_done": RunDoneScreen(self),
            "stats": StatsScreen(self),
            "error": ErrorScreen(self),
            "bench_pick": BenchPickScreen(self),
            "bench_new_list": BenchNewListScreen(self),
            "bench_setup": BenchSetupScreen(self),
            "bench_retry": BenchRetryTimeoutScreen(self),
            "bench_running": BenchRunningScreen(self),
            "bench_stats": BenchStatsScreen(self),
        }

    def save_library(self) -> None:
        save_library(self.library)
        self.session.library_dirty = False
        print(f"[launcher] Saved {self.library.path}")

    def _init_display(self) -> None:
        if not pygame.get_init():
            pygame.init()
        self.surface = pygame.display.set_mode((self.width, self.height))
        pygame.display.set_caption("MXBA* Launcher")
        self.clock = pygame.time.Clock()
        self.fonts = {
            "hero": pygame.font.SysFont("Arial", 32),
            "title": pygame.font.SysFont("Arial", T.TITLE_SIZE),
            "body": pygame.font.SysFont("Arial", T.BODY_SIZE),
            "small": pygame.font.SysFont("Arial", T.SMALL_SIZE),
        }

    def goto(self, name: Optional[str]) -> None:
        if name is None:
            return
        if name == "quit":
            self.running = False
            return
        if name == "run_fast":
            self._run_fast()
            return
        if name == "run_viz":
            self._run_viz()
            return
        if self.current == "stored" and name != "stored":
            self.screens["stored"].leave()
        self.current = name
        self.screens[name].enter()

    def _draw_frame(self) -> None:
        self.surface.fill(T.BG)
        self.screens[self.current].draw(self.surface)
        pygame.display.flip()

    def _run_fast(self) -> None:
        req = self.session.request
        if req is None:
            self.goto("error")
            return
        self.current = "running"
        self.screens["running"].enter()
        self._draw_frame()
        pygame.event.pump()
        try:
            self.session.last_stats = fast_single(
                req.scenario,
                req.algorithm_class,
                watch_enabled=req.watch_enabled,
                verify_admissibility=req.verify_admissibility,
                timeout_seconds=req.timeout_seconds,
            )
            self.goto("run_done")
        except Exception as exc:
            self._capture_error(exc)
            self.goto("error")

    def _run_viz(self) -> None:
        req = self.session.request
        if req is None:
            self.goto("error")
            return
        if pygame.get_init():
            pygame.quit()
        try:
            gui_mode(req.scenario, req.algorithm_class, watch_enabled=req.watch_enabled)
            self._init_display()
            self.goto("home")
        except Exception as exc:
            self._capture_error(exc)
            self._init_display()
            self.goto("error")

    def _capture_error(self, exc: BaseException) -> None:
        tb = traceback.format_exc()
        self.session.error_message = f"{type(exc).__name__}: {exc}"
        self.session.error_traceback = tb
        print(f"[launcher] {self.session.error_message}")
        print(tb)

    def run(self) -> None:
        self._init_display()
        self.screens["home"].enter()
        try:
            while self.running:
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        self.running = False
                        break
                    nxt = self.screens[self.current].handle_event(event)
                    if nxt:
                        self.goto(nxt)
                if not self.running:
                    break
                tick = getattr(self.screens[self.current], "tick", None)
                if tick:
                    nxt = tick()
                    if nxt:
                        self.goto(nxt)
                self._draw_frame()
                self.clock.tick(60)
        finally:
            proc = self.session.bench_process
            if proc is not None:
                try:
                    proc.stop()
                except Exception:
                    pass
            if self.current == "stored":
                try:
                    self.screens["stored"].leave()
                except Exception:
                    pass
            if pygame.get_init():
                pygame.quit()
            print("[launcher] Bye.")
