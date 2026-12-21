# Local Windows acceptance build (no hosted runner). Run from the repository root in PowerShell on a
# Windows PC with Python 3.12 and (optionally) Inno Setup 6:
#   powershell -ExecutionPolicy Bypass -File packaging\build_local_windows.ps1
# Produces dist\PulseLightingPro (portable) and, with Inno Setup, installers\PulseLightingPro-Windows-x64.exe;
# runs the packaged smoke test and writes installers\interface-timing-windows.json measured on the
# packaged app. Nothing is sent to any DMX interface.
$ErrorActionPreference = 'Stop'
py -3.12 -m venv .build-venv
& .build-venv\Scripts\Activate.ps1
python -m pip install --quiet pyinstaller pyserial 'websockets>=15,<18' moderngl numpy sounddevice mido python-rtmidi pillow PyAudioWPatch cryptography
Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue
# The exact source revision: from git, or (a GitHub "Download ZIP") from the REVISION file GitHub fills in.
$revision = $null; $branch = 'service/phase4-candidate'
try { $revision = (git rev-parse HEAD 2>$null); $branch = (git rev-parse --abbrev-ref HEAD 2>$null) } catch { }
if (-not $revision) { $revision = (Get-Content REVISION -TotalCount 1).Trim() }
if (-not $revision -or $revision -like '*Format*') { throw 'Source revision unknown: use git clone or GitHub Download ZIP' }
python build_info.py write $revision $branch "local Windows $env:COMPUTERNAME"
python -m PyInstaller --noconfirm --windowed --name PulseLightingPro --add-data reference_artwork:reference_artwork `
  --add-data fonts:fonts --add-data build_info.json:. --hidden-import serial --hidden-import mido.backends.rtmidi --hidden-import PIL._tkinter_finder `
  --collect-submodules glcontext --hidden-import moderngl enterprise_console.py
New-Item -ItemType Directory -Force installers | Out-Null
$compiler = Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe'
if (Test-Path -LiteralPath $compiler) { & $compiler 'packaging\windows.iss' } else { Write-Host 'Inno Setup 6 not found: portable build only' }
$settings = Join-Path $env:TEMP ('pulse-acceptance-' + [guid]::NewGuid())
$env:LOCALAPPDATA_SAVED = $env:LOCALAPPDATA
$env:LOCALAPPDATA = $settings
$exe = (Resolve-Path 'dist\PulseLightingPro\PulseLightingPro.exe').Path
$smoke = Start-Process -FilePath $exe -ArgumentList '--smoke-test' -PassThru -Wait
if ($smoke.ExitCode) { throw "Smoke test failed: $($smoke.ExitCode)" }
$measure = Start-Process -FilePath $exe -ArgumentList '--measure-interface', (Join-Path $PWD 'installers\interface-timing-windows.json') -PassThru -Wait
$env:LOCALAPPDATA = $env:LOCALAPPDATA_SAVED
if ($measure.ExitCode) { throw "Measurement failed: $($measure.ExitCode)" }
# Portable build as one zip, then checksums of everything delivered.
Compress-Archive -Path 'dist\PulseLightingPro' -DestinationPath 'installers\PulseLightingPro-Windows-x64-portable.zip' -Force
Get-ChildItem installers -File -Include *.exe,*.zip -Recurse | Get-FileHash -Algorithm SHA256 |
  ForEach-Object { "$($_.Hash.ToLower())  $(Split-Path $_.Path -Leaf)" } | Tee-Object installers\SHA256SUMS-windows-local.txt
Write-Host "Built from $revision. Timing written to installers\interface-timing-windows.json"
# DMX timing on this PC (simulated show, mock USB and loopback only), quiet and under concurrent load.
# A stalled size prints where it stopped into installers\benchmark-windows.log; the build is complete either way.
$env:PULSE_BENCH_STALL_SECONDS = '120'
python benchmark_console.py --concurrent --seconds 15 --json installers\benchmark-windows.json *> installers\benchmark-windows.log
if ($LASTEXITCODE) { Write-Host 'Timing benchmark did not finish: send installers\benchmark-windows.log to Claude' }
else { Write-Host 'Timing benchmark written to installers\benchmark-windows.json' }
