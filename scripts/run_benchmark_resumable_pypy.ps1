# Run core/benchmark/resumable.py with PyPy for final-project scenario benchmarks.
# Usage: .\scripts\run_benchmark_resumable_pypy.ps1 <AlgorithmName> [--cores N] [--timeout SEC] [--resume] ...
# --resume skips completed rows but retries TIMEOUT scenarios.
$ErrorActionPreference = "Stop"

if ($args.Count -lt 1 -or [string]::IsNullOrWhiteSpace($args[0])) {
    Write-Host "Usage: .\scripts\run_benchmark_resumable_pypy.ps1 <AlgorithmName> [benchmark flags...]"
    Write-Host ""
    Write-Host "  AlgorithmName   Registry key (e.g. MxbaMG, MG_MultiEvalLE)"
    Write-Host "  Extra flags     Passed to core/benchmark/resumable.py (--cores, --timeout, --resume, ...)"
    Write-Host "  --resume        Skip completed CSV rows; retry TIMEOUT scenarios"
    Write-Host ""
    Write-Host "Output:"
    Write-Host "  LE algorithms     tests\on_record\final_project_scenerios\LE\<AlgorithmName>"
    Write-Host "  Non-LE algorithms tests\on_record\final_project_scenerios\none_LE\<AlgorithmName>"
    exit 1
}

$AlgorithmName = $args[0]
$ExtraArgs = @()
if ($args.Count -gt 1) {
    $ExtraArgs = $args[1..($args.Count - 1)]
}

# Route LE variants (name ends with uppercase "LE") to the LE output folder.
if ($AlgorithmName.EndsWith("LE")) {
    $Category = "LE"
} else {
    $Category = "none_LE"
}

$ListFile = "tests/scenario_lists/final_project_scenarios.csv"
$RunName = "../on_record/final_project_scenerios/$Category/$AlgorithmName"

$Root = Split-Path -Parent $PSScriptRoot
$Pypy = Join-Path $Root ".venv-pypy\Scripts\pypy.exe"
if (-not (Test-Path $Pypy)) {
    $Pypy = Join-Path $Root ".venv-pypy\Scripts\python.exe"
}
if (-not (Test-Path $Pypy)) {
    Write-Error "Missing .venv-pypy. See the Setup section in README.md"
}

Set-Location $Root
& $Pypy core/benchmark/resumable.py `
    --list-file $ListFile `
    --algorithms $AlgorithmName `
    --run-name $RunName `
    @ExtraArgs
exit $LASTEXITCODE
