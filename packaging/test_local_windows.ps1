# Native Windows tests, after build_local_windows.ps1 (it uses its .build-venv). Simulated and loopback only.
# Each test file runs in its own process with a throwaway settings folder, so the operator's settings are not read.
# Unplug USB DMX interfaces first: with one attached, the Hardware page can send RDM discovery queries.
$ErrorActionPreference = 'Continue'
$python = (Resolve-Path '.build-venv\Scripts\python.exe').Path
$out = New-Item -ItemType Directory -Force 'installers\windows-tests'
$saved = $env:LOCALAPPDATA
$env:PYTHONUTF8 = '1'
$results = @()
function Invoke-Check([string]$name, [string[]]$arguments) {
  $env:LOCALAPPDATA = Join-Path $env:TEMP ('pulse-test-' + [guid]::NewGuid())
  New-Item -ItemType Directory -Force $env:LOCALAPPDATA | Out-Null
  $log = Join-Path $out "$name.txt"
  $process = Start-Process -FilePath $python -ArgumentList $arguments -NoNewWindow -PassThru `
    -RedirectStandardOutput $log -RedirectStandardError "$log.err"
  $null = $process.Handle                      # keeps ExitCode readable after the process ends
  if (-not $process.WaitForExit(1200000)) { $process.Kill(); $code = 'TIMEOUT' } else { $code = $process.ExitCode }
  $script:results += "$name exit $code"
  Write-Host "$name exit $code"
}
Get-ChildItem test_*.py | ForEach-Object { Invoke-Check $_.BaseName @('-m', 'unittest', $_.BaseName) }
foreach ($check in 'verify_workspaces', 'verify_priority_controls', 'verify_reference_dashboard', 'verify_integrations',
                   'verify_offline_acceptance', 'verify_rdm_rig', 'verify_show_restart', 'verify_virtual_church',
                   'verify_saturday_preview', 'verify_preview_websocket') { Invoke-Check $check @("$check.py") }
Invoke-Check 'verify_small_screens' @('verify_small_screens.py')
Invoke-Check 'verify_layout_settles_quick' @('verify_layout_settles.py', '--quick')
Invoke-Check 'rehearsal_10min' @('verify_service_rehearsal.py', '--minutes', '10', '--fixtures', '32', '--json',
                                  'installers\windows-tests\rehearsal_10min.json')
$env:LOCALAPPDATA = $saved
$results | Set-Content (Join-Path $out 'SUMMARY.txt')
Write-Host "Failed: $(($results | Where-Object { $_ -notmatch 'exit 0$' }).Count) of $($results.Count). See installers\windows-tests\SUMMARY.txt"
