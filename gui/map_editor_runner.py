"""
2D map editor with obstacle painting, start/goal placement,
.map export, and scenario CSV export.
"""

import copy
import math
import os
from typing import List, Optional, Tuple

import pygame

from core.map_loader import create_empty_grid, load_map_to_grid, save_map_to_file
from core.map_session import MapSession
from core.scenario_writer import (
    default_scenario_csv_path,
    relative_map_path,
    write_scenario_csv,
)
from gui.visualization_runner import COLORS

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_MAP_DIR = os.path.join(PROJECT_ROOT, "maps", "custom", "custom_map")

EDIT_MODES = ("Wall", "Start", "Goal")
UNDO_LIMIT = 50


class MapEditorRunner:
    """Pygame-based 2D map builder (no algorithm execution)."""

    CLICK_DRAG_THRESHOLD_PX = 5

    def __init__(
        self,
        width: int = 1200,
        height: int = 800,
        cell_size: Optional[float] = None,
        session: Optional[MapSession] = None,
    ):
        if not pygame.get_init():
            pygame.init()
        self.width = width
        self.height = height
        self.panel_width = 300
        self.map_area_w = self.width - self.panel_width
        self.map_area_h = self.height

        self.screen = pygame.display.set_mode((self.width, self.height))
        pygame.display.set_caption("Map Builder")
        self.font = pygame.font.SysFont("Arial", 16)
        self.small_font = pygame.font.SysFont("Arial", 14)
        self.clock = pygame.time.Clock()
        self.fps = 60

        self.running = True
        self._session_result: Optional[MapSession] = None
        self._quit_app = False
        self.status_hint = ""

        self.grid_map: List[List[int]] = []
        self.map_name = "untitled"
        self.map_file_path: Optional[str] = None
        self.dirty = False

        self.start_pos: Optional[Tuple[int, int]] = None
        self.goal_pos: Optional[Tuple[int, int]] = None
        self.scenarios: List[Tuple[Tuple[int, int], Tuple[int, int]]] = []

        self.edit_mode_index = 0
        self.hover_grid_pos: Optional[Tuple[int, int]] = None

        self.cell_size = cell_size if cell_size is not None else 20.0
        self.camera_x = 0.0
        self.camera_y = 0.0
        self.is_dragging = False
        self.last_mouse_pos = (0, 0)
        self._active_drag_button: Optional[int] = None
        self._left_press_pos: Optional[Tuple[int, int]] = None
        self._left_drag_armed = False
        self._painting = False

        self._undo_stack: List[List[List[int]]] = []
        self._redo_stack: List[List[List[int]]] = []

        if session is not None:
            self._restore_session(session)
        else:
            self._new_map(32, 32)

    def _restore_session(self, session: MapSession) -> None:
        self.grid_map = copy.deepcopy(session.grid_map)
        self.map_name = session.map_name
        self.map_file_path = session.map_file_path
        self.start_pos = session.start_pos
        self.goal_pos = session.goal_pos
        self.scenarios = list(session.scenarios)
        self.dirty = False
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._fit_camera_to_map()
        print(f"Restored map: {self.map_name}")

    def _new_map(self, rows: int, cols: int) -> None:
        self.grid_map = create_empty_grid(rows, cols)
        self.map_name = "untitled"
        self.map_file_path = None
        self.dirty = False
        self.start_pos = None
        self.goal_pos = None
        self.scenarios = []
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._fit_camera_to_map()
        print(f"New map: {rows}x{cols}")

    def _fit_camera_to_map(self) -> None:
        if not self.grid_map:
            return
        rows = len(self.grid_map)
        cols = len(self.grid_map[0])
        self.cell_size = max(1.0, min(40.0, min(self.map_area_w / cols, self.map_area_h / rows)))
        map_pixel_w = cols * self.cell_size
        map_pixel_h = rows * self.cell_size
        self.camera_x = (self.map_area_w - map_pixel_w) / 2
        self.camera_y = (self.map_area_h - map_pixel_h) / 2

    def _load_map_from_path(self, file_path: str) -> None:
        self.grid_map = load_map_to_grid(file_path)
        self.map_name = os.path.basename(file_path)
        self.map_file_path = os.path.abspath(file_path)
        self.dirty = False
        self.start_pos = None
        self.goal_pos = None
        self.scenarios = []
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._fit_camera_to_map()
        rows = len(self.grid_map)
        cols = len(self.grid_map[0]) if self.grid_map else 0
        print(f"Map loaded: {self.map_name} ({rows}x{cols})")

    def _save_map_to_path(self, file_path: str) -> None:
        save_map_to_file(self.grid_map, file_path)
        self.map_name = os.path.basename(file_path)
        self.map_file_path = os.path.abspath(file_path)
        self.dirty = False
        print(f"Map saved: {relative_map_path(file_path)}")

    def _push_undo(self) -> None:
        self._undo_stack.append(copy.deepcopy(self.grid_map))
        if len(self._undo_stack) > UNDO_LIMIT:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def _undo(self) -> None:
        if not self._undo_stack:
            return
        self._redo_stack.append(copy.deepcopy(self.grid_map))
        self.grid_map = self._undo_stack.pop()
        self.dirty = True

    def _redo(self) -> None:
        if not self._redo_stack:
            return
        self._undo_stack.append(copy.deepcopy(self.grid_map))
        self.grid_map = self._redo_stack.pop()
        self.dirty = True

    def _mark_dirty(self) -> None:
        self.dirty = True

    def _screen_to_grid_pos(self, mx: int, my: int) -> Optional[Tuple[int, int]]:
        if mx < 0 or my < 0 or mx >= self.map_area_w or my >= self.map_area_h:
            return None
        col = int(math.floor((mx - self.camera_x) / self.cell_size))
        row = int(math.floor((my - self.camera_y) / self.cell_size))
        if not self.grid_map:
            return None
        if row < 0 or col < 0 or row >= len(self.grid_map) or col >= len(self.grid_map[0]):
            return None
        return (row, col)

    def _apply_edit_at(self, pos: Tuple[int, int], button: int) -> None:
        row, col = pos
        mode = EDIT_MODES[self.edit_mode_index]

        if mode == "Wall":
            value = 1 if button == 1 else 0
            if self.grid_map[row][col] != value:
                if not self._painting:
                    self._push_undo()
                    self._painting = True
                self.grid_map[row][col] = value
                self._mark_dirty()
        elif mode == "Start" and button == 1:
            if self.grid_map[row][col] == 0:
                self.start_pos = pos
                print(f"Start set to: {pos}")
        elif mode == "Goal" and button == 1:
            if self.grid_map[row][col] == 0:
                self.goal_pos = pos
                print(f"Goal set to: {pos}")

    def _validate_done(self) -> Optional[str]:
        if not self.grid_map:
            return "No map loaded."
        if self.start_pos is None or self.goal_pos is None:
            return "Set start and goal first."
        sr, sc = self.start_pos
        gr, gc = self.goal_pos
        if self.grid_map[sr][sc] != 0:
            return "Start is on a wall."
        if self.grid_map[gr][gc] != 0:
            return "Goal is on a wall."
        return None

    def _finish_building(self) -> None:
        err = self._validate_done()
        if err:
            self.status_hint = err
            print(f"[Done] {err}")
            return
        self._session_result = MapSession(
            grid_map=copy.deepcopy(self.grid_map),
            start_pos=self.start_pos,
            goal_pos=self.goal_pos,
            map_name=self.map_name,
            map_file_path=self.map_file_path,
            scenarios=list(self.scenarios),
        )
        self.running = False
        print("Map ready — opening algorithm picker.")

    def _add_scenario(self) -> None:
        if self.start_pos is None or self.goal_pos is None:
            print("Set start and goal before adding a scenario.")
            return
        sr, sc = self.start_pos
        gr, gc = self.goal_pos
        if self.grid_map[sr][sc] != 0 or self.grid_map[gr][gc] != 0:
            print("Start and goal must be on free cells.")
            return
        pair = (self.start_pos, self.goal_pos)
        self.scenarios.append(pair)
        print(f"Scenario added ({len(self.scenarios)} total): {pair[0]} -> {pair[1]}")

    def _export_scenarios(self) -> None:
        if not self.scenarios:
            print("No scenarios to export. Press A to add scenarios first.")
            return
        if self.map_file_path is None:
            print("Save the map first so the scenario CSV can reference it.")
            return

        map_rel = relative_map_path(self.map_file_path)
        default_path = default_scenario_csv_path(self.map_name)
        output_path = self._ask_save_path(
            title="Export Scenario CSV",
            default_dir=os.path.dirname(default_path),
            default_name=os.path.basename(default_path),
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not output_path:
            return
        if not output_path.lower().endswith(".csv"):
            output_path += ".csv"

        write_scenario_csv(map_rel, self.scenarios, output_path)
        print(f"Scenarios exported: {relative_map_path(output_path)}")

    def _tk_root(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        return root

    def _ask_open_path(self) -> Optional[str]:
        from tkinter import filedialog

        root = self._tk_root()
        path = filedialog.askopenfilename(
            parent=root,
            title="Open Map",
            initialdir=DEFAULT_MAP_DIR if os.path.isdir(DEFAULT_MAP_DIR) else PROJECT_ROOT,
            filetypes=[("Map files", "*.map"), ("All files", "*.*")],
        )
        root.destroy()
        return path if path else None

    def _ask_save_path(
        self,
        title: str = "Save Map",
        default_dir: Optional[str] = None,
        default_name: Optional[str] = None,
        filetypes=None,
    ) -> Optional[str]:
        from tkinter import filedialog

        if filetypes is None:
            filetypes = [("Map files", "*.map"), ("All files", "*.*")]
        if default_dir is None:
            default_dir = DEFAULT_MAP_DIR
        os.makedirs(default_dir, exist_ok=True)
        initial = os.path.join(default_dir, default_name or "untitled.map")

        root = self._tk_root()
        path = filedialog.asksaveasfilename(
            parent=root,
            title=title,
            initialdir=default_dir,
            initialfile=os.path.basename(initial),
            defaultextension=".map",
            filetypes=filetypes,
        )
        root.destroy()
        return path if path else None

    def _ask_new_map_size(self) -> Optional[Tuple[int, int]]:
        from tkinter import simpledialog

        root = self._tk_root()
        cols = simpledialog.askinteger(
            "New Map", "Width (columns):", parent=root,
            minvalue=1, maxvalue=4096, initialvalue=32,
        )
        if cols is None:
            root.destroy()
            return None
        rows = simpledialog.askinteger(
            "New Map", "Height (rows):", parent=root,
            minvalue=1, maxvalue=4096, initialvalue=32,
        )
        root.destroy()
        if rows is None:
            return None
        return rows, cols

    def _prompt_save_map(self) -> bool:
        path = self._ask_save_path(
            default_name=f"{self.map_name}.map" if self.map_name != "untitled" else "untitled.map",
        )
        if not path:
            return False
        if not path.lower().endswith(".map"):
            path += ".map"
        self._save_map_to_path(path)
        return True

    def _pan_camera(self, dx: float, dy: float) -> None:
        self.camera_x += dx
        self.camera_y += dy

    def _handle_zoom(self, event: pygame.event.Event) -> None:
        mouse_x, mouse_y = pygame.mouse.get_pos()
        if mouse_x >= self.map_area_w:
            return
        old_cell_size = self.cell_size
        zoom_factor = 1.1 if event.y > 0 else 0.9
        self.cell_size *= zoom_factor
        self.cell_size = max(0.5, min(self.cell_size, 100.0))
        world_x = (mouse_x - self.camera_x) / old_cell_size
        world_y = (mouse_y - self.camera_y) / old_cell_size
        self.camera_x = mouse_x - (world_x * self.cell_size)
        self.camera_y = mouse_y - (world_y * self.cell_size)

    def _is_pan_modifier(self) -> bool:
        mods = pygame.key.get_mods()
        return bool(mods & pygame.KMOD_SHIFT)

    def _handle_input(self) -> None:
        thr = self.CLICK_DRAG_THRESHOLD_PX
        thr_sq = thr * thr

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                self._quit_app = True

            elif event.type == pygame.MOUSEBUTTONDOWN:
                mx, my = event.pos
                if mx >= self.map_area_w:
                    continue

                if event.button == 2 or (event.button == 1 and self._is_pan_modifier()):
                    self._active_drag_button = event.button
                    self.is_dragging = True
                    self.last_mouse_pos = event.pos
                elif event.button == 1:
                    self._active_drag_button = 1
                    self._left_press_pos = event.pos
                    self._left_drag_armed = False
                    grid_pos = self._screen_to_grid_pos(mx, my)
                    if grid_pos is not None:
                        self._apply_edit_at(grid_pos, 1)
                elif event.button == 3 and EDIT_MODES[self.edit_mode_index] == "Wall":
                    grid_pos = self._screen_to_grid_pos(mx, my)
                    if grid_pos is not None:
                        self._apply_edit_at(grid_pos, 3)

            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1 and self._active_drag_button == 1 and not self._left_drag_armed:
                    if self._left_press_pos is not None:
                        mx, my = self._left_press_pos
                        if 0 <= mx < self.map_area_w and 0 <= my < self.map_area_h:
                            grid_pos = self._screen_to_grid_pos(mx, my)
                            if grid_pos is not None and EDIT_MODES[self.edit_mode_index] != "Wall":
                                self._apply_edit_at(grid_pos, 1)
                self._painting = False
                self.is_dragging = False
                self._active_drag_button = None
                self._left_press_pos = None
                self._left_drag_armed = False

            elif event.type == pygame.MOUSEMOTION:
                mx, my = event.pos
                if 0 <= mx < self.map_area_w and 0 <= my < self.map_area_h:
                    self.hover_grid_pos = self._screen_to_grid_pos(mx, my)
                else:
                    self.hover_grid_pos = None

                if self.is_dragging and self._active_drag_button is not None:
                    if self._active_drag_button == 2 or (
                        self._active_drag_button == 1 and self._is_pan_modifier()
                    ):
                        dx = event.pos[0] - self.last_mouse_pos[0]
                        dy = event.pos[1] - self.last_mouse_pos[1]
                        self._pan_camera(dx, dy)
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
                            self._pan_camera(dx, dy)
                            self.last_mouse_pos = event.pos
                elif event.buttons[0] and EDIT_MODES[self.edit_mode_index] == "Wall" and not self._is_pan_modifier():
                    grid_pos = self._screen_to_grid_pos(mx, my)
                    if grid_pos is not None:
                        self._apply_edit_at(grid_pos, 1)
                elif event.buttons[2] and EDIT_MODES[self.edit_mode_index] == "Wall":
                    grid_pos = self._screen_to_grid_pos(mx, my)
                    if grid_pos is not None:
                        self._apply_edit_at(grid_pos, 3)

            elif event.type == pygame.MOUSEWHEEL:
                self._handle_zoom(event)

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.running = False
                    self._quit_app = True
                elif event.key == pygame.K_TAB:
                    self.edit_mode_index = (self.edit_mode_index + 1) % len(EDIT_MODES)
                elif event.key == pygame.K_a:
                    self._add_scenario()
                elif event.key in (pygame.K_RETURN, pygame.K_F5):
                    self._finish_building()
                elif event.key == pygame.K_n:
                    size = self._ask_new_map_size()
                    if size:
                        self._new_map(size[0], size[1])
                elif event.key == pygame.K_z and event.mod & pygame.KMOD_CTRL:
                    self._undo()
                elif event.key == pygame.K_y and event.mod & pygame.KMOD_CTRL:
                    self._redo()
                elif event.key == pygame.K_s and event.mod & pygame.KMOD_CTRL:
                    if self.map_file_path:
                        self._save_map_to_path(self.map_file_path)
                    else:
                        self._prompt_save_map()
                elif event.key == pygame.K_o and event.mod & pygame.KMOD_CTRL:
                    path = self._ask_open_path()
                    if path:
                        self._load_map_from_path(path)
                elif event.key == pygame.K_e and event.mod & pygame.KMOD_CTRL:
                    self._export_scenarios()

    def _draw_node(self, pos: Optional[Tuple[int, int]], color: Tuple[int, int, int]) -> None:
        if not pos:
            return
        pad = 1 if self.cell_size > 3 else 0
        x = int(pos[1] * self.cell_size + self.camera_x)
        y = int(pos[0] * self.cell_size + self.camera_y)
        w = max(1, int(self.cell_size - pad))
        if -w <= x <= self.map_area_w and -w <= y <= self.map_area_h:
            pygame.draw.rect(self.screen, color, (x, y, w, w))

    def _draw(self) -> None:
        self.screen.fill(COLORS["BG"])
        if not self.grid_map:
            pygame.display.flip()
            return

        pad = 1 if self.cell_size > 3 else 0
        start_c = max(0, int(-self.camera_x // self.cell_size))
        end_c = min(len(self.grid_map[0]), int((-self.camera_x + self.map_area_w) // self.cell_size) + 1)
        start_r = max(0, int(-self.camera_y // self.cell_size))
        end_r = min(len(self.grid_map), int((-self.camera_y + self.map_area_h) // self.cell_size) + 1)

        for r in range(start_r, end_r):
            for c in range(start_c, end_c):
                if self.grid_map[r][c] == 1:
                    x = int(c * self.cell_size + self.camera_x)
                    y = int(r * self.cell_size + self.camera_y)
                    w = max(1, int(self.cell_size - pad))
                    pygame.draw.rect(self.screen, COLORS["WALL"], (x, y, w, w))

        if self.hover_grid_pos and EDIT_MODES[self.edit_mode_index] == "Wall":
            self._draw_node(self.hover_grid_pos, (80, 80, 120))

        self._draw_node(self.start_pos, COLORS["START"])
        self._draw_node(self.goal_pos, COLORS["GOAL"])
        self._draw_panel()
        pygame.display.flip()

    def _draw_panel(self) -> None:
        panel_rect = pygame.Rect(self.width - self.panel_width, 0, self.panel_width, self.height)
        pygame.draw.rect(self.screen, (40, 40, 40), panel_rect)
        pygame.draw.line(
            self.screen, COLORS["GRID"],
            (self.width - self.panel_width, 0),
            (self.width - self.panel_width, self.height),
        )

        x0 = self.width - self.panel_width + 8
        y = 10

        def text(line: str, font=None, color=COLORS["TEXT"]) -> None:
            nonlocal y
            f = font or self.font
            surf = f.render(line, True, color)
            self.screen.blit(surf, (x0, y))
            y += 18

        rows = len(self.grid_map)
        cols = len(self.grid_map[0]) if self.grid_map else 0
        dirty = "*" if self.dirty else ""
        text("--- Map Builder ---", self.small_font)
        text(f"Map: {self.map_name}{dirty}")
        text(f"Size: {rows}x{cols}")
        text(f"Tool: {EDIT_MODES[self.edit_mode_index]} (Tab)")
        if self.hover_grid_pos:
            text(f"Cursor: {self.hover_grid_pos}")
        text(f"Start: {self.start_pos or '—'}")
        text(f"Goal: {self.goal_pos or '—'}")
        text(f"Scenarios: {len(self.scenarios)} (A add)")
        if self.status_hint:
            text(f"Note: {self.status_hint}", color=(255, 180, 80))
        y += 4
        text("--- Shortcuts ---", self.small_font)
        for line in (
            "L-click: edit | R-click: erase",
            "Shift+drag / M-click: pan",
            "Scroll: zoom",
            "Enter/F5: done → pick algo",
            "N: new | Ctrl+O open",
            "Ctrl+S save | Ctrl+E export",
            "Ctrl+Z undo | Ctrl+Y redo",
            "Esc: quit",
        ):
            surf = self.small_font.render(line, True, (150, 150, 150))
            self.screen.blit(surf, (x0, y))
            y += 16

    def run(self) -> Optional[MapSession]:
        self.running = True
        self._session_result = None
        self._quit_app = False
        self.status_hint = ""
        print("Map Builder started.")
        print("Paint walls with left click, erase with right click.")

        while self.running:
            self._handle_input()
            self._draw()
            self.clock.tick(self.fps)

        if self._quit_app:
            return None
        return self._session_result
