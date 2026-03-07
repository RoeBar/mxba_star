import pygame
import sys
import time
import os
from algorithms.SearchAlgorithm import SearchAlgorithm
from core.csv_logger import CSVLogger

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

    # Special
    'MEETING': (128, 0, 128),  # Purple
    'PATH': (255, 255, 255),  # White (Final Path)
    'GHOST': (255, 165, 0),  # Orange (Oracle Path)

    'TEXT': (255, 255, 255)  # White Text
}


class VisualizationRunner:
    def __init__(self, width=1200, height=800, cell_size=20):
        pygame.init()
        self.width = width
        self.height = height
        self.cell_size = cell_size
        self.panel_width = 300  # Width of the side panel

        # Setup Display
        self.screen = pygame.display.set_mode((self.width, self.height))
        pygame.display.set_caption("Advanced Pathfinding Research Tool")
        self.font = pygame.font.SysFont('Arial', 18)
        self.clock = pygame.time.Clock()
        self.fps = 120  # Starting speed (frames per second)

        # State
        self.running = True
        self.paused = True
        self.algorithm = None
        self.generator = None
        self.grid_map = []
        self.start_pos = None
        self.goal_pos = None

        # Current Algorithm State Snapshot
        self.current_state = {}
        self.final_path = []

        # Logging & Results Variables
        self.logger = CSVLogger("tests/results.csv")
        self.map_name = "Unknown"
        self.final_cost = None
        self.elapsed_time = 0.0
        self.logged = False


    def load_map(self, file_path):
        """
        Loads a map from a text file.
        Robustly handles MovingAI benchmark formats (.map) and custom txt formats.
        """
        self.grid_map = []
        self.map_name = os.path.basename(file_path)

        try:
            with open(file_path, 'r') as f:
                lines = f.readlines()

            for line in lines:
                line = line.strip()
                # Skip MovingAI headers
                if line.startswith('type') or line.startswith('height') or line.startswith('width') or line.startswith(
                        'map'):
                    continue

                row = []
                for char in line:
                    # Treat standard characters as Traversable (0) or Wall (1)
                    if char in ['@', 'T', 'W']:
                        row.append(1)
                    elif char in ['.', 'G', 'S']:  # Empty/Traversable
                        row.append(0)

                if row:  # Only append if row is not empty
                    self.grid_map.append(row)

            # --- DYNAMIC RESIZING LOGIC ---
            if self.grid_map:
                rows = len(self.grid_map)
                cols = len(self.grid_map[0])

                # Maximum dimensions the map area can comfortably take on a screen
                max_map_w = 1500
                max_map_h = 900

                # Calculate cell size: min of 1 pixel (for 2000x2000), max of 40 pixels (for 10x10)
                self.cell_size = max(1, min(max_map_w // cols, max_map_h // rows, 40))

                # Update total window size
                self.width = (cols * self.cell_size) + self.panel_width
                # Ensure the window is at least 800px high so the side panel text isn't cut off
                self.height = max(880, rows * self.cell_size)

                # Resize the Pygame window dynamically
                self.screen = pygame.display.set_mode((self.width, self.height))
            # ------------------------------

            print(f"Map Loaded: {self.map_name} ({len(self.grid_map)}x{len(self.grid_map[0])})")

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

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.running = False
                elif event.key == pygame.K_SPACE:
                    self.paused = not self.paused
                elif event.key == pygame.K_RIGHT and self.paused:
                    # Single Step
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

                elif event.key == pygame.K_r:
                    self._reset_search()

                # --- SPEED CONTROLS ---
                elif event.key == pygame.K_UP:
                    if self.fps < 10:
                        self.fps += 1
                    else:
                        self.fps = min(120, self.fps + 10)
                elif event.key == pygame.K_DOWN:
                    if self.fps <= 10:
                        self.fps = max(1, self.fps - 1)
                    else:
                        self.fps -= 10

    def run(self, AlgorithmClass):
        self.AlgorithmClass = AlgorithmClass
        self._reset_search()

        while self.running:
            self._handle_input()

            if not self.paused:
                try:
                    # Time strictly the algorithm step (ignoring Pygame drawing)
                    t0 = time.perf_counter()
                    self.current_state = next(self.generator)
                    self.elapsed_time += (time.perf_counter() - t0)

                    # Check if finished (path found)
                    if self.current_state and self.current_state.get('path') is not None:
                        self.final_path = self.current_state['path']
                        self.final_cost = self.current_state.get('cost', -1)
                        self.paused = True  # Auto-pause on finish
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

            self._draw()
            self.clock.tick(self.fps)

        pygame.quit()

    def _reset_search(self):
        """ Completely resets the algorithm, generator, and GUI state. """
        self.algorithm = self.AlgorithmClass(self.grid_map, self.start_pos, self.goal_pos)

        from core.data_structures.Node import Node
        vs = Node(self.start_pos)
        vg = Node(self.goal_pos)
        self.generator = self.algorithm.search(vs, vg)

        self.current_state = {}
        self.final_path = []
        self.final_cost = None
        self.elapsed_time = 0.0
        self.logged = False
        self.paused = True
        print(f"--- Resetting {self.AlgorithmClass.__name__} ---")

    def _log_results(self):
        """ Logs the final statistics of the GUI run directly to the CSV file """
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

        # 1. Draw Grid & Walls
        for r, row in enumerate(self.grid_map):
            for c, val in enumerate(row):
                rect = (c * self.cell_size, r * self.cell_size, self.cell_size - 1, self.cell_size - 1)
                if val == 1:
                    pygame.draw.rect(self.screen, COLORS['WALL'], rect)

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
            elif hasattr(self.algorithm, 'open_list'):
                self._draw_open(self.algorithm.open_list, COLORS['OPEN_F'])

            if hasattr(self.algorithm, 'wall_list'):
                for pos in self.algorithm.wall_list:
                    rect = (pos[1] * self.cell_size, pos[0] * self.cell_size, self.cell_size - 1, self.cell_size - 1)
                    pygame.draw.rect(self.screen, COLORS['WALL_SENSING'], rect, 3)

        # 3. Draw Oracle Ghost
        if hasattr(self.algorithm, 'latest_oracle_path') and self.algorithm.latest_oracle_path:
            self._draw_ghost_path(self.algorithm.latest_oracle_path)

        # 4. Draw Start / Goal / Path
        self._draw_node(self.start_pos, COLORS['START'])
        self._draw_node(self.goal_pos, COLORS['GOAL'])

        if self.final_path:
            self._draw_path(self.final_path, COLORS['PATH'], width=4)

        # 5. Draw Side Panel
        self._draw_panel()
        pygame.display.flip()

    def _draw_node(self, pos, color):
        if pos:
            rect = (pos[1] * self.cell_size, pos[0] * self.cell_size, self.cell_size - 1, self.cell_size - 1)
            pygame.draw.rect(self.screen, color, rect)

    def _draw_list(self, node_dict, color):
        for pos in node_dict:
            self._draw_node(pos, color)

    def _draw_open(self, node_list, color):
        if node_list:
            for pos in node_list._hash:
                self._draw_node(pos, color)

    def _draw_path(self, path, color, width=2):
        if len(path) < 2: return
        points = []
        for r, c in path:
            x = c * self.cell_size + self.cell_size // 2
            y = r * self.cell_size + self.cell_size // 2
            points.append((x, y))
        pygame.draw.lines(self.screen, color, False, points, width)

    def _draw_ghost_path(self, path):
        if len(path) < 2: return
        points = []
        for r, c in path:
            x = c * self.cell_size + self.cell_size // 2
            y = r * self.cell_size + self.cell_size // 2
            points.append((x, y))
        pygame.draw.lines(self.screen, COLORS['GHOST'], False, points, 2)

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
        draw_text("Status", "PAUSED" if self.paused else "RUNNING")
        draw_text("Speed (FPS)", f"{self.fps} (Up/Down)")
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

            # --- NEW: Result Cost and Algorithmic Timer ---
            y += 10
            draw_text("--- Results ---")
            cost_str = self.final_cost if self.final_cost is not None else "Searching..."
            draw_text("Final Cost", cost_str)
            draw_text("Compute Time", f"{self.elapsed_time:.5f} s")