"""
Time-Travel Debug Mode visualization runner.

Subclasses `VisualizationRunner` and routes stepping through a
`DebugController` so that the user can step forward and backward
through one EXP iteration at a time. The board rendering is
inherited; only the metrics panel and the input handling are
overridden.
"""

import math
import time
from typing import List, Optional, Tuple

import pygame

from core.data_structures.Node import Node
from core.debug.debug_controller import DebugController
from core.debug.heuristic_watch import HeuristicWatch
from gui.visualization_runner import VisualizationRunner, COLORS


class DebuggerVisualizationRunner(VisualizationRunner):
    """
    Time-travel debugger.

    Controls:
      - Right arrow: Step / hold to advance slowly (~4/s)
      - Left arrow:  Step back / hold to rewind slowly (~4/s)
      - R:           Reset search
      - Mouse:       Pan / zoom (inherited)
      - Esc:         Quit
    """

    CLICK_DRAG_THRESHOLD_PX = 5

    def __init__(self, width=1200, height=800, cell_size=None, watch_pos: Optional[Tuple[int, int]] = None):
        super().__init__(width=width, height=height, cell_size=cell_size)
        self.controller: DebugController = None
        # Debug mode starts paused; Space toggles frame-by-frame auto-play.
        self.paused = True
        self.playing = False
        # Grid pick: (row, col), same convention as Node.position / start_pos.
        self.picked_grid_pos: Optional[Tuple[int, int]] = None
        self.watch_pos = watch_pos
        self.h_drop_caption: Optional[str] = None
        self._active_drag_button: Optional[int] = None
        self._left_press_pos: Optional[Tuple[int, int]] = None
        self._left_drag_armed: bool = False
        self._hold_forward = False
        self._hold_back = False
        self._hold_repeat_delay = 0.35
        self._hold_step_interval = 0.25
        self._hold_step_at = 0.0

    # region Setup

    def _reset_search(self) -> None:
        """Build a DebugController and prime it to the initial-state yield."""
        HeuristicWatch.disable()
        if self.watch_pos is not None:
            HeuristicWatch.enable(self.watch_pos)

        self.controller = DebugController(
            self.AlgorithmClass,
            self.grid_map,
            self.start_pos,
            self.goal_pos,
        )

        # Expose the underlying algorithm so the inherited `_draw()` logic
        # (which reads algo.open_f / closed_f / wall_list etc.) works
        # unchanged. With trackers attached, those attributes are now
        # transparent proxies.
        self.algorithm = self.controller.algorithm

        # No raw generator usage in debug mode.
        self.generator = None

        self.current_state = {}
        self.final_path = []
        self.final_cost = None
        self.elapsed_time = 0.0
        self.logged = False
        self.paused = True
        self.playing = False
        self.error_status = None
        self.h_drop_caption = None
        if self.algorithm is not None:
            self.algorithm.h_drop_caption = None
        self.picked_grid_pos = None
        self._active_drag_button = None
        self._left_press_pos = None
        self._left_drag_armed = False
        self.is_dragging = False
        self._hold_forward = False
        self._hold_back = False
        self._hold_step_at = 0.0

        print(f"--- Debug Mode: {self.AlgorithmClass.__name__} ---")
        if self.watch_pos is not None:
            print(f"--- Watching cell {self.watch_pos} for h-drop ---")
        if self.controller is not None and self.controller.error:
            self.error_status = self.controller.error
            print(f"--- Startup error: {self.controller.error} ---")

    # endregion

    # region Input

    def _screen_to_grid_pos(self, mx: int, my: int) -> Optional[Tuple[int, int]]:
        """Map viewport (mx, my) -> (row, col). None if outside map or grid."""
        if mx < 0 or my < 0 or mx >= self.map_area_w or my >= self.map_area_h:
            return None
        col = int(math.floor((mx - self.camera_x) / self.cell_size))
        row = int(math.floor((my - self.camera_y) / self.cell_size))
        if not self.grid_map:
            return None
        if row < 0 or col < 0 or row >= len(self.grid_map) or col >= len(self.grid_map[0]):
            return None
        return (row, col)

    def _handle_input(self) -> None:
        thr = self.CLICK_DRAG_THRESHOLD_PX
        thr_sq = thr * thr
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False

            # Mouse panning / pick
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if self.is_dragging:
                    continue
                if event.button == 1:
                    self._active_drag_button = 1
                    self._left_press_pos = event.pos
                    self._left_drag_armed = False
                    self.is_dragging = True
                    self.last_mouse_pos = event.pos
                elif event.button == 2:
                    self._active_drag_button = 2
                    self.is_dragging = True
                    self.last_mouse_pos = event.pos

            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1 and self._active_drag_button == 1:
                    if (
                        not self._left_drag_armed
                        and self._left_press_pos is not None
                    ):
                        mx, my = self._left_press_pos
                        if 0 <= mx < self.map_area_w and 0 <= my < self.map_area_h:
                            picked = self._screen_to_grid_pos(mx, my)
                            if picked is not None:
                                self.picked_grid_pos = picked
                                rows = _picked_cell_gh_rows(self.algorithm, picked)
                                if rows:
                                    extra = " | ".join(f"{lbl}: {gh}" for lbl, gh in rows)
                                    print(f"Picked cell (row, col): {picked} | {extra}")
                                else:
                                    print(
                                        f"Picked cell (row, col): {picked} | "
                                        "f,g,h: not in open/closed"
                                    )
                    self.is_dragging = False
                    self._active_drag_button = None
                    self._left_press_pos = None
                    self._left_drag_armed = False
                elif event.button == 2 and self._active_drag_button == 2:
                    self.is_dragging = False
                    self._active_drag_button = None

            elif event.type == pygame.MOUSEMOTION:
                if not self.is_dragging or self._active_drag_button is None:
                    continue
                if self._active_drag_button == 2:
                    dx = event.pos[0] - self.last_mouse_pos[0]
                    dy = event.pos[1] - self.last_mouse_pos[1]
                    self.camera_x += dx
                    self.camera_y += dy
                    self.last_mouse_pos = event.pos
                elif self._active_drag_button == 1 and self._left_press_pos is not None:
                    px, py = self._left_press_pos
                    ex, ey = event.pos
                    dist_sq = (ex - px) * (ex - px) + (ey - py) * (ey - py)
                    if not self._left_drag_armed:
                        if dist_sq >= thr_sq:
                            self._left_drag_armed = True
                            self.last_mouse_pos = event.pos
                    else:
                        dx = event.pos[0] - self.last_mouse_pos[0]
                        dy = event.pos[1] - self.last_mouse_pos[1]
                        self.camera_x += dx
                        self.camera_y += dy
                        self.last_mouse_pos = event.pos

            # Mouse zoom
            elif event.type == pygame.MOUSEWHEEL:
                mouse_x, mouse_y = pygame.mouse.get_pos()
                if mouse_x < self.map_area_w:
                    old_cell_size = self.cell_size
                    zoom_factor = 1.1 if event.y > 0 else 0.9
                    self.cell_size *= zoom_factor
                    self.cell_size = max(0.5, min(self.cell_size, 100.0))
                    world_x = (mouse_x - self.camera_x) / old_cell_size
                    world_y = (mouse_y - self.camera_y) / old_cell_size
                    self.camera_x = mouse_x - (world_x * self.cell_size)
                    self.camera_y = mouse_y - (world_y * self.cell_size)

            # Step keys
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.running = False

                elif event.key == pygame.K_RIGHT:
                    if self.controller is not None:
                        t0 = time.perf_counter()
                        self._safe_step_forward()
                        self.elapsed_time += (time.perf_counter() - t0)
                        self._after_step()
                    now = time.perf_counter()
                    self._hold_forward = True
                    self._hold_back = False
                    self._hold_step_at = now + self._hold_repeat_delay

                elif event.key == pygame.K_LEFT:
                    if self.controller is not None:
                        self.controller.step_back()
                        self._sync_path_from_controller()
                    now = time.perf_counter()
                    self._hold_back = True
                    self._hold_forward = False
                    self._hold_step_at = now + self._hold_repeat_delay

                elif event.key == pygame.K_r:
                    self._reset_search()

                elif event.key == pygame.K_SPACE:
                    if self.controller is not None and self.controller.can_step_forward:
                        self.playing = not self.playing

            elif event.type == pygame.KEYUP:
                if event.key == pygame.K_RIGHT:
                    self._hold_forward = False
                elif event.key == pygame.K_LEFT:
                    self._hold_back = False

    def _safe_step_forward(self) -> bool:
        """Step forward; never let an unexpected exception kill the GUI."""
        if self.controller is None:
            return False
        try:
            return self.controller.step_forward()
        except Exception as exc:
            import traceback
            traceback.print_exc()
            self.error_status = f"{type(exc).__name__}: {exc}"
            self.playing = False
            self.paused = True
            print(f"[Debug] Caught unexpected error: {self.error_status}")
            return False

    def _after_step(self) -> None:
        """Sync path, surface algorithm errors, auto-pause on h-drop."""
        self._sync_path_from_controller()
        if self.controller is not None and self.controller.error:
            self.error_status = self.controller.error
            self.playing = False
            self.paused = True
        event = HeuristicWatch.consume_h_drop()
        if event is None:
            return
        caption = event.get("caption") or HeuristicWatch.h_drop_caption
        self.h_drop_caption = caption
        if self.algorithm is not None:
            self.algorithm.h_drop_caption = caption
        self.playing = False
        self.paused = True
        print(f"[Debug] Auto-paused on h-drop: {caption}")

    def _process_held_steps(self) -> None:
        if self.controller is None:
            return
        now = time.perf_counter()
        if now < self._hold_step_at:
            return

        if self._hold_forward and not self._hold_back:
            if not self.controller.can_step_forward:
                self._hold_forward = False
                return
            t0 = time.perf_counter()
            self._safe_step_forward()
            self.elapsed_time += (time.perf_counter() - t0)
            self._after_step()
        elif self._hold_back and not self._hold_forward:
            if not self.controller.can_step_back:
                self._hold_back = False
                return
            self.controller.step_back()
            self._sync_path_from_controller()
        else:
            return

        self._hold_step_at = now + self._hold_step_interval

    def _sync_path_from_controller(self) -> None:
        """Keep the runner's path/cost outputs in sync with the controller."""
        if self.controller is None:
            return
        at_end = (
            self.controller.done
            and self.controller.iter_idx >= self.controller.head_idx
        )
        if at_end:
            self.final_path = list(self.controller.final_path)
            self.final_cost = self.controller.final_cost
            if not self.logged and self.final_cost is not None:
                self._log_results()
                self.logged = True
        else:
            # Scrubbing away from the terminal state: hide the final path.
            self.final_path = []

    # endregion

    # region Render

    def run(self, AlgorithmClass) -> None:
        """Render every frame; advance on key input or auto-play."""
        self.AlgorithmClass = AlgorithmClass
        self._reset_search()

        while self.running:
            self._handle_input()
            if self.controller is not None:
                self._process_held_steps()
                if (
                    self.playing
                    and self.controller.can_step_forward
                    and not (self._hold_forward or self._hold_back)
                ):
                    t0 = time.perf_counter()
                    self._safe_step_forward()
                    self.elapsed_time += (time.perf_counter() - t0)
                    self._after_step()
                if not self.controller.can_step_forward:
                    self.playing = False
            self._draw()
            self.clock.tick(self.fps)

        pygame.quit()

    def _draw_panel(self) -> None:
        """Replaces the parent panel with a metrics-focused dashboard."""
        panel_rect = pygame.Rect(self.width - self.panel_width, 0, self.panel_width, self.height)
        pygame.draw.rect(self.screen, (40, 40, 40), panel_rect)
        pygame.draw.line(self.screen, COLORS['GRID'],
                         (self.width - self.panel_width, 0),
                         (self.width - self.panel_width, self.height))

        y = 15
        line_height = 22

        def draw_text(text, val="", indent=0, color=COLORS['TEXT']):
            nonlocal y
            display_str = f"{' ' * indent}{text}: {val}" if val != "" else f"{' ' * indent}{text}"
            label_surf = self.font.render(display_str, True, color)
            self.screen.blit(label_surf, (self.width - self.panel_width + 10, y))
            y += line_height

        # Header
        draw_text("Algorithm", self.AlgorithmClass.__name__ if self.AlgorithmClass else "None")
        draw_text("Mode", "DEBUG (time-travel)")
        status = self.error_status if self.error_status else (
            "PAUSED" if self.paused and not self.playing else ("PLAYING" if self.playing else "READY")
        )
        status_color = COLORS['CAPTION'] if self.error_status else COLORS['TEXT']
        draw_text("Status", status, color=status_color)
        draw_text("Space=Play/Pause")
        draw_text("Right=Step/Fwd hold  Left=Back hold")
        draw_text("Hold step rate", "~4/s")
        draw_text("R=Reset")
        draw_text("Auto-Play", "ON" if self.playing else "OFF")
        draw_text("Pan", "drag L/M  Zoom=scroll")
        draw_text("Pick", "short L-click map (row,col)")
        if self.error_status:
            y += 4
            draw_text("--- ERROR (step back / R) ---", color=COLORS['CAPTION'])
            words = str(self.error_status).split()
            line = ""
            for word in words:
                trial = f"{line} {word}".strip()
                if len(trial) > 32 and line:
                    draw_text(line, color=COLORS['CAPTION'])
                    line = word
                else:
                    line = trial
            if line:
                draw_text(line, color=COLORS['CAPTION'])
        y += 8

        draw_text("--- Picked cell ---")
        if self.picked_grid_pos is not None:
            pr, pc = self.picked_grid_pos
            draw_text("Grid (row,col)", f"({pr}, {pc})")
            if (
                self.grid_map
                and 0 <= pr < len(self.grid_map)
                and 0 <= pc < len(self.grid_map[0])
            ):
                cell_lbl = "wall" if self.grid_map[pr][pc] else "free"
                draw_text("Cell type", cell_lbl)
            gh_rows = _picked_cell_gh_rows(self.algorithm, self.picked_grid_pos)
            if gh_rows:
                draw_text("Node f,g,h", "", indent=0)
                for lbl, gh in gh_rows:
                    draw_text(lbl, gh, indent=2)
            elif self.algorithm is not None:
                draw_text("Node f,g,h", "not in open/closed")
        else:
            draw_text("Grid (row,col)", "-")
        y += 8

        # Live Metrics block (the one the user requested)
        ctrl = self.controller
        if ctrl is not None:
            bi = ctrl.is_bidirectional
            draw_text("--- Live Metrics ---")
            if bi:
                up = ctrl.up
                up_str = "Inf" if up == float('inf') else up
                draw_text("UP", up_str)
                draw_text("LB", ctrl.lb)
                draw_text("Forward f_min", _fmt(ctrl.forward_f_min))
                draw_text("Backward f_min", _fmt(ctrl.backward_f_min))
            else:
                draw_text("Open f_min", _fmt(ctrl.forward_f_min))
            y += 8

            # Timeline position
            draw_text("--- Timeline ---")
            draw_text("Iter idx", f"{ctrl.iter_idx} / {ctrl.head_idx}")
            if bi:
                draw_text("Direction", _direction_str(getattr(self.algorithm, 'direction', -1)))
            else:
                draw_text("Direction", "Uni")
            cur = ctrl.current_node
            draw_text("Current Node", cur.position if cur is not None else "-")
            y += 8

            # Frontier sizes
            draw_text("--- Frontiers ---")
            if bi:
                of = getattr(self.algorithm, 'open_f', None)
                ob = getattr(self.algorithm, 'open_b', None)
                cf = getattr(self.algorithm, 'closed_f', None)
                cb = getattr(self.algorithm, 'closed_b', None)
                draw_text("Open Forward", len(of) if of is not None else 0, indent=2)
                draw_text("Open Backward", len(ob) if ob is not None else 0, indent=2)
                draw_text("Closed Forward", len(cf) if cf is not None else 0, indent=2)
                draw_text("Closed Backward", len(cb) if cb is not None else 0, indent=2)
            else:
                ol = getattr(self.algorithm, 'open_list', None)
                cl = getattr(self.algorithm, 'closed_list', None)
                draw_text("Open", len(ol) if ol is not None else 0, indent=2)
                draw_text("Closed", len(cl) if cl is not None else 0, indent=2)
            y += 8

            # Sensing
            draw_text("--- Sensing ---")
            draw_text("Walls", len(getattr(self.algorithm, 'wall_list', set())), indent=2)
            draw_text("Sensed cells", len(getattr(self.algorithm, 'sensing', set())), indent=2)
            y += 8

            # Oracle open-as-wall story
            query = getattr(self.algorithm, 'latest_oracle_query', None)
            blocked = getattr(self.algorithm, 'latest_oracle_open_blocked', None)
            if query is not None:
                draw_text("--- Last Oracle ---")
                pos, g_q, h_q = query
                draw_text("Query cell", str(pos), indent=2)
                draw_text("Query g", str(g_q), indent=2)
                draw_text("Reported h", str(h_q), indent=2)
                n_blocked = len(blocked) if blocked is not None else 0
                draw_text("Open-as-wall #", str(n_blocked), indent=2)
                if blocked:
                    sample = sorted(blocked)[:3]
                    draw_text("Blocked e.g.", str(sample), indent=2)
                y += 8

            caption = self.h_drop_caption or getattr(self.algorithm, 'h_drop_caption', None)
            if caption:
                draw_text("--- H-DROP (auto-paused) ---", color=COLORS['CAPTION'])
                words = str(caption).split()
                line = ""
                for word in words:
                    trial = f"{line} {word}".strip()
                    if len(trial) > 32 and line:
                        draw_text(line, color=COLORS['CAPTION'])
                        line = word
                    else:
                        line = trial
                if line:
                    draw_text(line, color=COLORS['CAPTION'])
                y += 8

            # Search totals
            draw_text("--- Totals ---")
            draw_text("Expanded", getattr(self.algorithm, 'nodes_expanded', 0), indent=2)
            draw_text("Generated", getattr(self.algorithm, 'nodes_generated', 0), indent=2)
            if bi:
                draw_text("Direction Flips", getattr(self.algorithm, 'direction_flip_count', 0), indent=2)
            y += 8

            # Result
            draw_text("--- Result ---")
            if ctrl.error:
                draw_text("Final Cost", "ERROR", color=COLORS['CAPTION'])
            else:
                cost_str = self.final_cost if self.final_cost is not None else (
                    "FINISHED" if ctrl.done else "Searching..."
                )
                draw_text("Final Cost", cost_str)

    # endregion


def _format_gh_node(node: Optional[Node]) -> str:
    if node is None:
        return "-"
    f_s = "-" if node.f is None else str(node.f)
    g_s = "-" if node.g is None else str(node.g)
    h_s = "-" if node.h is None else str(node.h)
    return f"f={f_s} g={g_s} h={h_s}"


def _picked_cell_gh_rows(
    algo,
    pos: Optional[Tuple[int, ...]],
) -> List[Tuple[str, str]]:
    """Labels and f,g,h strings for each open/closed structure containing `pos`."""
    rows: List[Tuple[str, str]] = []
    if algo is None or pos is None:
        return rows

    def add_open(label: str, ol) -> None:
        if ol is None or not hasattr(ol, "get"):
            return
        n = ol.get(pos)
        if n is not None:
            rows.append((label, _format_gh_node(n)))

    def add_closed(label: str, cd) -> None:
        if cd is None or not hasattr(cd, "get"):
            return
        n = cd.get(pos)
        if n is not None:
            rows.append((label, _format_gh_node(n)))

    add_open("Fwd open", getattr(algo, "open_f", None))
    add_open("Back open", getattr(algo, "open_b", None))
    add_closed("Fwd closed", getattr(algo, "closed_f", None))
    add_closed("Back closed", getattr(algo, "closed_b", None))
    add_open("Open", getattr(algo, "open_list", None))
    add_closed("Closed", getattr(algo, "closed_list", None))
    return rows


def _fmt(v) -> str:
    if v is None:
        return "-"
    if isinstance(v, float) and v == float('inf'):
        return "Inf"
    return str(v)


def _direction_str(d: int) -> str:
    if d == 0:
        return "Forward"
    if d == 1:
        return "Backward"
    return "-"
