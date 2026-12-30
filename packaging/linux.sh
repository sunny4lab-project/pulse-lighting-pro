#!/usr/bin/env bash
set -euo pipefail
# TRIAL=1 makes the Phase 7 trial: a package, a folder and a command of its own, so it installs beside the console.
package=pulse-lighting-pro; title="Pulse Lighting Pro"; file=PulseLightingPro-Ubuntu-x64.deb
if [ -n "${TRIAL:-}" ]; then package=pulse-lighting-pro-trial10; title="Pulse Lighting Pro Trial 10"; file=PulseLightingPro-Trial10-Ubuntu-x64.deb; fi
build=$(mktemp -d)
trap 'rm -rf -- "$build"' EXIT
install -d "$build/DEBIAN" "$build/opt/$package" "$build/usr/bin" "$build/usr/share/applications" installers
cp -a dist/PulseLightingPro/. "$build/opt/$package/"
ln -s "/opt/$package/PulseLightingPro" "$build/usr/bin/$package"
cat > "$build/DEBIAN/control" <<CONTROL
Package: $package
Version: 0.1.0
Section: sound
Priority: optional
Architecture: amd64
Maintainer: Pulse Lighting Pro Project
Depends: libx11-6, libxext6, libxft2, libxrender1, libxss1, libfontconfig1, libfreetype6, libportaudio2, libasound2t64 | libasound2
Description: Pulse Lighting Pro stage lighting control prototype
 Offline lighting programmer and 2D stage preview.
CONTROL
cat > "$build/usr/share/applications/$package.desktop" <<ENTRY
[Desktop Entry]
Type=Application
Name=$title
Exec=$package
Categories=AudioVideo;
Terminal=false
ENTRY
dpkg-deb --root-owner-group --build "$build" "installers/$file"
