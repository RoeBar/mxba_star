from dataclasses import dataclass
from typing import List, Optional, Tuple

from core.scenario_writer import ScenarioPair


@dataclass
class MapSession:
    grid_map: List[List[int]]
    start_pos: Tuple[int, int]
    goal_pos: Tuple[int, int]
    map_name: str
    map_file_path: Optional[str]
    scenarios: List[ScenarioPair]
