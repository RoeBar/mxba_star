---
name: Resumable List Benchmark
overview: Add a new standalone script `core/benchmark_resumable.py` that copies list-mode execution from `benchmark.py`, adds `--map-type` filtering, per-(instance, algorithm) resume from `benchmark_raw.csv`, ERROR logging for worker crashes, and full summary hydration—without touching the original benchmark module.
todos:
  - id: scaffold-file
    content: Create core/benchmark_resumable.py with copied workers, registry, path setup
    status: completed
  - id: runner-class
    content: Implement ResumableListBenchmarkRunner (init, CSV, parse, resume load/hydrate, execute loop)
    status: completed
  - id: error-logging
    content: Add ERROR CSV rows in except Exception; fix 2D coords in timeout/error handlers
    status: completed
  - id: cli-main
    content: "Flat argparse: --list-file, --map-type, --resume, --run-name, etc."
    status: completed
  - id: summary-copy
    content: Copy generate_summary verbatim; verify hydration + new results merge
    status: completed
  - id: smoke-test
    content: "Run small list (2 scenarios, 1 algo): fresh → resume → confirm skip count and summary"
    status: completed
isProject: false
---

# Standalone Resumable List-Mode Benchmark

## Deliverable

New file: [`core/benchmark_resumable.py`](core/benchmark_resumable.py) — runnable as:

```bash
python core/benchmark_resumable.py --list-file tests/my_scenarios.csv --map-type random --algorithms MxbaeMG,MxbaeMGFullOpen --cores 8 --timeout 300 --run-name benchmark_list
python core/benchmark_resumable.py --resume --run-name benchmark_list --list-file tests/my_scenarios.csv --map-type random --algorithms MxbaeMG,MxbaeMGFullOpen
```

[`core/benchmark.py`](core/benchmark.py) remains **unchanged**.

---

## Architecture

```mermaid
flowchart TD
    CLI[CLI args] --> Parse[_parse_list_file filter map_type]
    Parse --> Resume{--resume?}
    Resume -->|yes| LoadCSV[Load benchmark_raw.csv]
    LoadCSV --> Hydrate[Populate completed set + self.results]
    Resume -->|no| NewDir[Create tests/run_name/ + write CSV header]
    Hydrate --> Filter[Build tasks with pending algorithms only]
    NewDir --> Filter
    Filter --> Pool[pebble ProcessPool]
    Pool --> Append[Append rows to benchmark_raw.csv]
    Append --> Summary[generate_summary from full self.results]
```

---

## Code layout (single file, ~500–600 lines)

| Section | Source | Notes |
|---------|--------|-------|
| Path + imports + `ALGORITHM_REGISTRY` + `resolve_algorithm_names` | Copy verbatim from [`benchmark.py` L15–68](core/benchmark.py) | Same registry as today; aligns with your active algorithms when you update imports separately |
| `_worker_map_cache`, `_get_worker_map`, `_worker_baseline`, `worker_process_scenario` | Copy verbatim from [L74–264](core/benchmark.py) | No logic changes |
| `ResumableListBenchmarkRunner` | New class | List-only; no discover fields |
| `generate_summary` | Copy verbatim from [L651–748](core/benchmark.py) | Identical output format |
| `build_parser` / `main` | New flat CLI | No subparsers |

---

## CLI (flat `argparse`)

| Argument | Required | Behavior |
|----------|----------|----------|
| `--list-file` | yes | CSV with `map_file,start,goal` (same as today) |
| `--map-type` | yes | After parsing `map_type` from path segment `maps/<map_type>/...`, **strict equality**; non-matching rows are skipped but **row `id` still advances** so `instance` IDs stay stable vs prior runs |
| `--algorithms` | no (default `MxbaeStarLE`) | Comma-separated registry keys |
| `--cores` | no (default 2) | `pebble.ProcessPool(max_workers=...)` |
| `--timeout` | no (default 300) | Per-algo + pool schedule timeout `timeout + 2` |
| `--run-name` | no on fresh run; **required with `--resume`** | Output dir `tests/<run-name>/` |
| `--resume` | flag | Recovery mode (see below) |

Remove: `discover`, subcommands, `--map-types`, `--maps-per-type`, `--order`, scenario-step knobs.

---

## Run directory and CSV lifecycle

### Fresh run (no `--resume`)

Mirror current [`BenchmarkRunner.__init__`](core/benchmark.py) behavior:

- `tests/<run_name>/` or timestamp `run_YYYYMMDD_...` if `--run-name` omitted
- If folder exists, append timestamp suffix (same collision rule as today)
- `os.makedirs` + `_init_csv()` writes header with mode `'w'`

### Resume (`--resume`)

Per your choice: **fail fast** if setup is invalid:

- Require non-empty `--run-name`
- `tests/<run_name>/` must exist (`FileNotFoundError` with clear message if not)
- **Do not** append timestamp suffix; use exact folder
- **Do not** truncate CSV

If `benchmark_raw.csv` is missing inside an existing run dir: treat as empty completed set (0 skips) and create file with header on first write.

If CSV exists:

1. Read all data rows via `csv.DictReader`
2. Build `completed: Set[Tuple[int, str]]` = `(int(row['instance']), row['algorithm'])` for **every** row (SUCCESS, TIMEOUT, ERROR, etc.)
3. **Hydrate** `self.results[map_type][f"{map}_{instance}"][algorithm] = row_dict` (cast numeric fields as needed for summary stats)
4. Print: `Found X completed tasks in CSV, skipping them...` where **X = len(completed)**

`_init_csv()`: skip header write when resuming and file already exists.

`_log_to_csv()`: always append (`'a'`), same columns as today.

---

## Task queue and per-algorithm resume

Current workers run **one scenario × N algorithms** per task. Resume granularity is **(instance, algorithm)**, implemented without changing the worker:

```python
pending_algos = [A for A in self.algorithms if (scen['id'], A.__name__) not in completed]
if not pending_algos:
    continue  # entire scenario skipped
task = (map_path, map_type, map_name, scen, pending_algos, timeout)
```

- Group by `map_path` (keeps `_worker_map_cache` hot per map)
- `_total_tasks` = number of scenario tasks actually submitted (after skip)
- Progress `[done/total]` counts completed **scenario tasks** in this session (same UX as original list mode)

---

## Execution loop (list mode only)

Copy structure from [`_execute_from_list`](core/benchmark.py) L446–523:

- `ProcessPool` + `pool.schedule(worker_process_scenario, ...)` + `as_completed`
- On success: append each result row, update `self.results`
- On `TimeoutError`: same per-algorithm TIMEOUT rows as today (fix 2D start/goal strings in handler: use `start_row`/`start_col` for 2D, matching worker—not the discover-mode typo using `start_col` for 2D)

### New: `except Exception` crash handling

Replace print-only block with CSV logging so resume skips crashed work:

```python
for AlgoClass in task[4]:  # pending algos for this task
    data = {
        'map_type': map_type, 'instance': instance_id, 'algorithm': AlgoClass.__name__,
        'map': map_name, 'start': start_str, 'goal': goal_str,
        'time': 0.0, 'cost': -1, 'status': 'ERROR',
        'Error_Note': f'Unexpected Error: {e}',
        # numeric metric columns default to 0 via _log_to_csv / data.get
    }
    self._log_to_csv(data)
    self.results[map_type][f"{map_name}_{instance_id}"][AlgoClass.__name__] = data
```

---

## Summary generation

Copy `generate_summary()` unchanged. It reads only `self.results`, so resume must **hydrate historical rows** from CSV before the pool runs. New rows merge into the same nested dict during the run. Final `benchmark_summary.txt` covers the full run (historical + new).

Hydration helper `_row_to_result_dict(row)` maps CSV strings to ints/floats for keys used in summary: `sensing`, `generated`, `expanded`, `status`, etc.

---

## Helper methods on `ResumableListBenchmarkRunner`

| Method | Role |
|--------|------|
| `_parse_list_file()` | Same as benchmark + `if map_type != self.map_type: continue` |
| `_load_completed_from_csv()` | Returns `completed` set; hydrates `self.results` when resuming |
| `_hydrate_results_from_rows(rows)` | Populate `defaultdict` from CSV |
| `_execute()` | Single entry (no discover branch) |
| `_init_csv` / `_log_to_csv` | Resume-aware open modes |

---

## Integrity constraints (explicit)

- Do **not** edit [`core/benchmark.py`](core/benchmark.py)
- Worker functions: byte-for-byte copy of current implementation
- Summary: byte-for-byte copy of `generate_summary`
- Map-type filter only affects which list rows are queued; summary groups by `map_type` key from data (all rows for that type)

---

## Manual verification checklist

1. Fresh run on `tests/my_scenarios.csv` with `--map-type random` → only `random` rows in CSV/summary
2. Interrupt mid-run → re-run with same `--run-name --resume` → skip message, append-only CSV, no duplicate instance/algo rows
3. Force a worker crash → rows with `status=ERROR` → resume skips those pairs
4. Compare `benchmark_summary.txt` layout to a prior [`tests/benchmark_list_.../benchmark_summary.txt`](tests/benchmark_list_20260512_17h11m30s/benchmark_summary.txt) run on same data
