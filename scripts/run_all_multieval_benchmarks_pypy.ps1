# Run final-project benchmarks sequentially for all MultiEval algorithms (PyPy).
# Scenario list: tests/scenario_lists/no_reopen_test.csv
# Usage:
#   .\scripts\run_all_multieval_benchmarks_pypy.ps1
#   .\scripts\run_all_multieval_benchmarks_pypy.ps1 --resume
#   .\scripts\run_all_multieval_benchmarks_pypy.ps1 --cores 4 --timeout 6000
#
# Extra flags are passed to each run_benchmark_resumable_pypy.ps1 invocation.
# Default: --cores 6 --timeout 4000
$ErrorActionPreference = "Stop"

$Algorithms = @(
"MxbaeStar_MultiEval",
"MxbaeStar_MultiEvalLE",
"MG_MultiEval",
"MG_MultiEvalLE",
"DIG_MultiEval",
"DIG_MultiEvalLE",
"TD_MultiEval",
"TD_MultiEvalLE"
)

$ListFile = "tests/scenario_lists/no_reopen_test.csv"

$DefaultArgs = @("--list-file", $ListFile, "--cores", "6", "--timeout", "150")
if ($args.Count -gt 0) {
    $ExtraArgs = @("--list-file", $ListFile) + $args
} else {
    $ExtraArgs = $DefaultArgs
}

$RunnerScript = Join-Path $PSScriptRoot "run_benchmark_resumable_pypy.ps1"
if (-not (Test-Path $RunnerScript)) {
    Write-Error "Missing runner script: $RunnerScript"
}

$Total = $Algorithms.Count
$Index = 0

Write-Host "============================================================"
Write-Host " MultiEval batch benchmark (sequential, $Total algorithms)"
Write-Host " Scenario list: $ListFile"
Write-Host " Flags: $($ExtraArgs -join ' ')"
Write-Host "============================================================"
Write-Host ""

foreach ($Algo in $Algorithms) {
    $Index++
    Write-Host "------------------------------------------------------------"
    Write-Host " [$Index/$Total] Starting $Algo"
    Write-Host "------------------------------------------------------------"

    & $RunnerScript $Algo @ExtraArgs
    $ExitCode = $LASTEXITCODE

    if ($ExitCode -ne 0) {
        Write-Host ""
        Write-Host "FAILED: $Algo exited with code $ExitCode"
        Write-Host "Batch stopped. Completed $Index of $Total."
        exit $ExitCode
    }

    Write-Host ""
    Write-Host " [$Index/$Total] Finished $Algo"
    Write-Host ""
}

Write-Host "============================================================"
Write-Host " All $Total MultiEval benchmarks completed successfully."
Write-Host "============================================================"
exit 0
