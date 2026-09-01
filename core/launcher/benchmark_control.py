"""Headless control for launcher-driven benchmarks.

The GUI stays on CPython. The actual run is always a subprocess of
core/benchmark/resumable.py, preferably under PyPy, so Stop cannot corrupt
the pygame loop and --resume still works after the window is closed.
"""

from __future__ import annotations

import csv
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any, Deque, Dict, List, Optional, Set, Tuple

from core.benchmark.generate_scenario_list import (
    CSV_FIELDNAMES,
    SCENARIO_LISTS_DIR,
    discover_directories,
    sample_maps,
)
from core.launcher.library import PROJECT_ROOT

SCENARIO_LISTS_ABS = os.path.join(PROJECT_ROOT, SCENARIO_LISTS_DIR)
RUNS_DIR = os.path.join(PROJECT_ROOT, "tests", "benchmark_runs")
CONFIG_NAME = "launcher_config.json"
RAW_NAME = "benchmark_raw.csv"
SUMMARY_NAME = "benchmark_summary.txt"

_RE_QUEUED = re.compile(r"Queued\s+(\d+)\s+scenario task")
_RE_PROGRESS = re.compile(r"\[(\d+)/(\d+)\s+completed\]")
_RE_FOUND = re.compile(r"Found\s+(\d+)\s+completed")
_RE_SUMMARY = re.compile(r"Summary generated successfully")
_RE_FAILED = re.compile(r"\[Scen\s+\d+\s+Failed\]")
_RE_SUBOPTIMAL = re.compile(r"SUBOPTIMAL_ERROR")
_RE_BARE_ERROR = re.compile(r"(?<!SUBOPTIMAL_)ERROR")

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass
class ListInfo:
    """One CSV under tests/scenario_lists/."""

    name: str
    rel_path: str
    rows: int
    map_types: List[str]


@dataclass
class RunInfo:
    """One folder under tests/benchmark_runs/."""

    run_name: str
    resumable: bool
    finished: bool
    data_rows: int
    done_pairs: int
    algorithms: List[str] = field(default_factory=list)
    list_file: str = ""


@dataclass
class BenchmarkConfig:
    list_file: str
    algorithms: List[str]
    cores: int = 2
    timeout: int = 300
    max_cost: float = 250.0
    run_name: str = ""

    def sanitized_run_name(self) -> str:
        return sanitize_run_name(self.run_name)


@dataclass
class ProcessSnapshot:
    done: int = 0
    total: int = 0
    errors: int = 0
    recent_lines: List[str] = field(default_factory=list)
    running: bool = False
    exit_code: Optional[int] = None
    finished_ok: bool = False
    user_stopped: bool = False
    csv_done: int = 0
    elapsed: float = 0.0
    command: List[str] = field(default_factory=list)
    interpreter: str = ""
    is_pypy: bool = False


def sanitize_run_name(name: str) -> str:
    """Strip path separators so the runner cannot write outside benchmark_runs/."""
    cleaned = name.strip().replace("\\", "_").replace("/", "_")
    cleaned = cleaned.replace("..", "_")
    if not cleaned:
        raise ValueError("Run name is empty.")
    return cleaned


def find_benchmark_python() -> Tuple[str, bool]:
    """Prefer .venv-pypy; fall back to the current interpreter."""
    candidates = [
        os.path.join(PROJECT_ROOT, ".venv-pypy", "Scripts", "pypy.exe"),
        os.path.join(PROJECT_ROOT, ".venv-pypy", "Scripts", "python.exe"),
        os.path.join(PROJECT_ROOT, ".venv-pypy", "bin", "pypy"),
        os.path.join(PROJECT_ROOT, ".venv-pypy", "bin", "python"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path, True
    return sys.executable, False


def run_dir_for(run_name: str) -> str:
    return os.path.join(RUNS_DIR, sanitize_run_name(run_name))


def save_config(config: BenchmarkConfig) -> str:
    run_dir = run_dir_for(config.run_name)
    os.makedirs(run_dir, exist_ok=True)
    payload = asdict(config)
    payload["run_name"] = sanitize_run_name(config.run_name)
    path = os.path.join(run_dir, CONFIG_NAME)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
        f.write("\n")
    return path


def load_config(run_dir: str) -> BenchmarkConfig:
    path = os.path.join(run_dir, CONFIG_NAME)
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    return BenchmarkConfig(
        list_file=raw["list_file"],
        algorithms=list(raw["algorithms"]),
        cores=int(raw.get("cores", 2)),
        timeout=int(raw.get("timeout", 300)),
        max_cost=float(raw.get("max_cost", 250.0)),
        run_name=raw.get("run_name") or os.path.basename(run_dir),
    )


def _count_csv_rows(rel_or_abs: str) -> Tuple[int, Set[str]]:
    path = rel_or_abs
    if not os.path.isabs(path):
        path = os.path.join(PROJECT_ROOT, rel_or_abs)
    rows = 0
    types: Set[str] = set()
    if not os.path.isfile(path):
        return 0, types
    with open(path, newline="", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.lower().startswith("map_file"):
                continue
            rows += 1
            parts = next(csv.reader([stripped]), [])
            if parts:
                segs = parts[0].replace("\\", "/").split("/")
                if len(segs) >= 2 and segs[0] == "maps":
                    types.add(segs[1])
    return rows, types


def list_scenario_lists() -> List[ListInfo]:
    if not os.path.isdir(SCENARIO_LISTS_ABS):
        return []
    results: List[ListInfo] = []
    for name in sorted(os.listdir(SCENARIO_LISTS_ABS), key=str.lower):
        if not name.endswith(".csv"):
            continue
        rel = f"{SCENARIO_LISTS_DIR.replace(os.sep, '/')}/{name}"
        rows, types = _count_csv_rows(rel)
        results.append(ListInfo(
            name=name,
            rel_path=rel.replace("\\", "/"),
            rows=rows,
            map_types=sorted(types),
        ))
    return results


def count_done_pairs(raw_csv: str) -> Tuple[int, int]:
    """Return (data_rows, unique non-TIMEOUT (instance, algorithm) pairs)."""
    if not os.path.isfile(raw_csv):
        return 0, 0
    pairs: Set[Tuple[str, str]] = set()
    data_rows = 0
    with open(raw_csv, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            data_rows += 1
            if row.get("status") == "TIMEOUT":
                continue
            pairs.add((row.get("instance", ""), row.get("algorithm", "")))
    return data_rows, len(pairs)


def count_timeout_pairs(raw_csv: str) -> int:
    """Return unique TIMEOUT (instance, algorithm) pairs in the CSV."""
    if not os.path.isfile(raw_csv):
        return 0
    pairs: Set[Tuple[str, str]] = set()
    with open(raw_csv, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("status") == "TIMEOUT":
                pairs.add((row.get("instance", ""), row.get("algorithm", "")))
    return len(pairs)


def list_runs() -> List[RunInfo]:
    if not os.path.isdir(RUNS_DIR):
        return []
    results: List[RunInfo] = []
    for name in sorted(os.listdir(RUNS_DIR), key=str.lower):
        path = os.path.join(RUNS_DIR, name)
        if not os.path.isdir(path):
            continue
        config_path = os.path.join(path, CONFIG_NAME)
        raw_path = os.path.join(path, RAW_NAME)
        summary_path = os.path.join(path, SUMMARY_NAME)
        data_rows, done_pairs = count_done_pairs(raw_path)
        algorithms: List[str] = []
        list_file = ""
        resumable = os.path.isfile(config_path)
        if resumable:
            try:
                cfg = load_config(path)
                algorithms = cfg.algorithms
                list_file = cfg.list_file
            except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
                resumable = False
        results.append(RunInfo(
            run_name=name,
            resumable=resumable,
            finished=os.path.isfile(summary_path),
            data_rows=data_rows,
            done_pairs=done_pairs,
            algorithms=algorithms,
            list_file=list_file,
        ))
    return results


def generate_list(
    map_types: List[str],
    maps_per_type: int,
    scenarios_per_map: int,
    min_cost: float,
    max_cost: float,
    output_name: str,
) -> Tuple[str, Dict[str, Any]]:
    """Sample scenarios and write tests/scenario_lists/<output_name>."""
    if maps_per_type < 1:
        raise ValueError("Maps per type must be >= 1.")
    if scenarios_per_map < 1:
        raise ValueError("Scenarios per map must be >= 1.")
    if min_cost > max_cost:
        raise ValueError("Min cost must be <= max cost.")
    if not map_types:
        raise ValueError("Pick at least one map type.")

    name = os.path.basename(output_name.strip())
    if not name:
        name = (
            f"gui_{'-'.join(map_types)}"
            f"_min{int(min_cost)}_max{int(max_cost)}.csv"
        )
    if not name.endswith(".csv"):
        name += ".csv"

    all_rows: List[Dict[str, str]] = []
    type_stats: Dict[str, Dict[str, int]] = {}
    for map_type in map_types:
        map_dir, scen_dir = discover_directories(map_type)
        if not map_dir or not scen_dir:
            raise ValueError(
                f"Could not find map/scenario directories for '{map_type}'."
            )
        rows, stats = sample_maps(
            map_type, map_dir, scen_dir,
            maps_per_type, scenarios_per_map, min_cost, max_cost,
        )
        if stats["found"] == 0:
            raise ValueError(f"No map files found for '{map_type}'.")
        if not rows:
            raise ValueError(
                f"No scenarios survived the cost band [{min_cost}, {max_cost}] "
                f"for '{map_type}'."
            )
        type_stats[map_type] = stats
        all_rows.extend(rows)

    if not all_rows:
        raise ValueError("No scenarios sampled. Widen the cost band or pick other types.")

    os.makedirs(SCENARIO_LISTS_ABS, exist_ok=True)
    out_path = os.path.join(SCENARIO_LISTS_ABS, name)
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDNAMES)
        writer.writeheader()
        writer.writerows(all_rows)

    rel = os.path.relpath(out_path, PROJECT_ROOT).replace("\\", "/")
    return rel, {"rows": len(all_rows), "per_type": type_stats, "path": rel}


def aggregate_raw_csv(path: str) -> List[Dict[str, Any]]:
    """Per-algorithm totals, status counts, mean time and sensing on SUCCESS."""
    if not os.path.isfile(path):
        return []
    by_algo: Dict[str, Dict[str, Any]] = {}
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            algo = row.get("algorithm") or "?"
            bucket = by_algo.setdefault(algo, {
                "algorithm": algo,
                "total": 0,
                "SUCCESS": 0,
                "TIMEOUT": 0,
                "SUBOPTIMAL_ERROR": 0,
                "ERROR": 0,
                "_times": [],
                "_sensing": [],
            })
            bucket["total"] += 1
            status = row.get("status") or "ERROR"
            if status not in ("SUCCESS", "TIMEOUT", "SUBOPTIMAL_ERROR", "ERROR"):
                status = "ERROR"
            bucket[status] += 1
            if status == "SUCCESS":
                try:
                    bucket["_times"].append(float(row.get("time") or 0))
                except ValueError:
                    pass
                try:
                    bucket["_sensing"].append(float(row.get("sensing") or 0))
                except ValueError:
                    pass

    results: List[Dict[str, Any]] = []
    for algo in sorted(by_algo):
        b = by_algo[algo]
        times = b.pop("_times")
        sensing = b.pop("_sensing")
        b["avg_time"] = round(sum(times) / len(times), 4) if times else 0.0
        b["avg_sensing"] = round(sum(sensing) / len(sensing), 1) if sensing else 0.0
        results.append(b)
    return results


class BenchmarkProcess:
    """Spawn, monitor, and stop a resumable.py subprocess."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._thread: Optional[threading.Thread] = None
        self._lines: Deque[str] = deque(maxlen=200)
        self._done = 0
        self._total = 0
        self._errors = 0
        self._running = False
        self._exit_code: Optional[int] = None
        self._finished_ok = False
        self._user_stopped = False
        self._saw_summary = False
        self._started_at = 0.0
        self._csv_done = 0
        self._command: List[str] = []
        self._interpreter = ""
        self._is_pypy = False
        self.config: Optional[BenchmarkConfig] = None

    def start(self, config: BenchmarkConfig, resume: bool = True) -> None:
        if self._running:
            raise RuntimeError("A benchmark is already running.")
        name = sanitize_run_name(config.run_name)
        config = BenchmarkConfig(
            list_file=config.list_file.replace("\\", "/"),
            algorithms=list(config.algorithms),
            cores=int(config.cores),
            timeout=int(config.timeout),
            max_cost=float(config.max_cost),
            run_name=name,
        )
        if not config.algorithms:
            raise ValueError("Pick at least one algorithm.")
        if config.cores < 1:
            raise ValueError("Cores must be >= 1.")
        if config.timeout < 1:
            raise ValueError("Timeout must be >= 1.")

        exe, is_pypy = find_benchmark_python()
        save_config(config)
        raw_csv = os.path.join(run_dir_for(name), RAW_NAME)
        _, csv_done = count_done_pairs(raw_csv)

        cmd = [
            exe, "-u", "core/benchmark/resumable.py",
            "--list-file", config.list_file,
            "--algorithms", ",".join(config.algorithms),
            "--cores", str(config.cores),
            "--timeout", str(config.timeout),
            "--max-cost", str(config.max_cost),
            "--run-name", name,
            "--resume",
        ]
        # Always pass --resume: we create the run folder first to store
        # launcher_config.json, and without --resume the runner would append a
        # timestamp to the folder name. A missing CSV is treated as a fresh log.

        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        kwargs: Dict[str, Any] = {
            "cwd": PROJECT_ROOT,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "bufsize": 1,
            "env": env,
        }
        if sys.platform == "win32":
            kwargs["creationflags"] = CREATE_NO_WINDOW

        proc = subprocess.Popen(cmd, **kwargs)
        with self._lock:
            self.config = config
            self._proc = proc
            self._done = 0
            self._total = 0
            self._errors = 0
            self._running = True
            self._exit_code = None
            self._finished_ok = False
            self._user_stopped = False
            self._saw_summary = False
            self._started_at = time.monotonic()
            self._csv_done = csv_done
            self._command = cmd
            self._interpreter = exe
            self._is_pypy = is_pypy
            self._lines.clear()
        thread = threading.Thread(target=self._reader, daemon=True)
        self._thread = thread
        thread.start()

    def _reader(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        try:
            for raw in iter(proc.stdout.readline, ""):
                line = raw.rstrip("\n")
                self._ingest(line)
        except Exception as exc:
            self._ingest(f"[launcher] reader error: {exc}")
        finally:
            code = proc.wait()
            with self._lock:
                self._running = False
                self._exit_code = code
                self._finished_ok = bool(self._saw_summary and code == 0 and not self._user_stopped)

    def _ingest(self, line: str) -> None:
        with self._lock:
            self._lines.append(line)
            queued = _RE_QUEUED.search(line)
            if queued:
                self._total = int(queued.group(1))
            progress = _RE_PROGRESS.search(line)
            if progress:
                self._done = int(progress.group(1))
                self._total = int(progress.group(2))
            found = _RE_FOUND.search(line)
            if found:
                self._csv_done = max(self._csv_done, int(found.group(1)))
            if _RE_SUMMARY.search(line):
                self._saw_summary = True
            if _RE_FAILED.search(line) or _RE_SUBOPTIMAL.search(line) or _RE_BARE_ERROR.search(line):
                self._errors += 1

    def snapshot(self) -> ProcessSnapshot:
        with self._lock:
            elapsed = (time.monotonic() - self._started_at) if self._started_at else 0.0
            return ProcessSnapshot(
                done=self._done,
                total=self._total,
                errors=self._errors,
                recent_lines=list(self._lines),
                running=self._running,
                exit_code=self._exit_code,
                finished_ok=self._finished_ok,
                user_stopped=self._user_stopped,
                csv_done=self._csv_done,
                elapsed=elapsed,
                command=list(self._command),
                interpreter=self._interpreter,
                is_pypy=self._is_pypy,
            )

    def stop(self) -> None:
        proc = self._proc
        if proc is None:
            return
        with self._lock:
            if not self._running and proc.poll() is not None:
                return
            self._user_stopped = True
        pid = proc.pid
        if pid and sys.platform == "win32":
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T", "/F"],
                    capture_output=True,
                    check=False,
                    creationflags=CREATE_NO_WINDOW,
                )
            except OSError:
                try:
                    proc.kill()
                except OSError:
                    pass
        else:
            try:
                proc.terminate()
            except OSError:
                pass
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
            except OSError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=5)
        with self._lock:
            self._running = False
            if self._exit_code is None:
                self._exit_code = proc.poll()
