# Saturday troubleshooting

| Symptom | What to check |
| --- | --- |
| The app looks dark | Confirm the expected show is loaded, physical status reads DISARMED and preview blackout is active. In rehearsal, use Restore preview and raise the grand master. |
| GO recalls the wrong scene | Check the cue stack, current executor bank and slot. In Easy Mode, choose a named cue and use Recall selected cue. |
| The fixture batch will not fit | Check the fixture footprint, available address ranges and first universe. Use the documented channel personality. The allocator does not split a fixture across universes. |
| An unidentified head has no matching profile | Record the manufacturer's chart, firmware and personality. Leave the fixture unpatched until the offsets are verified. |
| Demo USB connection is refused | Expected. Demo shows and their saved copies are simulation-only. Use a separate verified single-channel bench show for the analyzer test. |
| The USB device disappears | Keep output disabled, verify the port identity and inspect the receiver's behavior. Reconnect only from blackout and explicitly arm the isolated bench again. |
| Music is silent or unavailable | Check the selected audio device and the monitored input channels. Offline training is available in the demo. Use Manual override if capture is missing or reacting incorrectly. |
| The preview is slow | Right-click the stage and choose Performance or Off. Cue programming remains available. |
| A show will not open | Keep the current show intact. Choose Recover an autosave or open the last known good copy. Confirm restored blackout and disarmed status. |
| The installer will not start | Extract the full downloaded ZIP. Use the verified installer for your operating system. The preview is unsigned on Windows and lacks production notarization on macOS. Follow your organization's software approval process. |

Use the already approved lighting controller for the live service. [Volunteer guide](SUNDAY_VOLUNTEER_GUIDE.md) · [Hardware checklist](SATURDAY_HARDWARE_ACCEPTANCE.md)
