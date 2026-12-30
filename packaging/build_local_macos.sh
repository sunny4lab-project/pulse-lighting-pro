#!/usr/bin/env bash
# Local macOS acceptance build (no hosted runner). Run from the repository root on a Mac with
# Python 3.12 (python.org or Homebrew):  bash packaging/build_local_macos.sh
# Produces installers/PulseLightingPro-macOS-local.dmg (ad-hoc signed, this Mac's architecture),
# runs the packaged smoke test and writes installers/interface-timing-macos.json measured on the
# packaged app. Nothing is sent to any DMX interface.
#
# PREVIEW=1 makes a separate "Pulse Lighting Pro Preview" app instead: its own name, bundle identifier and settings
# folder, so it installs beside the console and leaves it alone. GUARD=<command> runs the self-tests through it.
# STUDIO=1 makes the Phase 6 trial app "Pulse Stage Studio" the same way, with the picture engine and the AI connections.
# ENGINE=1 makes the Phase 8 trial app "Pulse Lighting Pro Trial 10" the same way, with the 3D stage for large rigs and Stage Studio.
# UNIVERSAL=1 builds one app for Apple Silicon and Intel. DMG=<file name> names the installer; QUICK=1 skips the timing test.
set -euo pipefail
name=PulseLightingPro; identifier=com.sunny4lab.pulselightingpro; volume="Pulse Lighting Pro"; extra=()
dmg=installers/PulseLightingPro-macOS-local.dmg
if [ -n "${PREVIEW:-}" ]; then
  name="Pulse Lighting Pro Preview"; identifier=com.sunny4lab.pulselightingpro.preview; volume=$name
  extra=(--runtime-hook packaging/preview_settings.py)
  dmg=installers/PulseLightingPro-macOS-PREVIEW.dmg
fi
if [ -n "${ENGINE:-}" ]; then STUDIO=1; fi
if [ -n "${STUDIO:-}" ]; then
  name="Pulse Stage Studio"; identifier=com.sunny4lab.pulselightingpro.studio; volume=$name; hook=packaging/preview_settings.py
  dmg=installers/PulseStageStudio-macOS-TRIAL.dmg
  if [ -n "${ENGINE:-}" ]; then
    name="Pulse Lighting Pro Trial 10"; identifier=com.sunny4lab.pulselightingpro.trial10; volume=$name; hook=packaging/trial_settings.py
    dmg=installers/PulseLightingPro-Trial10-macOS.dmg
  fi
  extra=(--runtime-hook "$hook" --hidden-import studio_worker --hidden-import stage_render
         --hidden-import fixture_finder --hidden-import studio_ai --hidden-import Vision
         --hidden-import stage_gpu --hidden-import photo_lens --hidden-import reference_review --hidden-import ai_answers --hidden-import moderngl --hidden-import pypdf --collect-submodules glcontext --hidden-import sounddevice)
fi
if [ -n "${UNIVERSAL:-}" ]; then extra+=(--target-architecture universal2); fi
if [ -n "${DMG:-}" ]; then dmg="installers/$DMG"; fi
python=${PYTHON:-python3.12}
"$python" qualification.py free || { echo "Not built: a build would disturb that run"; exit 75; }
"$python" -m venv .build-venv
. .build-venv/bin/activate
python -m pip install --quiet pyinstaller pyserial cryptography 'websockets>=15,<18' mido python-rtmidi
if [ -n "${STUDIO:-}" ]; then python -m pip install --quiet --only-binary=:all: numpy pillow moderngl anthropic pypdf pyobjc-framework-Vision sounddevice; fi
if [ -n "${UNIVERSAL:-}" ]; then bash packaging/universal_packages.sh "$python"; fi
rm -rf build dist staging
revision=$(git rev-parse HEAD 2>/dev/null || head -1 REVISION)
case "$revision" in *Format*|"") echo "Source revision unknown: use git clone or GitHub Download ZIP"; exit 1;; esac
branch=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo service/phase4-candidate)
python build_info.py write "$revision" "$branch" "local macOS $(hostname)"
python -m PyInstaller --noconfirm --windowed --name "$name" --osx-bundle-identifier "$identifier" ${extra[@]+"${extra[@]}"} \
  --add-data reference_artwork:reference_artwork --add-data fonts:fonts --add-data build_info.json:. --hidden-import serial --hidden-import mido.backends.rtmidi enterprise_console.py
plist="dist/$name.app/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Add :NSMicrophoneUsageDescription string 'Pulse Lighting Pro listens for tempo and beat so that lights can follow the music. Nothing is recorded.'" "$plist" || true
/usr/libexec/PlistBuddy -c "Add :NSLocalNetworkUsageDescription string 'Pulse Lighting Pro sends Art-Net and sACN lighting data to DMX nodes on your local network.'" "$plist" || true
# App Nap would throttle DMX timing when the window is covered during a service.
/usr/libexec/PlistBuddy -c "Add :NSAppSleepDisabled bool true" "$plist" || /usr/libexec/PlistBuddy -c "Set :NSAppSleepDisabled true" "$plist"
codesign --force --deep --sign - "dist/$name.app"
mkdir -p installers staging
ditto "dist/$name.app" "staging/$name.app"
ln -s /Applications staging/Applications
if [ -f "$dmg" ]; then       # never lose the installer to roll back to
  mkdir -p installers/previous
  mv "$dmg" "installers/previous/$(basename "$dmg" .dmg | sed 's/-local$//')-$(date -r "$dmg" +%Y%m%d-%H%M%S).dmg"
fi
hdiutil create -volname "$volume" -srcfolder staging -format UDZO "$dmg"
app="dist/$name.app/Contents/MacOS/$name"
settings=$(mktemp -d)
# The self-tests open the Hardware page: no automatic RDM discovery on an interface that is plugged in.
mkdir -p "$settings/PulseLightingPro"
echo '{"auto_rdm_discovery": false}' > "$settings/PulseLightingPro/preferences.json"
XDG_CONFIG_HOME="$settings" ${GUARD:-} "$app" --smoke-test
if [ -n "${STUDIO:-}" ]; then XDG_CONFIG_HOME="$settings" ${GUARD:-} "$app" --studio-check; fi
XDG_CONFIG_HOME="$settings" ${GUARD:-} "$app" --measure-interface installers/interface-timing-macos.json
shasum -a 256 "$dmg" | tee installers/SHA256SUMS-macos-local.txt
echo "Built $dmg from ${revision:0:7}; timing in installers/interface-timing-macos.json"
if [ -n "${UNIVERSAL:-}" ]; then            # the Intel half, through Rosetta
  XDG_CONFIG_HOME="$settings" ${GUARD:-} arch -x86_64 "$app" --smoke-test && echo "Intel start-up test passed"
  find "dist/$name.app" \( -name '*.so' -o -name '*.dylib' -o -path '*/MacOS/*' \) -type f -exec lipo -archs {} \; | sort | uniq -c
fi
if [ -n "${QUICK:-}" ]; then exit 0; fi
# DMX timing on this Mac (simulated show, mock USB and loopback only: nothing is sent to the rig),
# quiet and under concurrent operator load. A stalled size prints where it stopped (after 120 s)
# into installers/benchmark-macos.log; the installer above is already complete either way.
PULSE_BENCH_STALL_SECONDS=120 ${GUARD:-} python benchmark_console.py --concurrent --seconds 15 \
  --json installers/benchmark-macos.json > installers/benchmark-macos.log 2>&1 \
  && echo "Timing benchmark written to installers/benchmark-macos.json" \
  || echo "Timing benchmark did not finish: see installers/benchmark-macos.log (send it to Claude)"
