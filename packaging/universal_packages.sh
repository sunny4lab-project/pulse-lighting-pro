#!/usr/bin/env bash
# Makes every compiled package of the active arm64 .build-venv run on Intel Macs too: installs the same versions for
# x86_64 beside it and joins each pair of libraries with lipo. Needs a universal Python (python.org) and Rosetta.
set -euo pipefail
python=$1; site=$(python -c "import site; print(site.getsitepackages()[0])")
other=$(mktemp -d)
arch -x86_64 "$python" -m venv "$other/venv"
# Both halves need one version. Intel decides: some packages (cryptography) no longer publish their newest for Intel Macs.
arch -x86_64 "$other/venv/bin/python" -m pip install --quiet --only-binary=:all: pyinstaller pyserial cryptography \
  'websockets>=15,<18' mido python-rtmidi
arch -x86_64 "$other/venv/bin/python" -m pip freeze | tee "$other/versions.txt"
python -m pip install --quiet --only-binary=:all: -r "$other/versions.txt"
intel=$(arch -x86_64 "$other/venv/bin/python" -c "import site; print(site.getsitepackages()[0])")
find "$site" \( -name '*.so' -o -name '*.dylib' \) -print0 | while IFS= read -r -d '' library; do
  archs=$(lipo -archs "$library")
  case "$archs" in *x86_64*arm64*|*arm64*x86_64*) continue;; esac
  partner="$intel/${library#"$site"/}"
  [ -f "$partner" ] || { echo "No Intel version of $library" >&2; exit 1; }
  lipo -create "$library" -output "$library.joined" "$partner"
  mv "$library.joined" "$library"
  echo "joined ${library#"$site"/}: $(lipo -archs "$library")"
done
rm -rf "$other"
