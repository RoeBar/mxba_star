# MXBA\* — Bidirectional A\* with Oracle Heuristics

A heuristic search research project on grid-based pathfinding. The subject of study is
**MXBA\***, a bidirectional A\* that computes *exact* heuristics with an internal Oracle
sub-search instead of a closed-form estimate, and the family of variants built on it.

The metric under study is **sensing cost**: how many grid cells the algorithm had to query
for obstacle status in order to find an optimal path. Expansions, generated nodes and wall
clock time are recorded alongside it.

Both **2D grids** (Moving AI Lab `.map`) and **3D voxel grids** (`.3dmap`) are supported.

Run everything from the **repository root**. That is what puts the project packages on the
import path. There are no `__init__.py` files at the top level.

---

## Quick start

Python **3.11** is the target (see `.python-version`). There are two environments because
the GUI needs CPython while the benchmarks are much faster under PyPy. Both install from
the same `requirements.txt`; the `pygame` line carries a marker so PyPy skips it
automatically.

```powershell
# CPython: GUI + everything else
py -3.11 -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt

# PyPy 3.11: headless benchmarks only (optional, but much faster)
pypy3 -m venv .venv-pypy
.\.venv-pypy\Scripts\pip install -r requirements.txt
```

| Package | Needed for |
|---|---|
| `pygame` | The launcher and the search visualizer (CPython only) |
| `pebble` | Per-scenario timeouts in the benchmark runner |
| `numpy` | The `*OE` algorithms; the algorithm registry imports them, so benchmarks need it too |

Open the launcher (single-scenario runs, visualize, and GUI benchmarks):

```powershell
.\.venv\Scripts\python main.py
```

Headless batch run (PyPy). Full flags are in [CLI reference](#cli-reference).

```powershell
.\.venv-pypy\Scripts\python core/benchmark/resumable.py `
  --list-file tests/scenario_lists/final_project_scenarios.csv `
  --algorithms MxbaMG --cores 4 --timeout 300 --run-name my_run
```

---

## The launcher

```powershell
.\.venv\Scripts\python main.py
```

This opens a windowed wizard. Buttons show their keyboard shortcut; Esc always goes
back one screen, and only **Quit** on the home screen (or closing the window) exits.

### Single scenario

1. **Home** — Stored scenarios, New scenario, Benchmark, or Quit.
2. **Stored scenarios** — list with a map preview. Edit name, note, algorithm, and
   watch node in place. **Set start/goal** arms click-on-preview (start, then goal).
   Delete asks for confirmation. Continue goes to Run setup. Changes are saved when
   you leave the screen.
3. **New scenario** — pick a map type and map, then pick start/goal either from the
   map's `.scen` list (filterable by min/max optimal cost) or by clicking the preview.
   3D maps have no preview; pick from the `.3dscen` list only.
4. **Run setup** — choose an algorithm, Visualize or Fast run, and optional watch /
   admissibility toggles. New scenarios can be **saved to the library** here.
5. **Fast run** draws a "Running…" frame, then **Run finished — Continue**.
6. **Statistics report** — grouped metrics. Run again, Back to menu, or Quit.
   A failed run lands on an **Error** screen with the exception and a traceback tail
   instead of crashing the window.

| Screen | Shortcuts |
|---|---|
| Home | `S` stored, `N` new, `B` benchmark, Esc quit |
| Most screens | Esc back, Enter continue |
| Stored | Del delete (confirm with `Y`) |
| Run setup | `V` visualize, `F` fast run |
| Report | `R` run again, `Q` quit |
| Benchmark pick | `N` new list, Enter start, `R` resume, `T` retry timeouts |
| Benchmark run | `S` stop, `C` continue |

**Visualize** opens the time-travel debug view: the search is paused at step zero and you
step forward and backward through it, inspecting per-node state. 2D maps only.

**Fast run** executes the search headlessly. Each run is appended to `tests/results.csv`.

Two optional research tools ride along with either mode:

- **Watch node** prints every change to a single cell's high-level heuristic as it happens.
- **Admissibility check** re-derives each Oracle heuristic against the real-map shortest
  path and flags any value that exceeds it, writing violations to
  `tests/admissibility_violations.csv` (created on demand).

### The scenario library

Saved scenarios live in `tests/scenario_lists/library.json`. Add and edit them in the
launcher; you can still append an object by hand:

```json
{
  "name": "maze512-32-3 reopen bug",
  "map_file": "maps/maze/maze_map/maze512-32-3.map",
  "start": [109, 367],
  "goal": [172, 451],
  "algorithm": "MxbaMG",
  "watch_node": null,
  "note": "optimal 76. Reopen bug at (167,453)."
}
```

`start` and `goal` are `[row, col]` for 2D maps and `[x, y, z]` for `.3dmap` files; the
dimensionality is inferred from their length. `.scen` files store x then y, and the
launcher converts them to `(row, col)` when you pick an entry. `map_file` is relative
to the repository root. `watch_node` is `[row, col]` or `null`.

### Benchmarks from the launcher

Home **Benchmark** (`B`) runs the same resumable batch runner as the CLI, as a PyPy
subprocess, so the window stays responsive.

1. **Pick** a scenario-list CSV under `tests/scenario_lists/`, or **Resume** a previous
   run from `tests/benchmark_runs/` (those with a `launcher_config.json`).
2. **New list** samples maps and `.scen` entries by type and cost band, then writes a
   CSV and returns you to Pick with that file selected.
3. **Setup** chooses algorithms, cores, timeout, max cost, and a run name. If that
   folder already exists, the GUI offers **Resume instead** rather than overwriting.
4. **Running** shows session progress (`done/total` this subprocess), saved completed
   pairs in the raw CSV, an error count, and a live log tail.
5. **Stop** (`S`) kills the worker process tree. **Continue** (`C`) relaunches with
   `--resume`. Closing the window also stops the children; reopen the launcher and
   resume the run from Previous runs — completed rows are not redone.
6. **Statistics** lists per-algorithm SUCCESS / TIMEOUT / SUBOPTIMAL_ERROR / ERROR
   counts plus mean time and sensing on successes.

Output always lands in `tests/benchmark_runs/<run-name>/`:

- `benchmark_raw.csv` — one row per (instance, algorithm), appended as work finishes
- `benchmark_summary.txt` — written when the runner completes
- `launcher_config.json` — enough to resume after the GUI was closed

The GUI prefers `.venv-pypy`; if that interpreter is missing it falls back to the
current CPython and shows a slower-run warning. Esc is disabled while a run is live
(stop it first). The CLI below is the headless alternative.

---

## CLI reference

Every command below supports `--help`. Run them from the repository root.

Use **PyPy** (`.venv-pypy`) for `resumable.py` and the PowerShell wrapper. CPython
(`.venv`) is fine for generating lists and comparison tables.

### Resumable benchmark — `core/benchmark/resumable.py`

Reads a scenario-list CSV, runs the requested algorithms across worker processes with a
per-scenario timeout, verifies each result against baseline A\*, and writes everything
under `tests/benchmark_runs/<run-name>/`. Interrupted runs resume without redoing
finished work. TIMEOUT rows are retried.

```powershell
# Fresh run
.\.venv-pypy\Scripts\python core/benchmark/resumable.py `
  --list-file tests/scenario_lists/final_project_scenarios.csv `
  --algorithms MxbaMG,MG_MultiEvalLE `
  --cores 4 --timeout 300 --run-name my_run

# Resume it: completed rows are skipped, TIMEOUT scenarios are retried
.\.venv-pypy\Scripts\python core/benchmark/resumable.py `
  --list-file tests/scenario_lists/final_project_scenarios.csv `
  --algorithms MxbaMG,MG_MultiEvalLE `
  --run-name my_run --resume
```

| Flag | Meaning |
|---|---|
| `--list-file` | Scenario list CSV, relative to the repo root or absolute (required) |
| `--algorithms` | Comma-separated registry names (default `MxbaMG`) |
| `--map-type` | Only queue scenarios under `maps/<TYPE>/...`, repeatable (default: all) |
| `--cores` | Worker processes (default 2) |
| `--timeout` | Per-algorithm wall-clock cap in seconds (default 300) |
| `--max-cost` | Skip scenarios whose optimal cost exceeds this (default 250) |
| `--run-name` | Output folder under `tests/benchmark_runs/` (required with `--resume`) |
| `--resume` | Skip completed rows, retry the timeouts |

When resuming, pass the same `--map-type` arguments you used originally (or omit them both
times), or the queue will not line up.

**Output** (in `tests/benchmark_runs/<run-name>/`):

- `benchmark_raw.csv` — one row per (instance, algorithm)
- `benchmark_summary.txt` — written when the run finishes

`--algorithms` names come from `core/algorithm_registry.py` (see [Algorithms](#algorithms)).

### Generate a scenario list — `core/benchmark/generate_scenario_list.py`

Samples maps and start/goal pairs from the `.scen` files shipped with the maps, filtered
by optimal path cost. Writes a CSV with columns `map_file,start,goal`.

```powershell
.\.venv\Scripts\python core/benchmark/generate_scenario_list.py `
  --map-types random maze room --maps-per-type 5 --scenarios-per-map 10 `
  --min-cost 120 --max-cost 250
```

| Flag | Meaning |
|---|---|
| `--map-types` | Directory names under `maps/` (required) |
| `--maps-per-type` | Unique maps sampled per type (required) |
| `--scenarios-per-map` | Unique scenarios sampled per map (required) |
| `--min-cost` / `--max-cost` | Eligible optimal-cost window (defaults 120 / 250) |
| `--output` | Output CSV (default: auto-named under `tests/scenario_lists/`) |

**Output:** a CSV under `tests/scenario_lists/` (or `--output`). The launcher Benchmark
flow can generate the same kind of list from **New list**.

### Comparison table — `scripts/benchmark_comparison_table.py`

Pivots one or more `benchmark_raw.csv` files into a wide table with one column group
per map type.

```powershell
.\.venv\Scripts\python scripts/benchmark_comparison_table.py `
  --files tests/benchmark_runs/run_a/benchmark_raw.csv tests/benchmark_runs/run_b/benchmark_raw.csv `
  --labels MxbaMG MG_MultiEvalLE `
  --combine --output tests/benchmark_runs/comparison_table.csv
```

| Flag | Meaning |
|---|---|
| `--files` | One or more `benchmark_raw.csv` paths (required) |
| `--labels` | One label per file (default: parent folder name) |
| `--combine` | Merge all inputs into a single wide table |
| `--exclude-algorithms` | Drop rows by exact algorithm name |
| `--output` | Save the table as CSV |

### PyPy wrapper — `scripts/run_benchmark_resumable_pypy.ps1`

Picks the PyPy interpreter and routes output into the on-record folders by LE / non-LE
category, using `tests/scenario_lists/final_project_scenarios.csv`. Extra flags are
forwarded to `resumable.py`.

```powershell
.\scripts\run_benchmark_resumable_pypy.ps1 MxbaMG --cores 4
.\scripts\run_benchmark_resumable_pypy.ps1 MG_MultiEvalLE --timeout 300 --resume
.\scripts\run_benchmark_resumable_pypy.ps1            # prints usage
```

**Output:**

- LE algorithms (name ends with `LE`): `tests/on_record/final_project_scenerios/LE/<AlgorithmName>/`
- Non-LE algorithms: `tests/on_record/final_project_scenerios/none_LE/<AlgorithmName>/`

---

## Core ideas

**Sensing model.** Checking whether a cell is a wall costs something. Each position is
sensed at most once, tracked per run. Fewer sensed cells for the same optimal path is the
improvement the algorithms compete on.

**Oracle (low-level search).** Rather than a Manhattan estimate, a node's heuristic comes
from a secondary A\* that computes the exact shortest-path cost to the target. The Oracle
runs against the high-level search's own state, which is what makes it both exact and
cheap:

- Closed list becomes obstacle. Cells the main search already expanded are impassable.
- Open list becomes dominance pruning. Cells the main search will reach more cheaply
  (lower `g`) are also treated as impassable.

**Lazy evaluation (LE).** A popped node's heuristic is not trusted at face value. It is
recomputed against the walls discovered since the node was generated; if the value grew,
the node goes back on the open list. This avoids propagating each wall discovery through
the whole open list. A monotonically increasing iteration counter stamps every node, and a
stale stamp is what triggers re-evaluation.

**Upper and lower bounds.** In bidirectional search, `UP` is the best complete path cost
found so far via frontier collision and `LB` is `max(min_f_forward, min_f_backward)`. When
`UP <= LB` the current path is provably optimal and the search stops.

**Frontier collision.** When the forward search reaches a node the backward search already
explored, the two halves stitch into a candidate path of cost `g_forward + g_backward`.

**Direction selection.** At each step MXBA\* picks a frontier to expand: lower minimum
`f` first, then the smaller open list, then momentum (stay with the current direction).

**Multi-eval.** Instead of one Oracle call per expansion, the multi-eval variants evaluate
several candidates before committing, trading Oracle work for fewer sensed cells.

**Gap heuristics.** The MG (Manhattan gap) and DIG (diagonality gap) families feed the
Oracle a structural lower bound derived from the geometry between the two frontiers.

**OE (obstacle estimation).** The `*OE` variants layer an anisotropic Markov random field
over the known walls to predict where unsensed obstacles likely are, and probe accordingly.
These are the only algorithms that require numpy.

---

## Algorithms

All names below are valid values for the launcher's algorithm picker and for the
benchmark runner's `--algorithms` flag. They come from a single registry,
`core/algorithm_registry.py`.

| Family | Algorithms | Notes |
|---|---|---|
| Baseline | `AStar` | Manhattan heuristic, optimal reference |
| MXA\* | `MxaStar`, `MxaStarLE`, `MxaOE` | Unidirectional with Oracle; `LE` defers sensing, `OE` adds obstacle estimation |
| MXBA\* base | `MxbaStar`, `MxbaStarLE`, `MxbaStar_MultiEval`, `MxbaStar_MultiEvalLE` | Bidirectional with frontier-aware Oracle |
| TD | `MxbaStar_TD`, `MxbaStar_TDLE`, `TD_MultiEval`, `TD_MultiEvalLE`, `TD_MultiEvalOE` | Tie-breaking family |
| MG | `MxbaMG`, `MxbaMGLE`, `MxbaMGFullOpen`, `MxbaMGFullOpenLE`, `MG_MultiEval`, `MG_MultiEvalLE`, `MG_MultiEvalOE` | Manhattan-gap family |
| DIG | `MxbaDIG`, `MxbaDIGLE`, `DIG_MultiEval`, `DIG_MultiEvalLE` | Diagonality-gap family |

---

## Project structure

```
main.py                          Opens the launcher
requirements.txt                 One file, CPython and PyPy

algorithms/                      Search implementations
  SearchAlgorithm.py             Abstract base for all searches
  AStar.py                       Baseline
  BidirectionalSearchAlgorithm.py
  MXA_Star/                      MXA*, MXA* LE, and its Oracle
  MxaOE/                         Obstacle-estimation MXA* + the MRF field
  MXBA_Star/
    base/                        MXBA*, LE, MultiEval, Oracle, OE mixin
    TD/                          Tie-breaking family
    MG/                          Manhattan-gap family
    DIG/                         Diagonality-gap family

core/                            Shared runtime (no pygame)
  algorithm_registry.py          Single source of truth for algorithm names
  map_loader.py                  2D .map and 3D .3dmap loaders
  scen_parser.py                 Moving AI .scen / .3dscen parsing
  csv_logger.py                  Fast-run result row writer
  fast_runner.py                 Headless single run, returns the stats dict
  scenario_writer.py             Writes scenario-list CSVs
  data_structures/               Node, MinHeap, Open_list
  launcher/                      Scenario library, map/.scen browser, benchmark subprocess
  benchmark/                     Resumable batch runner, scenario-list generator
  debug/                         Time-travel controller, trackers, watch, verifier

gui/                             Pygame windows
  visualization_runner.py        Base pygame view with camera pan/zoom
  debug_visualization_runner.py  Time-travel debug view
  launcher/                      Multi-screen launcher (home, stored, new, benchmark, stats)

maps/                            .map, .3dmap, .scen / .3dscen assets, grouped by type
scripts/                         PyPy wrapper and result-comparison tools
tests/                           Research data and run output (not a pytest suite)
```

### `tests/`

This directory holds research output and scenario data, not a pytest suite.

| Path | What it is |
|---|---|
| `tests/scenario_lists/` | **Inputs.** CSVs with columns `map_file,start,goal` that the benchmark runner and the launcher Benchmark flow consume. `library.json` is the launcher's stored-scenario library. `old/` is archived lists. |
| `tests/benchmark_runs/<run-name>/` | **Live benchmark output** from the GUI or `resumable.py`: `benchmark_raw.csv`, `benchmark_summary.txt`, and (GUI) `launcher_config.json`. Gitignored. |
| `tests/on_record/` | **Curated committed results** backing the write-up. Per-experiment folders with raw CSVs, summaries, and comparison tables. The PowerShell wrapper writes into `final_project_scenerios/`. |
| `tests/results.csv` | Fast-run append log from the launcher / `FastRunner`. Regenerated, gitignored. |
| `tests/admissibility_violations.csv` | Written only when the admissibility toggle is on. Regenerated, gitignored. |
| `tests/demo_frames/` | Screenshots used in the write-up. |
