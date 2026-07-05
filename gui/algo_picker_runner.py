"""
Algorithm selection screen shown after map building is complete.
"""

from typing import List, Optional, Tuple, Type

import pygame

from core.algorithm_registry import ALGORITHM_REGISTRY
from core.map_session import MapSession
from gui.visualization_runner import COLORS

VISIBLE_ALGO_ROWS = 14


class AlgoPickerRunner:
    """Pick an algorithm to visualize on the built map."""

    def __init__(self, width: int = 1200, height: int = 800):
        if not pygame.get_init():
            pygame.init()
        self.width = width
        self.height = height
        self.panel_width = 300
        self.map_area_w = self.width - self.panel_width
        self.map_area_h = self.height

        self.screen = pygame.display.set_mode((self.width, self.height))
        pygame.display.set_caption("Pick Algorithm")
        self.font = pygame.font.SysFont("Arial", 16)
        self.small_font = pygame.font.SysFont("Arial", 14)
        self.clock = pygame.time.Clock()

        self.running = True
        self.session: Optional[MapSession] = None
        self.selected_index = 0
        self.scroll_offset = 0
        self._panel_algo_y_start = 0
        self._result: Optional[Type] = None

        self.cell_size = 20.0
        self.camera_x = 0.0
        self.camera_y = 0.0

    def _fit_camera(self, grid_map: List[List[int]]) -> None:
        if not grid_map:
            return
        rows = len(grid_map)
        cols = len(grid_map[0])
        self.cell_size = max(1.0, min(40.0, min(self.map_area_w / cols, self.map_area_h / rows)))
        map_pixel_w = cols * self.cell_size
        map_pixel_h = rows * self.cell_size
        self.camera_x = (self.map_area_w - map_pixel_w) / 2
        self.camera_y = (self.map_area_h - map_pixel_h) / 2

    def _draw_node(self, pos: Optional[Tuple[int, int]], color: Tuple[int, int, int]) -> None:
        if not pos or not self.session:
            return
        pad = 1 if self.cell_size > 3 else 0
        x = int(pos[1] * self.cell_size + self.camera_x)
        y = int(pos[0] * self.cell_size + self.camera_y)
        w = max(1, int(self.cell_size - pad))
        if -w <= x <= self.map_area_w and -w <= y <= self.map_area_h:
            pygame.draw.rect(self.screen, color, (x, y, w, w))

    def _draw_map_preview(self) -> None:
        if not self.session:
            return
        grid = self.session.grid_map
        pad = 1 if self.cell_size > 3 else 0
        start_c = max(0, int(-self.camera_x // self.cell_size))
        end_c = min(len(grid[0]), int((-self.camera_x + self.map_area_w) // self.cell_size) + 1)
        start_r = max(0, int(-self.camera_y // self.cell_size))
        end_r = min(len(grid), int((-self.camera_y + self.map_area_h) // self.cell_size) + 1)

        for r in range(start_r, end_r):
            for c in range(start_c, end_c):
                if grid[r][c] == 1:
                    x = int(c * self.cell_size + self.camera_x)
                    y = int(r * self.cell_size + self.camera_y)
                    w = max(1, int(self.cell_size - pad))
                    pygame.draw.rect(self.screen, COLORS["WALL"], (x, y, w, w))

        self._draw_node(self.session.start_pos, COLORS["START"])
        self._draw_node(self.session.goal_pos, COLORS["GOAL"])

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

        session = self.session
        rows = len(session.grid_map) if session else 0
        cols = len(session.grid_map[0]) if session and session.grid_map else 0

        text("--- Pick Algorithm ---", self.small_font)
        if session:
            text(f"Map: {session.map_name}")
            text(f"Size: {rows}x{cols}")
            text(f"Start: {session.start_pos}")
            text(f"Goal: {session.goal_pos}")
            text(f"Scenarios: {len(session.scenarios)}")
        y += 4
        text("Algorithms (Up/Down):", self.small_font)
        self._panel_algo_y_start = y

        visible = ALGORITHM_REGISTRY[self.scroll_offset:self.scroll_offset + VISIBLE_ALGO_ROWS]
        for i, (name, _) in enumerate(visible):
            idx = self.scroll_offset + i
            prefix = "> " if idx == self.selected_index else "  "
            color = COLORS["START"] if idx == self.selected_index else (180, 180, 180)
            surf = self.small_font.render(f"{prefix}{name}", True, color)
            self.screen.blit(surf, (x0, y))
            y += 18

        y += 4
        text("--- Shortcuts ---", self.small_font)
        for line in ("Enter: run visualization", "Esc: back to editor"):
            surf = self.small_font.render(line, True, (150, 150, 150))
            self.screen.blit(surf, (x0, y))
            y += 16

    def _handle_input(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                self._result = None

            elif event.type == pygame.MOUSEBUTTONDOWN:
                mx, my = event.pos
                if mx >= self.map_area_w and event.button == 1:
                    algo_y = self._panel_algo_y_start
                    rel = my - algo_y
                    if 0 <= rel < VISIBLE_ALGO_ROWS * 18:
                        idx = self.scroll_offset + rel // 18
                        if 0 <= idx < len(ALGORITHM_REGISTRY):
                            self.selected_index = idx

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.running = False
                    self._result = None
                elif event.key == pygame.K_RETURN:
                    self.running = False
                    self._result = ALGORITHM_REGISTRY[self.selected_index][1]
                elif event.key == pygame.K_UP:
                    if self.selected_index > 0:
                        self.selected_index -= 1
                        if self.selected_index < self.scroll_offset:
                            self.scroll_offset = self.selected_index
                elif event.key == pygame.K_DOWN:
                    if self.selected_index < len(ALGORITHM_REGISTRY) - 1:
                        self.selected_index += 1
                        if self.selected_index >= self.scroll_offset + VISIBLE_ALGO_ROWS:
                            self.scroll_offset = self.selected_index - VISIBLE_ALGO_ROWS + 1

    def _draw(self) -> None:
        self.screen.fill(COLORS["BG"])
        self._draw_map_preview()
        self._draw_panel()
        pygame.display.flip()

    def run(self, session: MapSession) -> Optional[Type]:
        self.session = session
        self.running = True
        self._result = None
        self.selected_index = 0
        self.scroll_offset = 0
        self._fit_camera(session.grid_map)
        print("Pick an algorithm (Enter to run, Esc to edit map).")

        while self.running:
            self._handle_input()
            self._draw()
            self.clock.tick(60)

        return self._result
