import os
import time
from typing import List

# Internal imports based on your project architecture
from core.map_loader import load_map_to_grid
from core.data_structures.Node import Node
from algorithms.AStar import AStar


class ScenConverter:
    """
    Utility class to convert 8-way MovingAI .scen files into strict 4-way .scen files.
    It runs a baseline A* search to calculate the true 4-way optimal cost and overwrites the files.
    """

    def __init__(self, maps_base_dir: str = "maps"):
        self.maps_base_dir = maps_base_dir

    def convert_file(self, scen_path: str, map_path: str) -> None:
        """
        Reads an existing .scen file, recalculates the optimal cost using 4-way A*,
        and OVERWRITES the original file.
        """
        if not os.path.exists(scen_path):
            print(f"[!] Scenario file missing: {scen_path}")
            return
        if not os.path.exists(map_path):
            print(f"[!] Map file missing for scenario: {map_path}")
            return

        print(f"\n[*] Processing Map: {os.path.basename(map_path)}")
        grid_map = load_map_to_grid(map_path)

        with open(scen_path, 'r') as f:
            lines = f.readlines()

        new_lines: List[str] = []
        start_time = time.perf_counter()

        needs_update = False
        valid_paths = 0

        for i, line in enumerate(lines):
            # Keep headers intact
            if line.startswith('version') or not line.strip():
                new_lines.append(line)
                continue

            parts = line.split()
            if len(parts) >= 9:
                # Extract coordinates (Start: 4, 5 | Goal: 6, 7)
                start_col, start_row = int(parts[4]), int(parts[5])
                goal_col, goal_row = int(parts[6]), int(parts[7])

                start_pos = (start_row, start_col)
                goal_pos = (goal_row, goal_col)
                old_cost = float(parts[8])

                # Initialize A* and disable visualization to run at maximum speed
                algo = AStar(grid_map, start_pos, goal_pos)
                algo.visualize = False

                vs, vg = Node(start_pos), Node(goal_pos)
                generator = algo.search(vs, vg)

                final_state = None
                try:
                    while True:
                        final_state = next(generator)
                        if final_state and final_state.get('path'):
                            break
                except StopIteration as e:
                    if e.value:
                        final_state = e.value

                # Extract the exact 4-way integer cost
                if final_state and final_state.get('cost') != -1:
                    true_4way_cost = final_state['cost']

                    # If the true 4-way cost is different from what's in the file, we update
                    if abs(true_4way_cost - old_cost) > 0.001:
                        parts[8] = str(true_4way_cost)
                        needs_update = True

                    new_line = "\t".join(parts) + "\n"
                    new_lines.append(new_line)
                    valid_paths += 1
                else:
                    # If A* fails to find a path, keep original
                    print(f"  [!] Warning: No path found for scenario line {i}. Keeping original.")
                    new_lines.append(line)
            else:
                new_lines.append(line)

        # Overwrite the exact ground truth to the original file
        if needs_update:
            with open(scen_path, 'w') as f:
                f.writelines(new_lines)
            elapsed = time.perf_counter() - start_time
            print(
                f"  [+] Overwrote {os.path.basename(scen_path)} | Calculated {valid_paths} paths | Took {elapsed:.2f}s")
        else:
            print(f"  [-] {os.path.basename(scen_path)} is already up to date (no floating points found).")

    def execute_all(self) -> None:
        """Dynamically discovers all categories in the maps/ folder and processes them."""
        print("====================================================")
        print("      GLOBAL 4-WAY SCENARIO OVERWRITE TOOL          ")
        print("====================================================")

        if not os.path.exists(self.maps_base_dir):
            print(f"[!] Map base directory '{self.maps_base_dir}' not found.")
            return

        # Dynamically grab all category directories (City, room, stacraft, etc.)
        categories = sorted(
            [d for d in os.listdir(self.maps_base_dir) if os.path.isdir(os.path.join(self.maps_base_dir, d))])

        print(f"[*] Found map categories: {', '.join(categories)}")

        for category in categories:
            print(f"\n========== SCANNING CATEGORY: {category.upper()} ==========")
            base_dir = os.path.join(self.maps_base_dir, category)
            map_dir, scen_dir = None, None

            # Auto-discover map and scan subdirectories based on your structure (e.g. City_map and City_scan)
            for sub in os.listdir(base_dir):
                sub_path = os.path.join(base_dir, sub)
                if os.path.isdir(sub_path):
                    if "map" in sub.lower():
                        map_dir = sub_path
                    elif "scan" in sub.lower() or "scen" in sub.lower():
                        scen_dir = sub_path

            if not map_dir or not scen_dir:
                print(f"[!] Missing required map/scan subdirectories in {category}. Skipping.")
                continue

            for scen_file in os.listdir(scen_dir):
                if scen_file.endswith('.scen'):
                    scen_path = os.path.join(scen_dir, scen_file)

                    # Deduce map filename (e.g., 'Berlin_0_1024.map.scen' -> 'Berlin_0_1024.map')
                    map_file = scen_file.replace('.scen', '')
                    map_path = os.path.join(map_dir, map_file)

                    self.convert_file(scen_path, map_path)

        print("\n====================================================")
        print("                 CONVERSION COMPLETE!               ")
        print("====================================================")


if __name__ == "__main__":
    converter = ScenConverter()
    converter.execute_all()