#!/usr/bin/env bash
set -euo pipefail
build=$(mktemp -d)
trap 'rm -rf -- "$build"' EXIT
install -d "$build/DEBIAN" "$build/opt/pulse-lighting-pro" "$build/usr/bin" "$build/usr/share/applications" installers
cp -a dist/PulseLightingPro/. "$build/opt/pulse-lighting-pro/"
ln -s /opt/pulse-lighting-pro/PulseLightingPro "$build/usr/bin/pulse-lighting-pro"
cat > "$build/DEBIAN/control" <<'CONTROL'
Package: pulse-lighting-pro
Version: 0.1.0
Section: sound
Priority: optional
Architecture: amd64
Maintainer: Pulse Lighting Pro Project
Depends: libx11-6, libxext6, libxft2, libxrender1, libxss1, libfontconfig1, libfreetype6, libportaudio2, libasound2t64 | libasound2
Description: Pulse Lighting Pro stage lighting control prototype
 Offline lighting programmer and 2D stage preview.
CONTROL
cat > "$build/usr/share/applications/pulse-lighting-pro.desktop" <<'ENTRY'
[Desktop Entry]
Type=Application
Name=Pulse Lighting Pro
Exec=pulse-lighting-pro
Categories=AudioVideo;
Terminal=false
ENTRY
dpkg-deb --root-owner-group --build "$build" installers/PulseLightingPro-Ubuntu-x64.deb
