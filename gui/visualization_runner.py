import pygame
import sys
import time
import os
import traceback
from typing import List, Optional
from algorithms.SearchAlgorithm import SearchAlgorithm
from core.csv_logger import CSVLogger
from core.debug.heuristic_watch import HeuristicWatch

# --- COLOR PALETTE ---
COLORS = {
    'BG': (30, 30, 30),  # Dark Grey Background
    'GRID': (200, 200, 200),  # White/Light Grey Grid Lines
    'WALL': (50, 50, 50),  # Dark Grey (God Mode Walls)
    'WALL_SENSING': (100, 100, 100),  # Walls actually "touched" by sensing algos
    'START': (255, 255, 0),  # Yellow
    'GOAL': (255, 0, 255),  # Magenta

    # Forward Search
    'OPEN_F': (0, 255, 0),  # Green
    'CLOSED_F': (200, 0, 0),  # Red

    # Backward Search
    'OPEN_B': (135, 206, 250),  # Light Blue
    'CLOSED_B': (0, 0, 139),  # Dark Blue
    'OPEN_FB': (255, 140, 0),  # Orange (in both forward and backward open)

    # Special
    'MEETING': (128, 0, 128),  # Purple
    'PATH': (255, 255, 255),  # White (Final Path)
    'GHOST': (255, 165, 0),  # Orange (Oracle Path)
    'VIRTUAL_WALL': (255, 0, 180),  # Magenta — HL open treated as wall by oracle
    'WATCH': (0, 255, 255),  # Cyan — watched / story cell outline

    'TEXT': (255, 255, 255),  # White Text
    'CAPTION': (255, 220, 100),  # Yellow caption text
}


class VisualizationRunner:
    def __init__(self, width=1200, height=800, cell_size=None):
        pygame.init()
        # Fixed Window Size
        self.width = 1200
        self.height = 800
        self.panel_width = 300
        self.map_area_w = self.width - self.panel_width
        self.map_area_h = self.height

        # Setup Display
        self.screen = pygame.display.set_mode((self.width, self.height))
        pygame.display.set_caption("Advanced Pathfinding Research Tool (Camera Viewport)")
        self.font = pygame.font.SysFont('Arial', 18)
        self.clock = pygame.time.Clock()
        self.fps = 120

        # State
        self.running = True
        self.paused = True
        self.algorithm = None
        self.generator = None
        self.grid_map = []
        self.start_pos = None
        self.goal_pos = None

        # --- CAMERA CONTROLS ---
        self.cell_size = cell_size if cell_size is not None else 20  # Starting zoom level
        self.camera_x = 0.0
        self.camera_y = 0.0
        self.is_dragging = False
        self.last_mouse_pos = (0, 0)

        # Current Algorithm State Snapshot
        self.current_state = {}
        self.final_path = []

        # Logging & Results Variables
        self.logger = CSVLogger("tests/results.csv")
        self.map_name = "Unknown"
        self.final_cost = None
        self.elapsed_time = 0.0
        self.logged = False
        self.error_status: Optional[str] = None

    def _fit_camera_to_grid(self) -> None:
        if not self.grid_map:
            return
        rows = len(self.grid_map)
        cols = len(self.grid_map[0])
        self.cell_size = max(1.0, min(40.0, min(self.map_area_w / cols, self.map_area_h / rows)))
        map_pixel_w = cols * self.cell_size
        map_pixel_h = rows * self.cell_size
        self.camera_x = (self.map_area_w - map_pixel_w) / 2
        self.camera_y = (self.map_area_h - map_pixel_h) / 2

    def load_grid(self, grid_map: List[List[int]], map_name: str = "custom") -> None:
        """Load an in-memory grid (e.g. from the map editor)."""
        self.grid_map = grid_map
        self.map_name = map_name
        self._fit_camera_to_grid()
        rows = len(self.grid_map)
        cols = len(self.grid_map[0]) if self.grid_map else 0
        print(f"Map Loaded: {self.map_name} ({rows}x{cols})")

    def load_map(self, file_path):
        """ Loads map and calculates an initial viewport that fits the map on screen """
        self.grid_map = []
        self.map_name = os.path.basename(file_path)

        try:
            with open(file_path, 'r') as f:
                lines = f.readlines()

            for line in lines:
                line = line.strip()
                if line.startswith('type') or line.startswith('height') or line.startswith('width') or line.startswith(
                        'map'):
                    continue

                row = []
                for char in line:
                    if char in ['@', 'T', 'W']:
                        row.append(1)
                    elif char in ['.', 'G', 'S']:
                        row.append(0)

                if row:
                    self.grid_map.append(row)

            self._fit_camera_to_grid()
            rows = len(self.grid_map)
            cols = len(self.grid_map[0]) if self.grid_map else 0
            print(f"Map Loaded: {self.map_name} ({rows}x{cols})")

        except FileNotFoundError:
            print(f"Error: File {file_path} not found.")
            sys.exit()

    def set_start_goal(self, start_pos, goal_pos):
        self.start_pos = start_pos
        self.goal_pos = goal_pos
        print(f"Start set to: {self.start_pos}, Goal set to: {self.goal_pos}")

    def _handle_input(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False

            # --- MOUSE PANNING ---
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1 or event.button == 2:  # Left or Middle Click
                    self.is_dragging = True
                    self.last_mouse_pos = event.pos

            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1 or event.button == 2:
                    self.is_dragging = False

            elif event.type == pygame.MOUSEMOTION:
                if self.is_dragging:
                    dx = event.pos[0] - self.last_mouse_pos[0]
                    dy = event.pos[1] - self.last_mouse_pos[1]
                    self.camera_x += dx
                    self.camera_y += dy
                    self.last_mouse_pos = event.pos

            # --- MOUSE ZOOMING ---
            elif event.type == pygame.MOUSEWHEEL:
                mouse_x, mouse_y = pygame.mouse.get_pos()

                # Only zoom if mouse is over the map area
                if mouse_x < self.map_area_w:
                    old_cell_size = self.cell_size

                    # Zoom factor
                    zoom_factor = 1.1 if event.y > 0 else 0.9
                    self.cell_size *= zoom_factor

                    # Clamp cell size
                    self.cell_size = max(0.5, min(self.cell_size, 100.0))

                    # Calculate offset to keep zoom centered on the mouse cursor
                    world_x = (mouse_x - self.camera_x) / old_cell_size
                    world_y = (mouse_y - self.camera_y) / old_cell_size

                    self.camera_x = mouse_x - (world_x * self.cell_size)
                    self.camera_y = mouse_y - (world_y * self.cell_size)

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.running = False
                elif event.key == pygame.K_SPACE:
                    self.paused = not self.paused
                elif event.key == pygame.K_RIGHT and self.paused:
                    self._advance_search_step()

                elif event.key == pygame.K_r:
                    self._reset_search()

                elif event.key == pygame.K_UP:
                    if self.fps < 10:
                        self.fps += 1
                    else:
                        self.fps = min(1000, self.fps + 20)
                elif event.key == pygame.K_DOWN:
                    if self.fps <= 10:
                        self.fps = max(1, self.fps - 1)
                    else:
                        self.fps -= 20

    def _handle_search_error(self, exc: Exception) -> None:
        traceback.print_exc()
        self.error_status = "ERROR — see terminal"
        self.paused = True
        print(f"[Visualization] Search error: {exc}")

    def _advance_search_step(self) -> None:
        if self.generator is None:
            return
        try:
            t0 = time.perf_counter()
            self.current_state = next(self.generator)
            self.elapsed_time += (time.perf_counter() - t0)

            if self.current_state and self.current_state.get('path') is not None:
                self.final_path = self.current_state['path']
                self.final_cost = self.current_state.get('cost', -1)
                if not self.logged:
                    self._log_results()
                    self.logged = True
        except StopIteration as e:
            if not self.logged:
                if e.value:
                    self.final_cost = e.value.get('cost', -1)
                self._log_results()
                self.logged = True
        except Exception as exc:
            self._handle_search_error(exc)

    def run(self, AlgorithmClass, quit_pygame: bool = True):
        self.AlgorithmClass = AlgorithmClass
        self.running = True
        self.error_status = None
        if not self._reset_search():
            while self.running:
                self._handle_input()
                self._draw()
                self.clock.tick(self.fps)
            if quit_pygame:
                pygame.quit()
            return

        while self.running:
            self._handle_input()

            if not self.paused and self.generator is not None:
                try:
                    t0 = time.perf_counter()
                    self.current_state = next(self.generator)
                    self.elapsed_time += (time.perf_counter() - t0)

                    if self.current_state and self.current_state.get('path') is not None:
                        self.final_path = self.current_state['path']
                        self.final_cost = self.current_state.get('cost', -1)
                        self.paused = True
                        if not self.logged:
                            self._log_results()
                            self.logged = True

                except StopIteration as e:
                    if not self.logged:
                        if e.value:
                            self.final_cost = e.value.get('cost', -1)
                        self._log_results()
                        self.logged = True
                    print("Search Finished (No Path or Complete).")
                    self.paused = True
                except Exception as exc:
                    self._handle_search_error(exc)

            self._draw()
            self.clock.tick(self.fps)

        if quit_pygame:
            pygame.quit()

    def _reset_search(self) -> bool:
        self.error_status = None
        try:
            self.algorithm = self.AlgorithmClass(self.grid_map, self.start_pos, self.goal_pos)

            from core.data_structures.Node import Node
            vs = Node(self.start_pos)
            vg = Node(self.goal_pos)
            self.generator = self.algorithm.search(vs, vg)
        except Exception as exc:
            self._handle_search_error(exc)
            self.algorithm = None
            self.generator = None
            return False

        self.current_state = {}
        self.final_path = []
        self.final_cost = None
        self.elapsed_time = 0.0
        self.logged = False
        self.paused = True
        print(f"--- Resetting {self.AlgorithmClass.__name__} ---")
        return True

    def _log_results(self):
        if not self.algorithm:
            return

        data = {
            'instance': "GUI_RUN",
            'algorithm': self.AlgorithmClass.__name__,
            'map': self.map_name,
            'start': f"{self.start_pos[0]}_{self.start_pos[1]}" if self.start_pos else "N/A",
            'goal': f"{self.goal_pos[0]}_{self.goal_pos[1]}" if self.goal_pos else "N/A",
            'cost': self.final_cost if self.final_cost is not None else -1,
            'start_h': getattr(self.algorithm, 'start_h', 0),
            'time': round(self.elapsed_time, 5),
            'generated': getattr(self.algorithm, 'nodes_generated', 0),
            'expanded': getattr(self.algorithm, 'nodes_expanded', 0),
            'expanded_forward': getattr(self.algorithm, 'expanded_f', 0),
            'expanded_backward': getattr(self.algorithm, 'expanded_b', 0),
            'walls_added': len(getattr(self.algorithm, 'wall_list', [])),
            'sensing': len(getattr(self.algorithm, 'sensing', [])),
            'lazy_switch': getattr(self.algorithm, 'lazy_switch', 0),
            'local_generated': getattr(self.algorithm, 'local_generated', 0),
            'local_expanded': getattr(self.algorithm, 'local_expanded', 0),
            'local_walls': getattr(self.algorithm, 'local_walls', 0),
            'direction_flip_count': getattr(self.algorithm, 'direction_flip_count', 0)
        }
        self.logger.log_result(data)
        print(f"[Results Logged] Cost: {self.final_cost} | Computed Time: {self.elapsed_time:.5f}s")

    def _draw(self):
        self.screen.fill(COLORS['BG'])

        if not self.grid_map:
            return

        # Adaptive padding: smooth transition to solid block on extreme zooms
        self.pad = 1 if self.cell_size > 3 else 0

        # --- VIEWPORT CULLING ---
        # Calculate exactly which rows/cols are visible to avoid looping over 2M+ invisible cells
        start_c = max(0, int(-self.camera_x // self.cell_size))
        end_c = min(len(self.grid_map[0]), int((-self.camera_x + self.map_area_w) // self.cell_size) + 1)

        start_r = max(0, int(-self.camera_y // self.cell_size))
        end_r = min(len(self.grid_map), int((-self.camera_y + self.map_area_h) // self.cell_size) + 1)

        # 1. Draw Grid Walls
        for r in range(start_r, end_r):
            for c in range(start_c, end_c):
                if self.grid_map[r][c] == 1:
                    x = int(c * self.cell_size + self.camera_x)
                    y = int(r * self.cell_size + self.camera_y)
                    w = int(self.cell_size - self.pad)
                    if w <= 0: w = 1  # ensure at least 1 pixel is drawn
                    pygame.draw.rect(self.screen, COLORS['WALL'], (x, y, w, w))

        # 2. Draw Algorithm State (Open/Closed Lists)
        if self.algorithm:
            if hasattr(self.algorithm, 'closed_f'):
                self._draw_list(self.algorithm.closed_f, COLORS['CLOSED_F'])
                self._draw_list(self.algorithm.closed_b, COLORS['CLOSED_B'])
            elif hasattr(self.algorithm, 'closed_list'):
                self._draw_list(self.algorithm.closed_list, COLORS['CLOSED_F'])

            if hasattr(self.algorithm, 'open_f'):
                self._draw_open(self.algorithm.open_f, COLORS['OPEN_F'])
                self._draw_open(self.algorithm.open_b, COLORS['OPEN_B'])
                # Highlight nodes that currently exist in both open lists.
                overlap = self._get_open_positions(self.algorithm.open_f) & self._get_open_positions(self.algorithm.open_b)
                for pos in overlap:
                    self._draw_node(pos, COLORS['OPEN_FB'])
            elif hasattr(self.algorithm, 'open_list'):
                self._draw_open(self.algorithm.open_list, COLORS['OPEN_F'])

            if hasattr(self.algorithm, 'wall_list'):
                for pos in self.algorithm.wall_list:
                    x = int(pos[1] * self.cell_size + self.camera_x)
                    y = int(pos[0] * self.cell_size + self.camera_y)
                    w = int(self.cell_size - self.pad)
                    if w <= 0: w = 1
                    pygame.draw.rect(self.screen, COLORS['WALL_SENSING'], (x, y, w, w))

        # 3. Draw Oracle Ghost + open-as-wall virtual walls
        if hasattr(self.algorithm, 'latest_oracle_path') and self.algorithm.latest_oracle_path:
            self._draw_ghost_path(self.algorithm.latest_oracle_path)

        if hasattr(self.algorithm, 'latest_oracle_open_blocked'):
            for pos in self.algorithm.latest_oracle_open_blocked:
                self._draw_node(pos, COLORS['VIRTUAL_WALL'])

        # Highlight watched / oracle-query cell
        query = getattr(self.algorithm, 'latest_oracle_query', None)
        if query is not None:
            self._draw_node_outline(query[0], COLORS['WATCH'])
        if HeuristicWatch.watch_pos is not None:
            self._draw_node_outline(HeuristicWatch.watch_pos, COLORS['WATCH'])

        # 4. Draw Start / Goal / Final Path
        self._draw_node(self.start_pos, COLORS['START'])
        self._draw_node(self.goal_pos, COLORS['GOAL'])

        if self.final_path:
            self._draw_path(self.final_path, COLORS['PATH'])

        # 5. Draw UI Panel (Drawn last to overlay the map cleanly)
        self._draw_panel()
        pygame.display.flip()

    def _draw_node(self, pos, color):
        if pos:
            # Simple bounds check to avoid drawing way off-screen elements
            x = int(pos[1] * self.cell_size + self.camera_x)
            y = int(pos[0] * self.cell_size + self.camera_y)
            w = int(self.cell_size - self.pad)
            if w <= 0: w = 1

            # Draw if it's visible or nearly visible
            if -w <= x <= self.map_area_w and -w <= y <= self.map_area_h:
                pygame.draw.rect(self.screen, color, (x, y, w, w))

    def _draw_node_outline(self, pos, color):
        if not pos:
            return
        x = int(pos[1] * self.cell_size + self.camera_x)
        y = int(pos[0] * self.cell_size + self.camera_y)
        w = int(self.cell_size - self.pad)
        if w <= 0:
            w = 1
        if -w <= x <= self.map_area_w and -w <= y <= self.map_area_h:
            pygame.draw.rect(self.screen, color, (x, y, w, w), max(2, w // 8))

    def _draw_list(self, node_dict, color):
        for pos in node_dict:
            self._draw_node(pos, color)

    def _draw_open(self, node_list, color):
        if node_list:
            for pos in node_list._hash:
                self._draw_node(pos, color)

    def _get_open_positions(self, node_list):
        if not node_list:
            return set()
        return set(node_list._hash.keys())

    def _draw_path(self, path, color, width=None):
        if len(path) < 2: return
        points = []
        for r, c in path:
            x = int(c * self.cell_size + self.camera_x + self.cell_size / 2)
            y = int(r * self.cell_size + self.camera_y + self.cell_size / 2)
            points.append((x, y))

        # Adaptive line width based on zoom
        line_w = max(1, int(self.cell_size / 2)) if width is None else width
        pygame.draw.lines(self.screen, color, False, points, line_w)

    def _draw_ghost_path(self, path):
        self._draw_path(path, COLORS['GHOST'], width=max(1, int(self.cell_size / 4)))

    def _draw_panel(self):
        panel_rect = pygame.Rect(self.width - self.panel_width, 0, self.panel_width, self.height)
        pygame.draw.rect(self.screen, (40, 40, 40), panel_rect)
        pygame.draw.line(self.screen, COLORS['GRID'], (self.width - self.panel_width, 0),
                         (self.width - self.panel_width, self.height))

        y = 15
        line_height = 22

        def draw_text(text, val="", indent=0):
            nonlocal y
            display_str = f"{' ' * indent}{text}: {val}" if val != "" else f"{' ' * indent}{text}"
            label_surf = self.font.render(display_str, True, COLORS['TEXT'])
            self.screen.blit(label_surf, (self.width - self.panel_width + 10, y))
            y += line_height

        draw_text("Algorithm", self.algorithm.__class__.__name__ if self.algorithm else "None")
        status = self.error_status if self.error_status else ("PAUSED" if self.paused else "RUNNING")
        draw_text("Status", status)
        draw_text("Speed (FPS)", f"{self.fps} (Up/Down)")
        draw_text("Controls", "Click+Drag Pan | Scroll Zoom")
        y += 5

        if self.algorithm:
            draw_text("--- Main Search Total ---")
            draw_text("Total Expanded", getattr(self.algorithm, 'nodes_expanded', 0))
            draw_text("Total Generated", getattr(self.algorithm, 'nodes_generated', 0))

            if hasattr(self.algorithm, 'wall_list'):
                draw_text("Sensed Walls", len(self.algorithm.wall_list))
            if hasattr(self.algorithm, 'sensing'):
                draw_text("Total Sensed", len(self.algorithm.sensing))
            if hasattr(self.algorithm, 'UP'):
                y += 5
                draw_text("--- Bidirectional ---")
                up_val = self.algorithm.UP if self.algorithm.UP != float('inf') else "Inf"
                draw_text("UB (Upper Bound)", up_val)
                draw_text("LB (Lower Bound)", getattr(self.algorithm, 'LB', 0))
                draw_text("Direction Flips", getattr(self.algorithm, 'direction_flip_count', 0))

                y += 5
                draw_text("[Forward Search]")
                draw_text("Expanded", getattr(self.algorithm, 'expanded_f', 0), indent=4)
                draw_text("Generated", getattr(self.algorithm, 'generated_f', 0), indent=4)
                draw_text("Open Size", len(self.algorithm.open_f) if getattr(self.algorithm, 'open_f', None) else 0,
                          indent=4)
                draw_text("Closed Size",
                          len(self.algorithm.closed_f) if getattr(self.algorithm, 'closed_f', None) else 0, indent=4)
                open_f = getattr(self.algorithm, 'open_f', None)
                min_f_f = open_f.peek().f if open_f and not open_f.is_empty() and open_f.peek() else "N/A"
                draw_text("Min F-Value", min_f_f, indent=4)
                y += 5
                draw_text("[Backward Search]")
                draw_text("Expanded", getattr(self.algorithm, 'expanded_b', 0), indent=4)
                draw_text("Generated", getattr(self.algorithm, 'generated_b', 0), indent=4)
                draw_text("Open Size", len(self.algorithm.open_b) if getattr(self.algorithm, 'open_b', None) else 0,
                          indent=4)
                draw_text("Closed Size",
                          len(self.algorithm.closed_b) if getattr(self.algorithm, 'closed_b', None) else 0, indent=4)
                open_b = getattr(self.algorithm, 'open_b', None)
                min_f_b = open_b.peek().f if open_b and not open_b.is_empty() and open_b.peek() else "N/A"
                draw_text("Min F-Value", min_f_b, indent=4)

            if hasattr(self.algorithm, 'lazy_switch'):
                y += 5
                draw_text("--- Oracle Stats ---")
                draw_text("Local Expanded", getattr(self.algorithm, 'local_expanded', 0))
                draw_text("Local Generated", getattr(self.algorithm, 'local_generated', 0))
                draw_text("Local Walls Hit", getattr(self.algorithm, 'local_walls', 0))
                draw_text("Lazy Switches", getattr(self.algorithm, 'lazy_switch', 0))

            query = getattr(self.algorithm, 'latest_oracle_query', None)
            blocked = getattr(self.algorithm, 'latest_oracle_open_blocked', None)
            if query is not None:
                y += 5
                draw_text("--- Last Oracle ---")
                pos, g_q, h_q = query
                draw_text("Query cell", str(pos))
                draw_text("Query g", str(g_q))
                draw_text("Reported h", str(h_q))
                n_blocked = len(blocked) if blocked is not None else 0
                draw_text("Open-as-wall #", str(n_blocked))
                if blocked:
                    sample = sorted(blocked)[:4]
                    draw_text("Blocked e.g.", str(sample))

            caption = getattr(self.algorithm, 'h_drop_caption', None)
            if caption:
                y += 8
                # Wrap long caption across panel lines
                draw_text("--- H-DROP ---")
                words = str(caption).split()
                line = ""
                for word in words:
                    trial = f"{line} {word}".strip()
                    if len(trial) > 34 and line:
                        draw_text(line)
                        line = word
                    else:
                        line = trial
                if line:
                    draw_text(line)

            y += 10
            draw_text("--- Results ---")
            cost_str = self.final_cost if self.final_cost is not None else "Searching..."
            draw_text("Final Cost", cost_str)
            draw_text("Compute Time", f"{self.elapsed_time:.5f} s")
