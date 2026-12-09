# RDM compatibility

## Operator workflow

1. In **Fixture Intelligence**, use **Scan USB interfaces** to see reported manufacturer, model, serial and protocol evidence. The connection status means the OS enumerated the interface. It does not prove RDM or DMX communication. An FTDI descriptor alone leaves capabilities unverified.
2. Open **Automatic Fixture Discovery**. The scanner runs through a simulated ENTTEC DMX USB Pro widget, then shows responder UID, identity, active personality, footprint, address, firmware, PIDs and optional sensor evidence. Select one row to inspect details. Missing optional data stays unavailable.
3. Review the exact manufacturer ID, model ID, personality and footprint match. **Simulate address conflict** demonstrates overlap warnings. Unknown and ambiguous profiles and invalid or overlapping addresses block approval.
4. Select fixtures, choose a group and target universe, then use **Approve selected for preview**. The batch preserves discovered addresses and is validated against the entire target patch before addition. A successful batch is placed on stage in a blacked-out, simulation-only show. No fixture settings change on the wire.
5. For non-RDM or unbranded fixtures, use **Enter a documented channel chart**. Record the manual or printed chart, exact personality, footprint and supported offsets in the editor. Review the profile before using the existing bulk Add Lights workflow. Ordinary DMX cannot identify a fixture, and an unknown mapping remains unpatched.

## Importing physically discovered fixtures

RDM discovery on a real interface runs in the **Hardware Manager** (Discover RDM devices). To add the fixtures it found to the show:

1. Open **Import into patch…** in the Hardware Manager, **Import RDM fixtures** on the Patch page, or **Import discovered RDM fixtures** on the Fixtures page. The interface's assigned universe is filled in; change it if the fixtures are patched elsewhere.
2. Each fixture shows its profile match and status. A profile matches automatically only when its RDM manufacturer ID, model ID, personality and footprint all equal the fixture's. RDM does not report what each channel does, so a fixture without a match shows **Needs a verified profile**.
3. For those fixtures, select one and use:
   - **Choose profile…** — searches about 5,000 profiles available offline (your own profiles, the bundled Open Fixture Library and QLC+ libraries, and files you import). Best matches come first: RDM manufacturer ID, RDM model ID, personality, manufacturer and model names, always with the same channel count. Library matches are shown as *Suggested* in the import list and are never applied without your choice. **Import file (OFL · GDTF · QLC+ · Lightkey)…** reads Open Fixture Library `.json`, GDTF `.gdtf`, QLC+ `.qxf`, Lightkey projects (`.lightkeyproj`) and profiles (`.lightkeyfxt`), and Pulse profiles. From a Lightkey project every fixture profile and mode is read, and a mode the show patched at the discovered fixture's address ranks first ("patched at this address in your imported show"). Lightkey's capability classes (pan, tilt, intensity, colour components, zoom…) give the Pulse functions; custom and command channels keep their Lightkey names.
   - **Create custom profile…** — when no library profile is your fixture (for example a manufacturer that is not in either library), enter each channel from the manufacturer's DMX chart for that mode. Every channel starts empty; nothing is filled in for you. A manual or chart reference is required.
   - **Edit profile…** — opens a copy of the current or suggested profile in the same editor.
   - **Read channels from fixture (RDM)…** — asks the selected fixture, with read-only GET requests, for SUPPORTED_PARAMETERS, DEVICE_MODEL_DESCRIPTION, PRODUCT_DETAIL_ID_LIST, DMX_PERSONALITY_DESCRIPTION, SLOT_INFO, SLOT_DESCRIPTION and DEFAULT_SLOT_VALUE. If the fixture reports a slot for every channel of its active personality, Pulse builds a profile from the slot types and E1.20 slot label IDs it reports (descriptions become channel names, never functions) and opens it in the editor for review before saving. Otherwise the report lists exactly which parameters the fixture does not support, and the profile must come from the manufacturer's chart. Multi-part (ACK_OVERFLOW) replies are assembled; deferred (ACK_TIMER) replies are reported as not read.

   Whatever you choose or create is bound to that RDM manufacturer, model and personality, saved to your profile library, and applied to every identical fixture, now and in later imports. A newer choice for the same RDM model replaces the older one (kept in a *superseded* folder).

   A channel gets a Pulse function (Dimmer, Pan, Red, Strobe…) only when the definition declares it. Other channels keep their own names and are never driven by Pulse; Installation Output holds them at their reviewed safe values. Pulse needs one Dimmer channel per fixture, so library modes without one (and pixel-matrix modes) are not offered.
4. Overlaps with fixtures already in the patch, overlaps between discovered fixtures, unassigned addresses and fixtures that gave no device information are blocked. Use **Select all ready**, then **Import selected into patch**. Fixtures are added at their discovered addresses in one step, with blackout on.
5. Before any physical control, open **Review RDM channel mapping** on the Patch page. For each fixture, check the channel chart against the manual and the fixture's display (mode, personality, address), then **Confirm mapping for selected…** while signed in as an Administrator or Lighting Engineer. Installation Output refuses to configure or arm while any imported fixture is unconfirmed, and a confirmation lapses if that fixture's universe, address or channels change.

The import never sends RDM or DMX itself and never changes fixture settings.

The bundled library is converted from Open Fixture Library (MIT) and QLC+ (Apache 2.0); sources, upstream commits and license texts are in `reference_artwork/fixture_library/`. Library profiles are published by those projects' contributors, not verified by Pulse: confirm each fixture's mapping before physical output (step 5).

## Supervised hardware acceptance

ENTTEC lists Open DMX USB 70303 as RDM-incompatible, DMX USB Pro 70304 as RDM-capable with firmware 2.4, and DMX USB Pro Mk2 70314 as RDM-capable. The engineering adapter is for **70304 only**. Its widget identity, framing, collision handling and GET paths have passed mock tests. The existing isolated dimmer-only bench is unchanged. [ENTTEC device comparison](https://support.enttec.com/dmx/usbdmx/usbdmx-compare-enttecs-dmx-usb-devices) · [ENTTEC 70304 widget API](https://cdn.enttec.com/pdf/assets/70304/70304_DMX_USB_PRO_API.pdf)

For the separate engineering bench, use a verified 70304 with the case serial recorded, RDM firmware 2.4, a terminated isolated line, an analyzer capable of reading RDM and one documented RDM fixture. Disconnect the dimmer bench and any production line. Confirm widget identity before any transmit test. Compare UID, mode, address, firmware, PID and sensor replies against the analyzer and the fixture menu. Repeat with two responders, including a known overlapping address. Record collision handling, unplug behavior and timeouts. Confirm no SET or DMX level packets leave Pulse during the scan. Keep the evidence for future production review.

For supervised non-RDM identification, use the fixture's own menu, label and documented personality chart while disconnected from Pulse output. If vendor-approved testing is needed, use a separate isolated fixture test rig under a qualified operator. Record the evidence in the custom profile. Pulse does not sweep unknown channels, and the dimmer-only bench cannot test moving heads.

**Engineering Commissioning Mode** adds a separate signed pre-test path for physical read-only discovery on the reviewed 70304 with firmware 2.4. Fixture Intelligence remains simulation-only. Engineering pre-test approval covers exact adapter identity, isolation and a short expiry. The scan gathers evidence for later production review. See [Engineering Commissioning](../HARDWARE_COMMISSIONING.md) for permit and trust setup.

The controller supports immediate ACK replies. Queued or multi-part RDM replies, physical personality changes and Mk2 transport remain outside this acceptance build. Sensor inspection samples up to eight sensors per fixture.

[ESTA RDM developer resources](https://www.rdmprotocol.org/rdm/developers/developer-resources/)
