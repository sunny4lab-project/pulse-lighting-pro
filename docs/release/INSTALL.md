# Installing Pulse Lighting Pro 0.1.0 RC1

Release-candidate packages are built by GitHub Actions and attached to the workflow run as artifacts (sign in to GitHub, open the run, scroll to **Artifacts**). They are not published releases.

| Package | Workflow / artifact | File |
|---|---|---|
| Windows 10/11 x64 installer | Pulse Lighting build → `PulseLightingPro-installer-windows-latest` | `PulseLightingPro-Windows-x64.exe` + `SHA256SUMS.txt` (the same artifact holds `PulseLightingPro-Commissioning-Windows-x64.exe`, the separate engineering edition for signed commissioning; operators use the standard installer) |
| macOS universal (Apple Silicon + Intel) | macOS distribution → `PulseLightingPro-macOS-universal-DMG` | `PulseLightingPro.dmg` + `SHA256SUMS.txt` |
| Ubuntu 22.04/24.04 x64 | Pulse Lighting build → `PulseLightingPro-installer-ubuntu-latest` | `PulseLightingPro-Ubuntu-x64.deb` + `SHA256SUMS.txt` |

## Verify the checksum first

- Windows (PowerShell): `Get-FileHash .\PulseLightingPro-Windows-x64.exe -Algorithm SHA256`
- macOS: `shasum -a 256 PulseLightingPro.dmg`
- Ubuntu: `sha256sum PulseLightingPro-Ubuntu-x64.deb`

Compare with the line in the `SHA256SUMS.txt` from the same artifact.

## Windows

1. Run `PulseLightingPro-Windows-x64.exe`. The build is not code-signed, so SmartScreen may say "Windows protected your PC": choose **More info → Run anyway**.
2. It installs per user to `%LOCALAPPDATA%\Programs\Pulse Lighting Pro` and adds a Start menu entry.
3. USB DMX interfaces with FTDI chips use the FTDI VCP driver, which Windows Update normally installs automatically.

## macOS

1. Open `PulseLightingPro.dmg` and drag **PulseLightingPro** to **Applications**.
2. Unsigned builds: the first time, right-click the app → **Open** → **Open** (or System Settings → Privacy & Security → **Open Anyway**).
3. When you first use Art-Net or sACN, macOS asks to allow **PulseLightingPro** to find devices on local networks, giving the reason "Pulse Lighting Pro sends Art-Net and sACN lighting data to DMX nodes on your local network." Allow it to send network DMX. A prompt naming "Python" appears only in the CI test harness, not when launched from Finder.
4. The universal build runs natively on Apple Silicon and Intel and uses the vector 3D renderer.

## Ubuntu

```
sudo apt install ./PulseLightingPro-Ubuntu-x64.deb
sudo usermod -aG dialout $USER   # serial access for USB DMX; sign out and back in
pulse-lighting-pro
```

## First hardware setup

Open **Hardware**: plug in the interface, check it is identified, assign it to a universe (or discover / add an Art-Net or sACN node), then configure and arm from **Installation Output**. No configuration file needs to be prepared. Hardware actions need a Lighting Engineer or Administrator account (Hardware → Local operator accounts).

## Where settings are kept

| OS | Folder |
|---|---|
| Windows | `%LOCALAPPDATA%\PulseLightingPro\` |
| macOS / Ubuntu | `~/.config/PulseLightingPro/` (or `$XDG_CONFIG_HOME/PulseLightingPro/`) |

Files: `preferences.json`, `installation.json` (reviewed Installation Output configuration), `usb-dmx.json` (Hardware Manager assignments). Shows are saved wherever you choose.
