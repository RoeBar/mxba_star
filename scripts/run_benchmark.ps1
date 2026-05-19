# Run core.benchmark with CPython 3.11 (.venv)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    Write-Error "Missing .venv. See PYTHON_SETUP.md"
}
Set-Location $Root
& $Python -m core.benchmark @args
