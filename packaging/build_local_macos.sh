#!/usr/bin/env bash
# Local macOS acceptance build (no hosted runner). Run from the repository root on a Mac with
# Python 3.12 (python.org or Homebrew):  bash packaging/build_local_macos.sh
# Produces installers/PulseLightingPro-macOS-local.dmg (ad-hoc signed, this Mac's architecture),
# runs the packaged smoke test and writes installers/interface-timing-macos.json measured on the
# packaged app. Nothing is sent to any DMX interface.
set -euo pipefail
python=${PYTHON:-python3.12}
"$python" -m venv .build-venv
. .build-venv/bin/activate
python -m pip install --quiet pyinstaller pyserial cryptography 'websockets>=15,<18' mido python-rtmidi
rm -rf build dist staging
revision=$(git rev-parse HEAD 2>/dev/null || head -1 REVISION)
case "$revision" in *Format*|"") echo "Source revision unknown: use git clone or GitHub Download ZIP"; exit 1;; esac
branch=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo service/phase4-candidate)
python build_info.py write "$revision" "$branch" "local macOS $(hostname)"
python -m PyInstaller --noconfirm --windowed --name PulseLightingPro --osx-bundle-identifier com.sunny4lab.pulselightingpro \
  --add-data reference_artwork:reference_artwork --add-data fonts:fonts --add-data build_info.json:. --hidden-import serial --hidden-import mido.backends.rtmidi enterprise_console.py
plist=dist/PulseLightingPro.app/Contents/Info.plist
/usr/libexec/PlistBuddy -c "Add :NSLocalNetworkUsageDescription string 'Pulse Lighting Pro sends Art-Net and sACN lighting data to DMX nodes on your local network.'" "$plist" || true
# App Nap would throttle DMX timing when the window is covered during a service.
/usr/libexec/PlistBuddy -c "Add :NSAppSleepDisabled bool true" "$plist" || /usr/libexec/PlistBuddy -c "Set :NSAppSleepDisabled true" "$plist"
codesign --force --deep --sign - dist/PulseLightingPro.app
mkdir -p installers staging
ditto dist/PulseLightingPro.app staging/PulseLightingPro.app
ln -s /Applications staging/Applications
if [ -f installers/PulseLightingPro-macOS-local.dmg ]; then       # never lose the installer to roll back to
  mkdir -p installers/previous
  mv installers/PulseLightingPro-macOS-local.dmg \
    "installers/previous/PulseLightingPro-macOS-$(date -r installers/PulseLightingPro-macOS-local.dmg +%Y%m%d-%H%M%S).dmg"
fi
hdiutil create -volname "Pulse Lighting Pro" -srcfolder staging -format UDZO installers/PulseLightingPro-macOS-local.dmg
app=dist/PulseLightingPro.app/Contents/MacOS/PulseLightingPro
settings=$(mktemp -d)
# The self-tests open the Hardware page: no automatic RDM discovery on an interface that is plugged in.
mkdir -p "$settings/PulseLightingPro"
echo '{"auto_rdm_discovery": false}' > "$settings/PulseLightingPro/preferences.json"
XDG_CONFIG_HOME="$settings" "$app" --smoke-test
XDG_CONFIG_HOME="$settings" "$app" --measure-interface installers/interface-timing-macos.json
shasum -a 256 installers/PulseLightingPro-macOS-local.dmg | tee installers/SHA256SUMS-macos-local.txt
echo "Built installers/PulseLightingPro-macOS-local.dmg from ${revision:0:7}; timing in installers/interface-timing-macos.json"
# DMX timing on this Mac (simulated show, mock USB and loopback only: nothing is sent to the rig),
# quiet and under concurrent operator load. A stalled size prints where it stopped (after 120 s)
# into installers/benchmark-macos.log; the installer above is already complete either way.
PULSE_BENCH_STALL_SECONDS=120 python benchmark_console.py --concurrent --seconds 15 \
  --json installers/benchmark-macos.json > installers/benchmark-macos.log 2>&1 \
  && echo "Timing benchmark written to installers/benchmark-macos.json" \
  || echo "Timing benchmark did not finish: see installers/benchmark-macos.log (send it to Claude)"
