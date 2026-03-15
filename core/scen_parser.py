import os


class ScenParser:
    @staticmethod
    def parse(file_path):
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Scenario file not found: {file_path}")

        scenarios = []
        with open(file_path, 'r') as f:
            lines = f.readlines()

        if not lines:
            print(f"[ScenParser] WARNING: The file {os.path.basename(file_path)} is empty!")
            return []

        # Default map name fallback just in case it's not on line 1
        current_map_name = os.path.basename(file_path).replace('.scen', '').replace('.3dscen', '')

        for i, line in enumerate(lines):
            line = line.strip()

            # Skip empty lines or the 'version' header
            if not line or line.startswith('version'):
                continue

            parts = line.split()

            # Catch the 1-column line that declares the map name!
            if len(parts) == 1 and ('.map' in parts[0].lower() or '.3dmap' in parts[0].lower()):
                current_map_name = parts[0]
                continue

            # --- 2D Format: 9 parts ---
            if len(parts) == 9:
                scenarios.append({
                    'id': i,
                    'is_3d': False,
                    'bucket': int(parts[0]),
                    'map_file': parts[1],
                    'map_width': int(parts[2]),
                    'map_height': int(parts[3]),
                    'start_col': int(parts[4]),  # x
                    'start_row': int(parts[5]),  # y
                    'goal_col': int(parts[6]),  # x
                    'goal_row': int(parts[7]),  # y
                    'optimal_cost': float(parts[8])
                })

            # --- OLD 3D Format: 12 parts ---
            elif len(parts) >= 12:
                scenarios.append({
                    'id': i,
                    'is_3d': True,
                    'bucket': int(parts[0]),
                    'map_file': parts[1],
                    'map_width': int(parts[2]),
                    'map_height': int(parts[3]),
                    'map_depth': int(parts[4]),
                    'start_col': int(parts[5]),  # x
                    'start_row': int(parts[6]),  # y
                    'start_z': int(parts[7]),  # z
                    'goal_col': int(parts[8]),  # x
                    'goal_row': int(parts[9]),  # y
                    'goal_z': int(parts[10]),  # z
                    'optimal_cost': float(parts[11])
                })

            # --- NEW Warframe 3D Format: 8 parts ---
            # Format: sx, sy, sz, gx, gy, gz, optimal_cost, extra
            elif len(parts) >= 8:
                scenarios.append({
                    'id': i,
                    'is_3d': True,
                    'bucket': 0,  # Not provided in this format
                    'map_file': current_map_name,
                    'map_width': 0,  # Not needed, map_loader handles it
                    'map_height': 0,
                    'map_depth': 0,
                    'start_col': int(parts[0]),  # x
                    'start_row': int(parts[1]),  # y
                    'start_z': int(parts[2]),  # z
                    'goal_col': int(parts[3]),  # x
                    'goal_row': int(parts[4]),  # y
                    'goal_z': int(parts[5]),  # z
                    'optimal_cost': float(parts[6])
                })
            else:
                if i < 5:
                    print(f"[ScenParser] Line {i} rejected! Unknown format. Parts: {parts}")

        return scenarios