import csv
import os


class CSVLogger:
    def __init__(self, filename="results.csv"):
        self.filename = filename

        # Exactly the headers you requested
        self.headers = [
            'instance', 'algorithm', 'map', 'start', 'goal', 'cost', 'start_h',
            'time', 'generated', 'expanded', 'expanded_forward', 'expanded_backward',
            'walls_added', 'lazy_switch', 'local_generated', 'local_expanded',
            'local_walls', 'direction_flip_count', 'sensing'
        ]

        # Create file and write headers if it doesn't exist yet
        if not os.path.exists(self.filename):
            with open(self.filename, mode='w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(self.headers)
        directory = os.path.dirname(self.filename)
        if directory:
            os.makedirs(directory, exist_ok=True)

        # Create file and write headers if it doesn't exist yet
        if not os.path.exists(self.filename):
            with open(self.filename, mode='w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(self.headers)
    def log_result(self, data: dict):
        # Extract data in the exact order of headers, default to 0 if missing
        row = [data.get(h, 0) for h in self.headers]

        with open(self.filename, mode='a', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(row)