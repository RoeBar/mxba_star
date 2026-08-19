"""Shared 2D map preview used by stored / pick-map / pick-scen screens."""

from typing import List, Optional, Tuple

import pygame

from core.map_loader import load_map_to_grid
from gui.launcher import theme as T

Coord = Tuple[int, ...]


class MapPreview:
    """Fits a 2D grid into a rect and maps mouse clicks back to (row, col)."""

    def __init__(self, rect: pygame.Rect) -> None:
        self.rect = pygame.Rect(rect)
        self.grid: Optional[List[List[int]]] = None
        self.start: Optional[Coord] = None
        self.goal: Optional[Coord] = None
        self.watch: Optional[Coord] = None
        self.is_3d = False
        self.message = ""
        self.cell_size = 4.0
        self.camera_x = 0.0
        self.camera_y = 0.0
        self._key: Optional[str] = None

    def set(
        self,
        map_rel: Optional[str],
        map_path: Optional[str],
        is_3d: bool,
        start: Optional[Coord] = None,
        goal: Optional[Coord] = None,
        watch: Optional[Coord] = None,
        exists: bool = True,
    ) -> None:
        self.start = start
        self.goal = goal
        self.watch = watch
        self.is_3d = is_3d
        key = f"{map_rel}|{is_3d}|{exists}"
        if key == self._key:
            return
        self._key = key
        self.grid = None
        self.message = ""
        if not map_rel:
            self.message = "No map selected"
            return
        if not exists:
            self.message = "Map file not found"
            return
        if is_3d:
            self.message = "3D voxel map — no 2D preview"
            return
        try:
            self.grid = load_map_to_grid(map_path)
        except (OSError, ValueError, IndexError) as exc:
            self.message = f"Preview failed: {exc}"
            return
        self._fit()

    def _fit(self) -> None:
        if not self.grid:
            return
        rows = len(self.grid)
        cols = len(self.grid[0]) if self.grid else 0
        if rows == 0 or cols == 0:
            return
        self.cell_size = max(1.0, min(40.0, min(self.rect.width / cols, self.rect.height / rows)))
        self.camera_x = self.rect.x + (self.rect.width - cols * self.cell_size) / 2
        self.camera_y = self.rect.y + (self.rect.height - rows * self.cell_size) / 2

    def cell_at(self, pos: Tuple[int, int]) -> Optional[Tuple[int, int]]:
        if self.grid is None or not self.rect.collidepoint(pos):
            return None
        col = int((pos[0] - self.camera_x) / self.cell_size)
        row = int((pos[1] - self.camera_y) / self.cell_size)
        if 0 <= row < len(self.grid) and 0 <= col < len(self.grid[0]):
            return (row, col)
        return None

    def _draw_cell(self, surface: pygame.Surface, pos: Optional[Coord], color: Tuple[int, int, int]) -> None:
        if not pos or len(pos) < 2:
            return
        pad = 1 if self.cell_size > 3 else 0
        w = max(2, int(self.cell_size - pad))
        x = int(pos[1] * self.cell_size + self.camera_x)
        y = int(pos[0] * self.cell_size + self.camera_y)
        pygame.draw.rect(surface, color, (x, y, w, w))

    def draw(self, surface: pygame.Surface, font: pygame.font.Font) -> None:
        pygame.draw.rect(surface, T.PANEL_ALT, self.rect)
        pygame.draw.rect(surface, (70, 70, 70), self.rect, 1)
        if self.grid is None:
            msg = font.render(self.message or "No preview", True, T.MUTED)
            surface.blit(msg, msg.get_rect(center=self.rect.center))
            return

        pad = 1 if self.cell_size > 3 else 0
        start_c = max(0, int((self.rect.x - self.camera_x) // self.cell_size))
        end_c = min(len(self.grid[0]), int((self.rect.right - self.camera_x) // self.cell_size) + 1)
        start_r = max(0, int((self.rect.y - self.camera_y) // self.cell_size))
        end_r = min(len(self.grid), int((self.rect.bottom - self.camera_y) // self.cell_size) + 1)
        for r in range(start_r, end_r):
            row = self.grid[r]
            for c in range(start_c, end_c):
                if row[c] == 1:
                    x = int(c * self.cell_size + self.camera_x)
                    y = int(r * self.cell_size + self.camera_y)
                    w = max(1, int(self.cell_size - pad))
                    pygame.draw.rect(surface, T.WALL, (x, y, w, w))
        self._draw_cell(surface, self.start, T.START)
        self._draw_cell(surface, self.goal, T.GOAL)
        self._draw_cell(surface, self.watch, T.WATCH)
