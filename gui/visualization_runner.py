import pygame
import sys
import time
from algorithms.SearchAlgorithm import SearchAlgorithm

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

    def load_map(self, file_path):
        """
        Loads a map from a text file.
        Robustly handles MovingAI benchmark formats (.map) and custom txt formats.
        """
        self.grid_map = []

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
                    # @, T, W are commonly used for unpassable terrain in benchmark maps
                    if char in ['@', 'T', 'W']:
                        row.append(1)
                    elif char in ['.', 'G', 'S']:  # Empty/Traversable
                        row.append(0)

                if row:  # Only append if row is not empty
                    self.grid_map.append(row)

            print(f"Map Loaded: {len(self.grid_map)}x{len(self.grid_map[0])}")

        except FileNotFoundError:
            print(f"Error: File {file_path} not found.")
            import sys
            sys.exit()

    def set_start_goal(self, start_pos, goal_pos):
        """
        Manually inject the start and goal positions into the runner.
        """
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
                        self.current_state = next(self.generator)
                        if self.current_state and self.current_state.get('path'):
                            self.final_path = self.current_state['path']
                    except StopIteration:
                        pass
                elif event.key == pygame.K_r:
                    self._reset_search()

                # --- ADD THESE SPEED CONTROLS ---
                elif event.key == pygame.K_UP:
                    # Increase speed (max 120)
                    if self.fps < 10:
                        self.fps += 1
                    else:
                        self.fps = min(120, self.fps + 10)
                elif event.key == pygame.K_DOWN:
                    # Decrease speed (min 1)
                    if self.fps <= 10:
                        self.fps = max(1, self.fps - 1)
                    else:
                        self.fps -= 10

    def run(self, AlgorithmClass):
        """
        Main Loop. Instantiates the algorithm and runs the visualization.
        """
        self.AlgorithmClass = AlgorithmClass  # Save this so we can restart later
        self._reset_search()

        while self.running:
            self._handle_input()

            if not self.paused:
                try:
                    # Next Step
                    self.current_state = next(self.generator)

                    # Check if finished (path found)
                    if self.current_state and self.current_state.get('path'):
                        self.final_path = self.current_state['path']
                        self.paused = True  # Auto-pause on finish

                except StopIteration:
                    print("Search Finished (No Path or Complete).")
                    self.paused = True

            self._draw()
            self.clock.tick(self.fps)  # Dynamic Speed Limit

        pygame.quit()

    def _reset_search(self):
        """
        Completely resets the algorithm, generator, and GUI state.
        """
        # 1. Instantiate Algorithm fresh
        self.algorithm = self.AlgorithmClass(self.grid_map, self.start_pos, self.goal_pos)

        # 2. Create Generator
        from core.data_structures.Node import Node
        vs = Node(self.start_pos)
        vg = Node(self.goal_pos)
        self.generator = self.algorithm.search(vs, vg)

        # 3. Reset GUI state
        self.current_state = {}
        self.final_path = []
        self.paused = True
        print(f"--- Resetting {self.AlgorithmClass.__name__} ---")
    def _draw(self):
        self.screen.fill(COLORS['BG'])

        # 1. Draw Grid & Walls
        for r, row in enumerate(self.grid_map):
            for c, val in enumerate(row):
                rect = (c * self.cell_size, r * self.cell_size, self.cell_size - 1, self.cell_size - 1)

                if val == 1:
                    pygame.draw.rect(self.screen, COLORS['WALL'], rect)
                else:
                    # Optional: Draw faint grid lines
                    # pygame.draw.rect(self.screen, (40,40,40), rect, 1)
                    pass

        # 2. Draw Algorithm State (Open/Closed Lists)
        if self.algorithm:
            # A. Draw Closed List(s)
            if hasattr(self.algorithm, 'closed_f'):
                self._draw_list(self.algorithm.closed_f, COLORS['CLOSED_F'])
                self._draw_list(self.algorithm.closed_b, COLORS['CLOSED_B'])
            elif hasattr(self.algorithm, 'closed_list'):  # <-- ADDED SAFEGUARD
                self._draw_list(self.algorithm.closed_list, COLORS['CLOSED_F'])

            # B. Draw Open List(s)
            if hasattr(self.algorithm, 'open_f'):
                self._draw_open(self.algorithm.open_f, COLORS['OPEN_F'])
                self._draw_open(self.algorithm.open_b, COLORS['OPEN_B'])
            elif hasattr(self.algorithm, 'open_list'):  # <-- ADDED SAFEGUARD
                self._draw_open(self.algorithm.open_list, COLORS['OPEN_F'])

            # C. Draw "Sensed" Walls (for Sensing Algos)
            if hasattr(self.algorithm, 'wall_list'):
                for pos in self.algorithm.wall_list:
                    rect = (pos[1] * self.cell_size, pos[0] * self.cell_size, self.cell_size - 1,
                            self.cell_size - 1)
                    pygame.draw.rect(self.screen, COLORS['WALL_SENSING'], rect, 3)
        # 3. Draw Oracle Ghost (The Translucent Path)
        if hasattr(self.algorithm, 'latest_oracle_path') and self.algorithm.latest_oracle_path:
            self._draw_ghost_path(self.algorithm.latest_oracle_path)
                # Draw Oracle Ghost Path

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
        # Access the internal lookup to get all open nodes O(N)
        # Assuming NodeList exposes _lookup or we iterate
        if node_list:
            for pos in node_list._lookup:
                self._draw_node(pos, color)

    def _draw_path(self, path, color, width=2):
        if len(path) < 2: return

        # Convert grid coordinates to pixel centers
        points = []
        for r, c in path:
            x = c * self.cell_size + self.cell_size // 2
            y = r * self.cell_size + self.cell_size // 2
            points.append((x, y))

        pygame.draw.lines(self.screen, color, False, points, width)

    def _draw_ghost_path(self, path):
        """ Draws the temporary Oracle path. """
        if len(path) < 2: return
        points = []
        for r, c in path:
            x = c * self.cell_size + self.cell_size // 2
            y = r * self.cell_size + self.cell_size // 2
            points.append((x, y))

        # Draw dotted or thin line
        pygame.draw.lines(self.screen, COLORS['GHOST'], False, points, 2)

    def _draw_panel(self):
        panel_rect = pygame.Rect(self.width - self.panel_width, 0, self.panel_width, self.height)
        pygame.draw.rect(self.screen, (40, 40, 40), panel_rect)
        pygame.draw.line(self.screen, COLORS['GRID'], (self.width - self.panel_width, 0),
                         (self.width - self.panel_width, self.height))

        # Base stats setup
        y = 15
        line_height = 25  # Slightly reduced to fit more text on the screen

        def draw_text(text, val="", indent=0):
            nonlocal y
            display_str = f"{' ' * indent}{text}: {val}" if val != "" else f"{' ' * indent}{text}"
            label_surf = self.font.render(display_str, True, COLORS['TEXT'])
            self.screen.blit(label_surf, (self.width - self.panel_width + 10, y))
            y += line_height

        # --- General Information ---
        draw_text("Algorithm", self.algorithm.__class__.__name__)
        draw_text("Status", "PAUSED" if self.paused else "RUNNING")
        draw_text("Speed (FPS)", f"{self.fps} (Up/Down)")
        y += 5

        if self.algorithm:
            # --- High-Level Search Statistics ---
            draw_text("--- Main Search Total ---")
            draw_text("Total Expanded", getattr(self.algorithm, 'nodes_expanded', 0))
            draw_text("Total Generated", getattr(self.algorithm, 'nodes_generated', 0))

            if hasattr(self.algorithm, 'wall_list'):
                draw_text("Sensed Walls", len(self.algorithm.wall_list))

            # --- Bidirectional Statistics ---
            if hasattr(self.algorithm, 'UP'):
                y += 5
                draw_text("--- Bidirectional ---")

                # Bounds
                up_val = self.algorithm.UP if self.algorithm.UP != float('inf') else "Inf"
                draw_text("UB (Upper Bound)", up_val)
                draw_text("LB (Lower Bound)", getattr(self.algorithm, 'LB', 0))
                draw_text("Direction Flips", getattr(self.algorithm, 'direction_flip_count', 0))

                # Forward Search Details
                y += 5
                draw_text("[Forward Search]")
                draw_text("Expanded", getattr(self.algorithm, 'expanded_f', 0), indent=4)
                draw_text("Generated", getattr(self.algorithm, 'generated_f', 0), indent=4)

                open_f_size = len(self.algorithm.open_f) if getattr(self.algorithm, 'open_f', None) else 0
                closed_f_size = len(self.algorithm.closed_f) if getattr(self.algorithm, 'closed_f', None) else 0
                draw_text("Open Size", open_f_size, indent=4)
                draw_text("Closed Size", closed_f_size, indent=4)

                # Backward Search Details
                y += 5
                draw_text("[Backward Search]")
                draw_text("Expanded", getattr(self.algorithm, 'expanded_b', 0), indent=4)
                draw_text("Generated", getattr(self.algorithm, 'generated_b', 0), indent=4)

                open_b_size = len(self.algorithm.open_b) if getattr(self.algorithm, 'open_b', None) else 0
                closed_b_size = len(self.algorithm.closed_b) if getattr(self.algorithm, 'closed_b', None) else 0
                draw_text("Open Size", open_b_size, indent=4)
                draw_text("Closed Size", closed_b_size, indent=4)

            # --- Oracle / Low-Level Statistics ---
            if hasattr(self.algorithm, 'lazy_switch'):
                y += 5
                draw_text("--- Oracle Stats ---")
                draw_text("Local Expanded", getattr(self.algorithm, 'local_expanded', 0))
                draw_text("Local Generated", getattr(self.algorithm, 'local_generated', 0))
                draw_text("Local Walls Hit", getattr(self.algorithm, 'local_walls', 0))
                draw_text("Lazy Switches", getattr(self.algorithm, 'lazy_switch', 0))