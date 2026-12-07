# Sunday quick start · December 6, 2026

**Use Pulse for disarmed rehearsal. Use the approved house controller for the live rig.** The Pulse candidate can be tested on a separate, isolated single-channel dimmer or DMX analyzer. Production moving-head output, network DMX and physical RDM stay disabled.

## Install and rehearse

1. Download the package for your computer from the [Sunday release candidate](SUNDAY_RELEASE_CANDIDATE.md). Extract the download and verify the file against its `SHA256SUMS.txt`. On Windows use `Get-FileHash .\PulseLightingPro-Windows-x64.exe -Algorithm SHA256`. For portable Windows verify `PulseLightingPro\PulseLightingPro.exe` and keep the support folder. On macOS use `shasum -a 256 PulseLightingPro.dmg`. On Ubuntu use `sha256sum -c SHA256SUMS.txt`.
2. On Windows run the installer and open Pulse from Start. For the portable build, extract the entire folder before opening the executable. Keep its bundled support files beside it. On macOS mount the DMG and copy Pulse to Applications. On Ubuntu run `sudo apt install ./PulseLightingPro-Ubuntu-x64.deb`. Follow the church's policy for unsigned preview packages.
3. Open **Show → Open virtual church demo**. Check that the dashboard says **DISARMED**. Preview the fixture groups, master, scene buttons, and GO and STOP. Use blackout to darken the preview. At smaller window sizes those controls are in the compact bar.
4. For rehearsal, keep a dated working copy of your show and use [backup and recovery instructions](SUNDAY_VOLUNTEER_GUIDE.md). To recover, use **Show Manager → Recover an autosave**, confirm the show and start in blackout.

## Adapter and fixture setup

1. The technician connects USB to the adapter while its DMX side is isolated. In **Fixture Intelligence → Scan USB interfaces**, compare the OS-reported device with the exact case model and serial. Unplug and replug to check which device disappears and returns. Keep RDM optional.
2. Use the documented fixture personality in [Fixture setup](../FIXTURE_CONFIGURATION_GUIDE.md). Set the start address on the fixture or approved service controller, check footprint and address conflicts, then assign groups. **Automatic Fixture Discovery** is a simulation in this build. Use the documented chart workflow for actual patch preparation.
3. Verify blackout. The technician can test one documented single-channel dimmer or analyzer using the existing bench. Connect in blackout and explicitly confirm the isolated test levels. Use the separate approved controller to accept a moving head. Test fixture groups and run the complete cue order before a service. [Hardware acceptance checklist](SUNDAY_RELEASE_CANDIDATE.md#physical-acceptance)
4. The technician explicitly arms live output on the approved house controller after supervised acceptance. Save the final patch and the approved controller's show as separate dated backups.

## Emergency blackout

Press **BLACKOUT** on the dashboard or compact bar. **STOP** halts cue playback. For an unexpected physical response use the operator's independent blackout or physical disconnect on the active rig. If USB is lost, the fixture's own signal-loss behavior determines what happens next. Reconnect in blackout and require a fresh explicit authorization before any output.
