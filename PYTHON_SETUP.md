# Python 3.11 & PyPy setup

This project targets **Python 3.11** (CPython) for development and GUI, and optional **PyPy 3.11** for faster headless benchmarks.

## Virtual environments (already created in repo root)

| Path | Interpreter | Use for |
|------|-------------|---------|
| `.venv` | CPython 3.11 | GUI (`main.py`), `FastRunner`, full `requirements.txt` |
| `.venv-pypy` | PyPy 7.3 / 3.11 | `benchmark.py`, `benchmark_resumable.py` only |

## Activate (PowerShell)

```powershell
# CPython (default)
.\.venv\Scripts\Activate.ps1

# PyPy (benchmarks)
.\.venv-pypy\Scripts\Activate.ps1
```

## Run benchmarks

From the **repository root** (with venv activated, or use the script paths below):

```powershell
# CPython
.\.venv\Scripts\python -m core.benchmark --help
.\.venv\Scripts\python -m core.benchmark_resumable --help

# PyPy (no pygame; install: pip install -r requirements-benchmark.txt)
.\.venv-pypy\Scripts\python -m core.benchmark --help
.\.venv-pypy\Scripts\python -m core.benchmark_resumable --help
```

Convenience scripts:

```powershell
.\scripts\run_benchmark.ps1 --help
.\scripts\run_benchmark_pypy.ps1 --help
```

## Reinstall / fresh machine

1. Install [Python 3.11](https://www.python.org/downloads/) and [PyPy 3.11](https://pypy.org/download.html) (or `winget install Python.Python.3.11` and `winget install PyPy.PyPy.3.11`).
2. From repo root:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt

pypy3 -m venv .venv-pypy
.\.venv-pypy\Scripts\pip install -r requirements-benchmark.txt
```

## IDE (PyCharm / Cursor)

Point the project SDK to `.venv\Scripts\python.exe` (CPython 3.11).

PyPy is only needed when you explicitly run benchmark scripts via `.venv-pypy`.

## Notes

- PyPy workers use multiprocessing (`pebble`); first run may be slower while the JIT warms up.
- Compare **sensing counts** between CPython and PyPy — they should match; wall time may differ.
- Python 3.13 is no longer the project target; code is compatible with 3.11+.
