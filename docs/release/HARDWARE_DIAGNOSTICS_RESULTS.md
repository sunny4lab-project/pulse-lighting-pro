# Hardware & Diagnostics milestone: software results

Evidence class for every figure here: **simulated / loopback**. USB universes went to mock ENTTEC Pro and DMXking ultraDMX Micro widgets inside the process; network universes went to Art-Net and sACN receivers on 127.0.0.1. No serial port was opened, nothing reached a DMX line, and no RDM was sent. Physical acceptance remains a separate, owner-authorised step (PHYSICAL_ACCEPTANCE_TESTS.md).

Machine: Linux CI-class container, 2 cores, Xvfb, Python 3.12. The console ran its real Tk main loop with the Hardware page open (DMX monitor updating), two effect layers (Circle on heads, Color Chase on all) and Output ON, refresh 25 Hz.

## Benchmark (`verify_hardware_output.py bench 8 32 128 512 --seconds 20`)

| Fixtures | Universes (routes) | CPU, one core | RSS | Rate | Interval ± jitter | Max interval | Late / dropped | Write errors | Loopback sequence errors |
|---|---|---|---|---|---|---|---|---|---|
| 8 | 1 (USB) | 4.1 % | 65.5 MB | 25.0 Hz | 40.0 ± 0.10 ms | 41.8 ms | 0 / 0 | 0 | 0 |
| 32 | 1 (USB) | 5.7 % | 68.9 MB | 25.0 Hz | 40.0 ± 0.17 ms | 41.8 ms | 0 / 0 | 0 | 0 |
| 128 | 2 (2 USB) | 9.6 % | 74.0 MB | 25.0 Hz | 40.0 ± 0.76 ms | 44.7 ms | 0 / 0 | 0 | 0 |
| 512 | 8 (2 USB + 3 Art-Net + 3 sACN) | 24.3 % | 85.4 MB | 25.0 Hz | 40.0 ± 4.94 ms | 64.8 ms | 2 / 2 | 0 | 0 |

Before the scheduler change (wait "interval after the last write"), 512 fixtures ran at 20.8 Hz with 12 dropped slots in 20 s; frames are now paced against a fixed schedule.

## Soak (`verify_hardware_output.py soak --seconds 600 --fixtures 128`)

10 minutes, 128 fixtures, 2 USB universes: 15 000 frames, 25.0 Hz, jitter 0.61 ms, max interval 51.1 ms, 0 late, 0 dropped, 0 write errors, mean CPU 9.7 %, RSS 67.8 MB at start and end. This is a 10-minute run, not a multi-hour soak.

## Fault recovery (`verify_hardware_output.py recover`)

USB unplug during output (32 fixtures): output stopped with blackout latched and no frames on any route while waiting; when the interface returned it reopened automatically with the dimmer at 0 (blackout held); after the operator released Blackout the dimmer returned to 255. One reconnect.

## Tests

`test_hardware_milestone.py` (17): unsupported listing, Eurolite PRO still identified, macOS IOUSB parsing, two USB interfaces plus a node on four universes surviving a restart with swapped ports, one universe per USB port, RDM never opening an output-owned port, frame timing figures, per-universe sequences and sACN priority, persistent sACN source ID, sACN universe discovery (listen only), Art-Net node liveness, monitor slot labels, diagnostics findings.
`test_fixtures_workspace.py`: Hardware page monitor (preview, percent, slot inspector), Advanced settings collapse, and reconnect in blackout over Art-Net loopback.

## Not verified

- Any physical interface, cable fault or fixture response.
- Windows listing of non-serial USB interfaces (serial interfaces only there).
- DMX cable (XLR) faults: DMX output has no return path; only an RDM check with Output off shows fixtures that stopped answering.
