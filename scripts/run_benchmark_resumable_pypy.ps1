# Run core.benchmark_resumable with PyPy 3.11 (.venv-pypy)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv-pypy\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    Write-Error "Missing .venv-pypy. See PYTHON_SETUP.md"
}
Set-Location $Root
& $Python -m core.benchmark_resumable @args
