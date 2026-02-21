import os


class ScenParser:
    """
    Parses standard MovingAI .scen files.
    Extracts start/goal coordinates and optimal costs for benchmarking.
    """

    @staticmethod
    def parse(file_path):
        scenarios = []
        if not os.path.exists(file_path):
            print(f"Error: Scenario file {file_path} not found.")
            return scenarios

        with open(file_path, 'r') as f:
            lines = f.readlines()

        for i, line in enumerate(lines):
            line = line.strip()
            # Skip the version header or empty lines
            if line.startswith('version') or not line:
                continue

            parts = line.split()
            if len(parts) >= 9:
                # MovingAI Format:
                # bucket, map, width, height, start_x, start_y, goal_x, goal_y, optimal_cost
                scenarios.append({
                    'id': i,  # Use line number as instance ID
                    'bucket': int(parts[0]),
                    'map_file': parts[1],
                    'width': int(parts[2]),
                    'height': int(parts[3]),
                    'start_col': int(parts[4]),  # X is Column
                    'start_row': int(parts[5]),  # Y is Row
                    'goal_col': int(parts[6]),  # X is Column
                    'goal_row': int(parts[7]),  # Y is Row
                    'optimal_cost': float(parts[8])
                })

        return scenarios