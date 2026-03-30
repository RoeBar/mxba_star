# MXBAE* Project Documentation

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Project Structure](#2-project-structure)
3. [Core Data Structures](#3-core-data-structures)
   - 3.1 [Node](#31-node)
   - 3.2 [MinHeap](#32-minheap)
   - 3.3 [Open_list](#33-open_list)
4. [Core Infrastructure](#4-core-infrastructure)
   - 4.1 [map_loader](#41-map_loader)
   - 4.2 [scen_parser](#42-scen_parser)
   - 4.3 [csv_logger](#43-csv_logger)
   - 4.4 [fast_runner](#44-fast_runner)
   - 4.5 [benchmark](#45-benchmark)
5. [Algorithm Layer](#5-algorithm-layer)
   - 5.1 [SearchAlgorithm (Base Class)](#51-searchalgorithm-base-class)
   - 5.2 [A*](#52-a)
   - 5.3 [BidirectionalSearchAlgorithm (Base Class)](#53-bidirectionalsearchalgorithm-base-class)
   - 5.4 [MXA*](#54-mxa)
   - 5.5 [MXA* LE (Late Evaluation)](#55-mxa-le-late-evaluation)
   - 5.6 [LowLevelSearch (MXA* Oracle)](#56-lowlevelsearch-mxa-oracle)
   - 5.7 [MXBAE*](#57-mxbae)
   - 5.8 [LowLevelMxbaeStar (MXBAE* Oracle)](#58-lowlevelmxbaestar-mxbae-oracle)
   - 5.9 [NewMxbaeStar (Improved MXBAE*)](#59-newmxbaestar-improved-mxbae)
   - 5.10 [NewLowLevelMxbaeStar (Improved MXBAE* Oracle)](#510-newlowlevelmxbaestar-improved-mxbae-oracle)
6. [GUI Visualization](#6-gui-visualization)
7. [Entry Point (main.py)](#7-entry-point-mainpy)
8. [Class Hierarchy Diagram](#8-class-hierarchy-diagram)
9. [Key Concepts and Terminology](#9-key-concepts-and-terminology)

---

## 1. Project Overview

This project implements and benchmarks a family of heuristic search algorithms for optimal pathfinding on grid-based maps. The central contribution is **MXBAE\*** (Bidirectional A\* with Exact heuristic), a bidirectional search algorithm that uses an internal "Oracle" sub-search to compute exact heuristic values, combined with lazy evaluation to avoid redundant computation.

The project supports both **2D grid maps** (Moving AI Lab `.map` format) and **3D voxel maps** (`.3dmap` format), and provides three execution modes:

| Mode | Description |
|------|-------------|
| **GUI Mode** | Interactive Pygame visualization with camera pan/zoom, step-by-step execution, and real-time statistics |
| **Fast Single** | Headless execution of a single algorithm on a single start/goal pair with CSV logging |
| **Benchmark** | Multiprocessing batch execution across multiple map types, algorithms, and scenarios with automatic correctness verification against baseline A\* |

### Algorithms Implemented

| Algorithm | Type | Oracle | Key Feature |
|-----------|------|--------|-------------|
| **A\*** | Unidirectional | No | Standard baseline with Manhattan distance heuristic |
| **MXA\*** | Unidirectional | Yes | Lazy evaluation with exact heuristic via internal A\* sub-search |
| **MXA\* LE** | Unidirectional | Yes | MXA\* variant that defers wall sensing to expansion time (Late Evaluation) |
| **MXBAE\*** | Bidirectional | Yes | Bidirectional MXA\* with forward/backward frontiers and collision detection |
| **NewMxbaeStar** | Bidirectional | Yes | Improved MXBAE\* variant with an optimized Oracle that leverages opposing-frontier information in its heuristic |

---

## 2. Project Structure

```
mxbae_star02/
├── main.py                          # Entry point: GUI, fast-single, and batch modes
│
├── algorithms/
│   ├── SearchAlgorithm.py           # Abstract base class for all search algorithms
│   ├── AStar.py                     # Standard A* implementation
│   ├── BidirectionalSearchAlgorithm.py  # Abstract base for bidirectional algorithms
│   │
│   ├── MXA_Star/
│   │   ├── MxaStar.py               # MXA* — A* with Oracle-based exact heuristic
│   │   ├── MxaStarLE.py             # MXA* LE — Late Evaluation variant
│   │   └── LowLevelSearch.py        # Oracle (low-level A*) for MXA*
│   │
│   ├── MXBAE_Star/
│   │   ├── MxbaeStar.py             # MXBAE* — Bidirectional MXA* with Early Evaluation
│   │   └── LowLevelMxbaeStar.py     # Oracle for MXBAE* with opposing-frontier collision
│   │
│   └── new_MXBAE_Star/
│       ├── NewMxbaeStar.py           # Improved MXBAE* (same high-level logic)
│       └── NewLowLevelMxbaeStar.py   # Improved Oracle with frontier-aware heuristic swap
│
├── core/
│   ├── data_structures/
│   │   ├── Node.py                  # Search node with f, g, h, md, and tie-breaking
│   │   ├── my_heap.py               # MinHeap wrapper around Python's heapq
│   │   └── Open_list.py             # Open list: heap + hash map with lazy deletion
│   │
│   ├── map_loader.py                # Loads 2D .map and 3D .3dmap files into grids
│   ├── scen_parser.py               # Parses .scen and .3dscen scenario files
│   ├── csv_logger.py                # CSV logging for single-run results
│   ├── fast_runner.py               # Headless runner for single and batch execution
│   └── benchmark.py                 # Multiprocessing benchmark with correctness verification
│
└── gui/
    └── visualization_runner.py      # Pygame-based interactive search visualizer
```

---

## 3. Core Data Structures

### 3.1 Node

**File:** `core/data_structures/Node.py`

The `Node` class represents a single state (cell) in the search space. It is dimension-agnostic, supporting both 2D `(row, col)` and 3D `(x, y, z)` position tuples.

**Attributes:**

| Attribute | Type | Description |
|-----------|------|-------------|
| `position` | `Tuple[int, ...]` | Grid coordinates — `(row, col)` for 2D or `(x, y, z)` for 3D |
| `parent` | `Node` or `None` | Reference to the predecessor node, used for path reconstruction |
| `f` | `float` or `None` | Total estimated cost: `f = g + h` |
| `g` | `float` or `None` | Actual cost from the start node to this node |
| `h` | `float` or `None` | Heuristic estimate from this node to the goal |
| `md` | `Tuple[int, int, int]` or `None` | `(Manhattan Distance, min(deltas), max(deltas))` — used for tie-breaking |
| `generation_iteration` | `int` | Counter tracking when this node was last generated/validated; used by lazy evaluation algorithms to detect stale nodes |

**Tie-Breaking Order (`__lt__`):**

When two nodes have the same `f`-value, the following cascade is used:

1. Lower `f` wins
2. Lower `h` wins (prefer nodes closer to the goal)
3. Lower `max(deltas)` wins (from the `md` tuple)
4. Lexicographic comparison of `position` (handles both 2D and 3D natively)

**Key Design Decision:** The `__hash__` method uses only `position`, so two Node objects referring to the same cell hash identically. This allows dictionaries and sets to look up nodes by position.

---

### 3.2 MinHeap

**File:** `core/data_structures/my_heap.py`

A wrapper around Python's `heapq` module implementing a priority queue. Node ordering is determined by the `Node.__lt__` comparison.

**Methods:**

| Method | Time Complexity | Description |
|--------|----------------|-------------|
| `insert(element)` | O(log n) | Pushes a node onto the heap via `heapq.heappush` |
| `remove()` | O(log n) | Pops and returns the minimum node via `heapq.heappop` |
| `get(pos)` | O(n) | Finds and removes a node by its grid position; repairs the heap using `heapq._siftup` and `heapq._siftdown` |
| `size` | O(1) | Property returning `len(self.heap)` |

**Note:** The class contains legacy manual heap methods (`parent`, `leftChild`, `rightChild`, `minHeapify`, `swap`) that are not used in practice — all actual operations delegate to Python's optimized C-level `heapq`.

---

### 3.3 Open_list

**File:** `core/data_structures/Open_list.py`

The Open list is the central priority queue used by all search algorithms. It combines a `MinHeap` (for ordering) with a `Dict[position, Node]` hash map (for O(1) lookup and membership tests). This dual structure enables **lazy deletion**: when a better path to an existing node is found, the new node is simply pushed onto the heap and inserted into the hash map (overwriting the old reference), while the stale copy remains in the heap and is discarded upon extraction.

**Methods:**

| Method | Description |
|--------|-------------|
| `push(vn)` | Inserts `vn` into both the heap and the hash map (keyed by `vn.position`) |
| `pop()` | Extracts the node with the lowest `f`-score; skips stale entries whose `g` is worse than the hash map's current value; removes the node from the hash map upon extraction |
| `peek()` | Returns the best node without removing it; cleans ghost entries at the heap top |
| `get(position)` | O(1) hash map lookup returning the `Node` at that position, or `None` |
| `is_open(vn)` | O(1) check whether `vn.position` exists in the hash map |
| `is_empty()` | Returns `True` when the hash map is empty |
| `__len__()` | Returns the number of unique positions in the hash map |
| `__contains__(position)` | Membership test on the hash map |

**Lazy Deletion in `pop()`:** After extracting the heap minimum, `pop()` enters a validation loop: if the popped node's position is no longer in the hash map, or if its `g`-value is worse than the hash map's current entry, the node is discarded and the next one is extracted. This avoids the need for an expensive decrease-key operation.

---

## 4. Core Infrastructure

### 4.1 map_loader

**File:** `core/map_loader.py`

Provides two functions that convert map files into in-memory grid representations.

#### `load_map_to_grid(file_path) -> List[List[int]]`

Loads a standard 2D Moving AI Lab `.map` file. The file header lines (`type`, `height`, `width`, `map`) are skipped. Each character in the map body is converted:

| Character | Meaning | Value |
|-----------|---------|-------|
| `.`, `G`, `S` | Traversable terrain | `0` |
| `@` | Out of bounds | `1` |
| `T` | Trees (obstacle) | `1` |
| `O` | Out of bounds | `1` |
| `W` | Water (obstacle) | `1` |

**Returns:** A 2D list of integers (`grid[row][col]`).

#### `load_3d_vxl_to_1d_array(file_path) -> Tuple[List[int], Tuple[int, int, int]]`

Loads a 3D Moving AI voxel `.3dmap` file. The format begins with a header line `voxel <width> <height> <depth>` followed by a sparse list of obstacle coordinates `x y z`.

**Returns:** A tuple of:
- `grid`: A flat 1D list of length `width * height * depth`, where `1` = obstacle, `0` = traversable. Indexing formula: `index = z * (width * height) + y * width + x`.
- `dimensions`: The `(width, height, depth)` tuple.

---

### 4.2 scen_parser

**File:** `core/scen_parser.py`

Parses scenario files that define start/goal pairs for benchmarking. Supports three formats:

| Format | Columns | Dimension |
|--------|---------|-----------|
| Standard 2D | 9 fields: `bucket, map_file, width, height, start_col, start_row, goal_col, goal_row, optimal_cost` | 2D |
| Old 3D | 12 fields: adds `depth`, `start_z`, `goal_z` | 3D |
| Warframe 3D | 8 fields: `sx, sy, sz, gx, gy, gz, optimal_cost, extra` (map name parsed from a preceding single-column line) | 3D |

**Returns:** A list of dictionaries, each containing:
- `id`, `is_3d`, `bucket`, `map_file`
- `start_col`, `start_row` (and `start_z` for 3D)
- `goal_col`, `goal_row` (and `goal_z` for 3D)
- `optimal_cost`

---

### 4.3 csv_logger

**File:** `core/csv_logger.py`

A simple CSV writer that appends one row per algorithm execution. Creates the file with headers on first instantiation if it does not already exist.

**Logged Fields (19 columns):**

`instance`, `algorithm`, `map`, `start`, `goal`, `cost`, `start_h`, `time`, `generated`, `expanded`, `expanded_forward`, `expanded_backward`, `walls_added`, `lazy_switch`, `local_generated`, `local_expanded`, `local_walls`, `direction_flip_count`, `sensing`

---

### 4.4 fast_runner

**File:** `core/fast_runner.py`

The `FastRunner` class provides headless (non-GUI) execution of algorithms.

#### `run_single(instance_id, map_name, grid_map, start_pos, goal_pos, AlgorithmClass, dimensions=None)`

Executes a single algorithm run:
1. Instantiates the algorithm with `visualize = False`
2. Creates start/goal `Node` objects
3. Iterates the generator until a path is found, a timeout is hit, or the generator is exhausted
4. Logs all statistics to CSV via `CSVLogger`

**Returns:** A dictionary with all collected metrics.

#### `run_batch(scen_file_path, maps_directory, algorithms_to_test)`

Parses a `.scen` file, loads each referenced map (with caching), and runs every specified algorithm on every scenario. Automatically detects 2D vs 3D based on the scenario's `is_3d` flag.

---

### 4.5 benchmark

**File:** `core/benchmark.py`

The `BenchmarkRunner` class orchestrates large-scale parallel benchmarks using `pebble.ProcessPool` for OS-level timeout enforcement.

#### Constructor Parameters

| Parameter | Type | Description |
|-----------|------|-------------|
| `algorithms` | `List[Type]` | Algorithm classes to benchmark |
| `map_types` | `List[str]` | Map category names (e.g., `"random"`, `"dao"`, `"City"`) |
| `maps_per_type` | `int` | Number of maps to sample per category |
| `map_selection_mode` | `str` | `"sequential"` or `"random"` |
| `scenario_step` | `int` | Sample every N-th scenario from each map's `.scen` file |
| `max_scenarios_per_map` | `int` or `None` | Cap on scenarios per map |
| `min_cost_threshold` | `float` | Skip scenarios with optimal cost below this value |
| `num_cores` | `int` | Number of parallel worker processes |
| `timeout_seconds` | `int` | Per-scenario timeout (enforced at OS level via Pebble) |
| `run_name` | `str` | Name for the output directory under `tests/` |

#### Execution Flow

1. **Directory Discovery:** For each map type, locates the `*_map/` and `*_scan/` subdirectories under `maps/`.
2. **Map Selection:** Selects maps (sequentially or randomly) and locates corresponding `.scen` / `.3dscen` files.
3. **Scenario Sampling:** Applies `scenario_step` and `max_scenarios_per_map` filters, plus `min_cost_threshold`.
4. **Parallel Execution:** Each scenario is dispatched as a separate process via `worker_process_scenario()`.

#### `worker_process_scenario(args)`

The multiprocessing worker function that runs in a separate process:
1. Loads and caches the map
2. Validates that start and goal are not walls (marks as `INVALID_SCENARIO` if so)
3. Computes the **true baseline** by running standard A\* to get the optimal cost
4. Runs each algorithm and compares its cost to the baseline
5. Assigns a status: `SUCCESS`, `TIMEOUT`, `SUBOPTIMAL_ERROR`, or `INVALID_SCENARIO`

#### `generate_summary()`

After all scenarios complete, produces a text summary file comparing every pair of algorithms on three metrics (`sensing`, `generated`, `expanded`) — reporting win/loss/tie counts and average improvement margins.

---

## 5. Algorithm Layer

### 5.1 SearchAlgorithm (Base Class)

**File:** `algorithms/SearchAlgorithm.py`

Abstract base class for all search algorithms. Provides shared infrastructure that is dimension-agnostic (2D and 3D).

#### Constructor: Auto-Dimension Detection

The constructor inspects `len(start_pos)` to determine whether the search space is 2D or 3D:

- **2D:** `self.rows = len(grid)`, `self.cols = len(grid[0])`, `self.depth = 0`
- **3D:** Requires an explicit `dimensions = (width, height, depth)` tuple. The grid is a flat 1D array.

#### Shared Attributes

| Attribute | Description |
|-----------|-------------|
| `grid` | The map data (2D list-of-lists or 1D flat array) |
| `start_pos`, `goal_pos` | Start and goal positions |
| `is_3d` | Boolean flag for dimension mode |
| `rows`, `cols`, `depth` | Grid dimensions |
| `nodes_expanded` | Count of nodes moved to the closed list |
| `nodes_generated` | Count of unique nodes added to the open list |
| `local_generated`, `local_expanded`, `local_walls` | Oracle sub-search statistics |
| `lazy_switch` | Count of times lazy evaluation re-inserted a node |
| `last_iteration` | Monotonically increasing counter, incremented on each expansion; used to detect stale nodes in lazy evaluation |
| `sensing` | Set of all positions that have been checked for wall status |
| `wall_list` | Set of all positions confirmed to be walls |
| `generated_before` | Set of positions for which a generation has already been counted |
| `open_list` | The primary `Open_list` instance |
| `closed_list` | Dictionary mapping positions to expanded `Node` objects |

#### Key Methods

**`is_wall(position)`** — Checks whether a position is an obstacle. Manages a "sensing cost" model: each position is charged for sensing only once (tracked via `self.sensing`). Confirmed walls are added to `self.wall_list`. Works for both 2D indexing (`grid[r][c]`) and 3D indexing (`grid[z * W*H + y * W + x]`).

**`get_neighbors(vn)`** — Returns a list of adjacent `Node` objects. Generates 4 neighbors for 2D (up, down, left, right) and 6 neighbors for 3D (+/- x, y, z). Each neighbor's `g` is set to `vn.g + 1` (unit cost), and `md` is computed via `base_h_func_min_max`. Does **not** check for walls — that responsibility belongs to the specific algorithm.

**`add_to_open(vn)`** — Computes `vn.f = vn.g + vn.h`, increments `nodes_generated` if the position has not been generated before, and pushes `vn` onto `self.open_list`.

**`add_to_close(vn, is_expended=True)`** — Adds `vn` to `self.closed_list`. If `is_expended` is True and the position is not already closed, increments `nodes_expanded`. The `is_expended` flag is used by Late Evaluation to avoid counting wall-blocked nodes as expansions.

**`reconstruct_path(current_node)`** — Traces the `parent` chain from a node back to the root and returns the path as a list of position tuples (start to goal order).

**`base_h_func_min_max(v1_pos, v2_pos)`** — Computes a heuristic triple: `(Manhattan Distance, min(deltas), max(deltas))` where deltas are the absolute component-wise differences. Returns a 3-element tuple for both 2D and 3D.

**Abstract Methods:**
- `search(vs, vg, start_g)` — The main search generator
- `calc_h(v1, v2)` — Heuristic computation
- `get_next_expansion_node()` — Node selection from the open list

---

### 5.2 A*

**File:** `algorithms/AStar.py`

Standard A\* implementation. Inherits from `SearchAlgorithm`.

#### `calc_h(v1, v2) -> int`

Returns the Manhattan distance between two nodes. Dimension-agnostic (sums absolute differences of all coordinates).

#### `get_next_expansion_node() -> Node`

Simply pops the best node from the open list (lowest `f`-value with tie-breaking).

#### `search(vs, vg, start_g=0) -> Generator`

The main A\* loop implemented as a Python generator:

1. **Initialization:** Resets stats, computes the start node's heuristic, adds it to the open list.
2. **Main Loop:** While the open list is not empty:
   - Pop the best node via `get_next_expansion_node()`
   - **Yield** the current state for GUI visualization (open list, closed list, current node)
   - **Goal Test:** If the current node is the goal, reconstruct and return the path
   - **Expand:** Move the node to the closed list; for each neighbor that is not a wall and not already closed, compute its heuristic and add to open if it is new or offers a shorter path
3. **Failure:** If the open list empties, return cost = -1

The generator protocol serves dual purposes:
- In GUI mode, each `yield` provides a snapshot for visualization
- In headless mode (FastRunner), the final `return` value is caught via `StopIteration.value`

---

### 5.3 BidirectionalSearchAlgorithm (Base Class)

**File:** `algorithms/BidirectionalSearchAlgorithm.py`

Abstract base class for bidirectional search algorithms. Extends `SearchAlgorithm` with dual-frontier management.

#### Additional Attributes

| Attribute | Description |
|-----------|-------------|
| `open_f`, `open_b` | Forward and backward `Open_list` instances |
| `closed_f`, `closed_b` | Forward and backward closed-list dictionaries |
| `expanded_f`, `expanded_b` | Per-direction expansion counts |
| `generated_f`, `generated_b` | Per-direction generation counts |
| `meeting_node` | The node where the two frontiers connect |
| `UP` (Upper Bound) | Best known complete path cost (initialized to infinity) |
| `LB` (Lower Bound) | `max(min_f_forward, min_f_backward)` — theoretical minimum |
| `direction` | Current search direction: `0` = Forward, `1` = Backward, `-1` = unset |
| `direction_flip_count` | Number of times the search switched direction |
| `last_iteration_f`, `last_iteration_b` | Per-direction iteration counters for lazy evaluation |

#### Key Methods

**`get_lists(direction)`** — Returns a 4-tuple `(current_open, current_closed, other_open, other_closed)` based on the current direction, abstracting away the forward/backward distinction.

**`add_to_open_dir(vn, direction)`** — Direction-aware open list insertion. Tracks generation counts per direction using composite keys `(position, direction)` to avoid undercounting when a position appears in both frontiers.

**`add_to_close_dir(vn, direction, is_expended=True)`** — Direction-aware closed list insertion. Increments per-direction expansion stats. Includes a safeguard check for double-expansion across frontiers.

**`get_neighbors_dir(vn, direction)`** — Like `get_neighbors`, but calculates the `md` heuristic toward the correct target: `goal_pos` for forward search, `start_pos` for backward search.

**`merge_paths()`** — Stitches the final path by tracing the forward parent chain (start → meeting point) and the backward parent chain (meeting point → goal), combining them into a single path.

**Abstract Methods:**
- `check_collision(node, other_open, other_closed)` — Tests if a node exists in the opposing frontier
- `decide_direction()` — Selects which frontier to expand next

---

### 5.4 MXA*

**File:** `algorithms/MXA_Star/MxaStar.py`

MXA\* extends A\* with an **Oracle-based exact heuristic** and **Lazy Evaluation**. Instead of using Manhattan distance, it runs a sub-search (the Oracle) to compute the true shortest-path cost from a node to the goal, accounting for known obstacles.

#### Key Concepts

- **Oracle (Low-Level Search):** An internal A\* search that finds the exact cost from a node to the goal, treating the high-level open list and closed list as additional obstacles (pruning nodes already covered by the main search).
- **Lazy Evaluation:** When a node is popped from the open list, its heuristic may be stale (computed with an outdated wall set). Rather than expanding it immediately, MXA\* re-evaluates the heuristic. If the new value is higher, the node is re-inserted into the open list.
- **Iteration Counter:** Each expansion increments `last_iteration`. Nodes stamped with the current iteration are considered valid; older ones trigger re-evaluation.

#### `calc_h(v1, v2) -> int`

1. If no walls are known yet, returns Manhattan distance (no need for the Oracle).
2. Checks the heuristic cache `self.h_updated`: if the cached value was computed with the same wall count and is valid, returns it directly.
3. Otherwise, launches the Oracle sub-search with a pruning bound derived from the next-best node's `f`-value.
4. Caches the result (keyed by position and wall count).
5. Handles negative results (pruning cutoff) and infinity (unreachable).

#### `get_next_expansion_node() -> Node`

Pops the best node and enters a verification loop:

- **Case A (Infinite heuristic):** The Oracle found no path. The node is pushed back with `f = inf`, the iteration counter is incremented, and a new node is popped.
- **Case B (Heuristic increased):** A wall was discovered, raising the cost. The node is pushed back with the updated `f`-value.
- **Case C (Heuristic consistent):** The node is valid and returned for expansion.

Each re-insertion increments `lazy_switch`.

#### `add_to_close(vn)`

Calls the base `add_to_close` and then increments `last_iteration`, invalidating all nodes in the open list that were generated in a previous iteration.

#### `get_low_level()`

Constructs the Oracle by combining `closed_list.keys()` and `wall_list` into a single obstacle set, and passing the current `open_list` for dominance pruning.

---

### 5.5 MXA* LE (Late Evaluation)

**File:** `algorithms/MXA_Star/MxaStarLE.py`

A variant of MXA\* that defers wall sensing until expansion time. In standard A\*, walls are checked when neighbors are **generated**. In MXA\* LE, walls are checked only when a node is **popped** for expansion.

#### Differences from MXA\*

The `search()` method is overridden with a modified main loop:

1. After popping the best node (with lazy evaluation via `get_next_expansion_node()`), the algorithm calls `self.is_wall(vn.position)`.
2. If the node is a wall, it is added to the closed list with `is_expended=False` (so it does not inflate expansion statistics) and skipped.
3. During neighbor generation, **no wall check** is performed — neighbors are added to the open list regardless.

This trades increased open-list size for reduced sensing costs, which can be beneficial when sensing is expensive.

---

### 5.6 LowLevelSearch (MXA* Oracle)

**File:** `algorithms/MXA_Star/LowLevelSearch.py`

The Oracle sub-search used by MXA\*. It is itself an A\* search that operates within the context of the high-level search.

#### Constructor

| Parameter | Description |
|-----------|-------------|
| `grid` | The underlying map data |
| `known_obstacles` | Union of the high-level closed list and discovered walls |
| `high_level_open_list` | The main search's open list, used for dominance pruning |
| `dimensions` | Optional 3D dimensions tuple |

A dummy start/goal position is used for the base class constructor; the actual positions are set in `search()`.

#### `is_wall(vn) -> bool`

An obstacle is defined as:
1. The node's position is in `known_obstacles` (closed list or wall), **OR**
2. The node exists in the high-level open list **and** its accumulated cost (`g + start_g`) is greater than or equal to the existing open-list node's `g`-value (dominance pruning — avoid exploring states the main search will handle more efficiently)

#### `search(vs, vg, start_g, min_f) -> Tuple[float, List]`

Runs a bounded A\* search:
1. If the goal is reached, returns `(f-value, path)`.
2. If the current node's `f + start_g > min_f` (pruning bound), returns `(f * -1, [])` — negative value indicates cutoff.
3. If the open list empties, returns `(inf, [])` — unreachable.

---

### 5.7 MXBAE*

**File:** `algorithms/MXBAE_Star/MxbaeStar.py`

The main bidirectional algorithm. Extends `BidirectionalSearchAlgorithm` with Oracle-based exact heuristics, lazy evaluation, and collision detection between frontiers.

#### Direction Selection: `decide_direction() -> int`

Uses a priority cascade:
1. If one open list is empty, expand the other
2. Expand the direction with the lowest minimum `f`-score
3. Expand the direction with the smaller open list
4. Maintain momentum (keep the current direction; default to forward)

#### Collision Detection: `check_collision(node, other_open, other_closed) -> bool`

When a node is generated, it is checked against the opposing frontier's open and closed lists. If a match is found, the combined cost `node.g + opp_node.g` is compared against `self.UP`. If better, `UP` is updated and `meeting_node` is recorded.

#### Wall Sensing: `is_wall(position)`

Overrides the base class to **invalidate both caches** when a new wall is discovered. Since a newly discovered wall may affect heuristic values in both search directions, both `last_iteration_f` and `last_iteration_b` are incremented.

#### Heuristic: `calc_h(v1, v2) -> float`

Direction-aware heuristic computation:
1. Selects the target position and cache based on `self.direction`
2. Checks the direction-specific cache (keyed by position and wall count)
3. If not cached, launches the Oracle with a pruning bound from the current direction's open list minimum `f`-value

#### Node Selection: `get_next_expansion_node() -> Node | None`

The most complex method — combines termination checking, direction selection, and lazy evaluation:

1. **Termination Check:** Computes `LB = max(min_f_forward, min_f_backward)`. If `UP <= LB`, the optimal path has been found — returns `None`.
2. **Direction Selection:** Calls `decide_direction()` and pops from the chosen open list.
3. **Lazy Evaluation Loop:** Checks if the popped node's `generation_iteration` matches the current direction's `last_iteration`:
   - **Case A (Infinite):** Oracle found no path. Push back with `f = inf`, re-pick direction.
   - **Case B (Increased):** Push back with updated `f`, re-pick direction.
   - **Case C (Consistent):** Stamp the node with the fresh iteration and return it.

#### Main Search Loop: `search(vs, vg) -> Generator`

1. Initialize both start nodes (forward from `vs`, backward from `vg`) with Manhattan distance heuristics
2. While both open lists are non-empty:
   - Call `get_next_expansion_node()` (handles termination, direction, lazy eval)
   - If `None` returned, `UP <= LB` — break (optimal solution found)
   - Expand the node: add to closed list, generate neighbors
   - For each neighbor: sense walls (Early Evaluation), check collision with opposing frontier, compute exact heuristic, add to open list
3. Return final path via `merge_paths()` or failure state

---

### 5.8 LowLevelMxbaeStar (MXBAE* Oracle)

**File:** `algorithms/MXBAE_Star/LowLevelMxbaeStar.py`

The Oracle for MXBAE\*, extending the base MXA\* Oracle with opposing-frontier awareness.

#### Additional Constructor Parameters

| Parameter | Description |
|-----------|-------------|
| `opp_open` | The opposing direction's open list |
| `opp_closed` | The opposing direction's closed list |

#### `is_wall(vn) -> bool`

Same logic as `LowLevelSearch.is_wall`: checks `known_obstacles` and applies dominance pruning against the high-level open list.

#### `search(vs, vg, start_g, min_f) -> Tuple[float, List]`

Extended A\* with frontier collision detection:

1. After expanding a node, checks for collision against the opposing frontier:
   - **Case A (Opposing Closed):** The opposing node's `g`-value is proven optimal. Records `vn.g + opp.g` as `best_cost` if better. **Prunes** (continues to next node).
   - **Case B (Opposing Open):** The opposing node's `g`-value is a guess. Records `best_cost` but does **not** prune — continues expanding to find potentially better paths.
2. **Optimality Guarantee:** If the current node's `f >= best_cost`, terminates — the best collision found is provably optimal.
3. Only adds neighbors to the open list if their `g + h < best_cost` (cost-based pruning).

---

### 5.9 NewMxbaeStar (Improved MXBAE*)

**File:** `algorithms/new_MXBAE_Star/NewMxbaeStar.py`

The improved variant of MXBAE\*. The high-level search logic is identical to `MxbaeStar` — the improvement is entirely in the Oracle (`NewLowLevelMxbaeStar`).

---

### 5.10 NewLowLevelMxbaeStar (Improved MXBAE* Oracle)

**File:** `algorithms/new_MXBAE_Star/NewLowLevelMxbaeStar.py`

The key innovation of the improved variant. The differences from `LowLevelMxbaeStar`:

#### Simplified Collision Handling

When the Oracle encounters a node that exists in the opposing **open** list, it immediately returns the combined cost `vn.g + opp_node.g` along with the path — no best-cost tracking loop. This makes the Oracle **eager** rather than exhaustive at collision points.

The opposing closed list collision check is commented out, meaning the Oracle only looks at the opposing open list.

#### `base_h_func_min_max(p1, p2) -> Tuple[int, int, int]`

This is the central innovation. The method overrides the base class to inject opposing-frontier information directly into the heuristic:

1. Computes the standard `(Manhattan, min_delta, max_delta)` tuple from the base class
2. Checks if position `p1` exists in the opposing open list
3. If a collision is found, **replaces** `md[0]` (the Manhattan distance / primary heuristic) with `opp_node.g` while preserving `md[1]` and `md[2]`

This means the Oracle's heuristic for a node that has been reached by the opposing search is the opposing node's proven `g`-value — providing a tighter, more informed estimate than Manhattan distance. This reduces the Oracle's search space and leads to fewer node expansions.

---

## 6. GUI Visualization

**File:** `gui/visualization_runner.py`

An interactive Pygame-based visualization tool for watching search algorithms execute in real time on 2D maps.

#### Features

| Feature | Details |
|---------|---------|
| **Camera Controls** | Click-and-drag panning; scroll-wheel zoom (cursor-centered) |
| **Execution Control** | Space to play/pause; Right Arrow to step one iteration; R to reset |
| **Speed Control** | Up/Down arrows adjust FPS (1–1000) |
| **Viewport Culling** | Only draws cells visible in the current viewport for performance |
| **Bidirectional Support** | Renders forward frontier (green/red) and backward frontier (blue) separately |
| **Oracle Path** | Renders the Oracle's latest internal path as an orange "ghost" overlay |
| **Side Panel** | Real-time statistics: expanded/generated counts, bidirectional bounds (UP/LB), direction flips, Oracle stats, final cost, and compute time |

#### Color Scheme

| Element | Color |
|---------|-------|
| Background | Dark Grey (30, 30, 30) |
| Walls (God Mode) | Dark Grey (50, 50, 50) |
| Sensed Walls | Medium Grey (100, 100, 100) |
| Start | Yellow |
| Goal | Magenta |
| Forward Open | Green |
| Forward Closed | Red |
| Backward Open | Light Blue |
| Backward Closed | Dark Blue |
| Meeting Point | Purple |
| Final Path | White |
| Oracle Ghost Path | Orange |

---

## 7. Entry Point (main.py)

**File:** `main.py`

The project's main entry point provides three execution modes, selected by uncommenting the appropriate function call in `__main__`:

### `run_gui_mode()`

Launches the Pygame visualization runner. Loads a 2D map, sets start/goal, and runs the selected algorithm interactively.

### `run_fast_single()`

Runs a single algorithm headlessly. Auto-detects 2D vs 3D based on the start position tuple length. Logs results to `tests/results.csv`.

### `run_fast_batch()`

Reads a `.scen` file and runs a list of algorithms on every scenario in sequence. Uses `FastRunner.run_batch()`.

### Configuration

The algorithm and map are selected at the top of the file:

```python
algorithm_class = AStar       # Change to MxaStar, MxbaeStar, NewMxbaeStar, etc.
map_file = "path/to/map"
start_pos = (row, col)        # 2D, or (x, y, z) for 3D
goal_pos = (row, col)
```

---

## 8. Class Hierarchy Diagram

```
SearchAlgorithm                          (Abstract base — grid, walls, sensing, neighbors)
├── AStar                                (Standard A*)
│   ├── MxaStar                          (MXA* — Oracle + Lazy Evaluation)
│   │   └── MxaStarLE                    (MXA* Late Evaluation variant)
│   ├── LowLevelSearch                   (Oracle for MXA*)
│   ├── LowLevelMxbaeStar               (Oracle for MXBAE*)
│   └── NewLowLevelMxbaeStar            (Improved Oracle for MXBAE*)
│
└── BidirectionalSearchAlgorithm         (Abstract base — dual frontiers, UP/LB, collision)
    ├── MxbaeStar                        (MXBAE* — Bidirectional + Oracle)
    └── NewMxbaeStar                     (Improved MXBAE*)
```

Note: All Oracle classes (`LowLevelSearch`, `LowLevelMxbaeStar`, `NewLowLevelMxbaeStar`) inherit from `AStar` because they are themselves A\* searches operating within the context of the high-level algorithm.

---

## 9. Key Concepts and Terminology

### Sensing Model
The algorithms operate under a **sensing cost model** where checking whether a cell is a wall incurs a cost. Each position is sensed at most once (tracked via `self.sensing`). The total number of sensed cells is a key performance metric alongside expanded/generated node counts.

### Lazy Evaluation
A technique where the heuristic value of a node is not trusted at face value. When a node is popped from the open list, its heuristic is **recomputed** using the latest knowledge (discovered walls). If the new value is higher, the node is pushed back with its updated cost. This avoids the need to propagate wall discoveries through the entire open list.

### Iteration Counter
A monotonically increasing integer (`last_iteration`) that is incremented each time a node is expanded (or a wall is discovered). Each node is stamped with the iteration at which it was generated (`generation_iteration`). When a node is popped and its stamp does not match the current iteration, it is flagged for heuristic re-evaluation.

### Oracle (Low-Level Search)
An internal A\* sub-search that computes the **exact** shortest-path cost from a node to the goal (or to the opposing frontier in bidirectional variants). The Oracle treats the high-level search's closed list and open list as additional constraints:
- **Closed list → obstacle:** Nodes already expanded by the main search are treated as impassable.
- **Open list → dominance pruning:** Nodes in the main open list with lower `g`-values are also treated as obstacles, because the main search will reach them more efficiently.

### Upper Bound (UP) and Lower Bound (LB)
In bidirectional search:
- **UP:** The cost of the best complete path found so far (via frontier collision). Initialized to infinity.
- **LB:** `max(min_f_forward, min_f_backward)` — the theoretical minimum cost of any undiscovered path.
- **Termination:** When `UP <= LB`, the current best path is provably optimal.

### Frontier Collision
When the forward search generates a node that the backward search has already explored (or vice versa), the two partial paths can be stitched together. The combined cost `g_forward + g_backward` is a candidate for the upper bound.

### Direction Selection
MXBAE\* must decide which frontier to expand at each step. The strategy prioritizes: the direction with the lower minimum `f`-score, then the smaller open list, then momentum (staying with the current direction).
