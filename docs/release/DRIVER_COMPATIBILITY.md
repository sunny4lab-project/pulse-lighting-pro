# Driver compatibility matrix — Pulse Lighting Pro 0.1.0 RC1

USB DMX interfaces do not share one protocol. Hardware Manager recognises each interface by **protocol family** (`usb_dmx_families.py`) and offers only the validated output drivers in `hardware_drivers.py`. Anything outside this table is listed as unsupported, never driven.

"Tested" columns state what has actually been run. **No row has been accepted on physical hardware yet**; see `HARDWARE_ACCEPTANCE_CHECKLIST.md`.

## USB interfaces

| Interface | Family | Identification | Output driver (auto-selected) | Universes per interface | RDM | Tested |
|---|---|---|---|---|---|---|
| ENTTEC DMX USB Pro, firmware 1.x | Widget Pro protocol | Automatic: widget labels 10 (case serial) and 3 (firmware) | `ENTTEC` (label 6) | 1 | Not available (needs firmware 2.4) | Emulated widget, unit tests |
| ENTTEC DMX USB Pro, firmware 2.4 | Widget Pro protocol | Automatic | `ENTTEC` | 1 | **Discovery + GET** (labels 7/11 via the guarded exchange) | Emulated widget and simulated RDM bus |
| ENTTEC DMX USB Pro Mk2 | Widget Pro protocol | Automatic (descriptor "MK2" + labels 10/3) | `ENTTEC DMX USB Pro Mk2 (port 1)` (documented label 6) | 1 (port 1). Port 2 needs ENTTEC's private API key: **unsupported** | Not offered (device capable; not verified in this build) | Emulated widget |
| Widget Pro compatibles (e.g. Eurolite USB-DMX512 PRO) | Widget Pro protocol | Automatic when the descriptor names a PRO widget; otherwise operator probe | `ENTTEC` | 1 | Only if the device reports firmware 2.4 | Emulated widget |
| DMXking ultraDMX Micro | DMXking widget | Automatic: labels 77/78 (manufacturer, model) + 10/3 | `DMXking ultraDMX Micro` (alternative: `ENTTEC`) | 1 | Not supported by this driver | Emulated widget |
| Other DMXking models | DMXking widget | Automatic | None (identified, unsupported) | — | — | Emulated widget |
| ENTTEC Open DMX USB | Raw FTDI | From USB descriptor (no identity protocol) | `Open DMX (FTDI)`: host-timed break/MAB, 250 kbaud 8N2, bound to the FTDI USB serial | 1 | Not supported | Unit tests of frame sequence |
| Generic FTDI adapter wired for DMX | Raw FTDI | Operator probe only (no widget reply) | `Open DMX (FTDI)`, offered only after the probe | 1 | Not supported | Unit tests |
| uDMX (Anyma and clones), Eurolite USB-DMX512 (non-PRO), DMX4ALL, Sunlite/SIUDI, Chauvet | — | Recognised from the USB descriptor (`usb_known_devices.py`); non-serial ones from a read-only USB listing (pyusb, Linux sysfs, macOS IOUSB; serial only on Windows) | None: listed as **Unsupported** with the reason, never opened | — | — | Descriptor tests |

Several interfaces can be used at the same time: each universe is assigned to one interface (or network node), and an interface's single DMX port carries one universe.

## Network nodes

| Protocol | Discovery | Route | Universes | Tested |
|---|---|---|---|---|
| Art-Net 4 | **ArtPoll** from Hardware Manager lists nodes, IPs and the app universes their output ports carry (app universe *u* = port-address *u*−1); nodes can also be added by IP | Unicast ArtDMX to the node | Several per node | Packet parsing and fake-socket discovery tests |
| sACN (E1.31) | E1.31 has no receiver discovery: add receivers by unicast IPv4. Universe discovery (listen only) lists other sACN sources and their universes | Unicast E1.31 to the receiver, universe *u*, priority 100, source ID kept across restarts, sequence per universe | Several per receiver | Unit, fake-socket and loopback tests |

Assigned Art-Net nodes are polled with a unicast ArtPoll every 10 s; one that stops answering is shown as *Not answering* (output keeps sending, because the node may still pass DMX).

Broadcast and multicast DMX output stay disabled by design (explicit unicast receivers only).

## Platform notes

| Platform | Serial access | Notes |
|---|---|---|
| Windows 10/11 x64 | FTDI VCP driver (installed by Windows Update or the vendor) | Interfaces appear as `COMn`. |
| macOS 11+ (universal: arm64 + x86_64) | Built-in FTDI driver (`/dev/cu.usbserial-*`) | The universal bundle uses the vector 3D renderer (no universal GPU wheels). Local-network permission is requested for Art-Net/sACN. |
| Ubuntu 22.04/24.04 x64 | `/dev/ttyUSB*` | Add the operator to the `dialout` group: `sudo usermod -aG dialout $USER`, then sign out and in. |
