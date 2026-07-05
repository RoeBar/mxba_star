# Re-run TIMEOUT scenarios from benchmark_raw.csv with a longer timeout (PyPy).
# Usage: .\scripts\retry_timeout_scenarios_pypy.ps1 --results ... --scenarios ... --algorithm ...
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Pypy = Join-Path $Root ".venv-pypy\Scripts\pypy.exe"
if (-not (Test-Path $Pypy)) {
    $Pypy = Join-Path $Root ".venv-pypy\Scripts\python.exe"
}
if (-not (Test-Path $Pypy)) {
    Write-Error "Missing .venv-pypy. See PYTHON_SETUP.md"
}

Set-Location $Root
& $Pypy scripts/retry_timeout_scenarios.py @args
exit $LASTEXITCODE
