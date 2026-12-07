# RDM compatibility

## Operator workflow

1. In **Fixture Intelligence**, use **Scan USB interfaces** to see reported manufacturer, model, serial and protocol evidence. The connection status means the OS enumerated the interface. It does not prove RDM or DMX communication. An FTDI descriptor alone leaves capabilities unverified.
2. Open **Automatic Fixture Discovery**. The scanner runs through a simulated ENTTEC DMX USB Pro widget, then shows responder UID, identity, active personality, footprint, address, firmware, PIDs and optional sensor evidence. Select one row to inspect details. Missing optional data stays unavailable.
3. Review the exact manufacturer ID, model ID, personality and footprint match. **Simulate address conflict** demonstrates overlap warnings. Unknown and ambiguous profiles and invalid or overlapping addresses block approval.
4. Select fixtures, choose a group and target universe, then use **Approve selected for preview**. The batch preserves discovered addresses and is validated against the entire target patch before addition. A successful batch is placed on stage in a blacked-out, simulation-only show. No fixture settings change on the wire.
5. For non-RDM or unbranded fixtures, use **Enter a documented channel chart**. Record the manual or printed chart, exact personality, footprint and supported offsets in the editor. Review the profile before using the existing bulk Add Lights workflow. Ordinary DMX cannot identify a fixture, and an unknown mapping remains unpatched.

## Supervised hardware acceptance

ENTTEC lists Open DMX USB 70303 as RDM-incompatible, DMX USB Pro 70304 as RDM-capable with firmware 2.4, and DMX USB Pro Mk2 70314 as RDM-capable. The engineering adapter is for **70304 only**. Its widget identity, framing, collision handling and GET paths have passed mock tests. The existing isolated dimmer-only bench is unchanged. [ENTTEC device comparison](https://support.enttec.com/dmx/usbdmx/usbdmx-compare-enttecs-dmx-usb-devices) · [ENTTEC 70304 widget API](https://cdn.enttec.com/pdf/assets/70304/70304_DMX_USB_PRO_API.pdf)

For the separate engineering bench, use a verified 70304 with the case serial recorded, RDM firmware 2.4, a terminated isolated line, an analyzer capable of reading RDM and one documented RDM fixture. Disconnect the dimmer bench and any production line. Confirm widget identity before any transmit test. Compare UID, mode, address, firmware, PID and sensor replies against the analyzer and the fixture menu. Repeat with two responders, including a known overlapping address. Record collision handling, unplug behavior and timeouts. Confirm no SET or DMX level packets leave Pulse during the scan. Keep the evidence for future production review.

For supervised non-RDM identification, use the fixture's own menu, label and documented personality chart while disconnected from Pulse output. If vendor-approved testing is needed, use a separate isolated fixture test rig under a qualified operator. Record the evidence in the custom profile. Pulse does not sweep unknown channels, and the dimmer-only bench cannot test moving heads.

**Engineering Commissioning Mode** adds a separate signed pre-test path for physical read-only discovery on the reviewed 70304 with firmware 2.4. Fixture Intelligence remains simulation-only. Engineering pre-test approval covers exact adapter identity, isolation and a short expiry. The scan gathers evidence for later production review. See [Engineering Commissioning](../HARDWARE_COMMISSIONING.md) for permit and trust setup.

The controller supports immediate ACK replies. Queued or multi-part RDM replies, physical personality changes and Mk2 transport remain outside this acceptance build. Sensor inspection samples up to eight sensors per fixture.

[ESTA RDM developer resources](https://www.rdmprotocol.org/rdm/developers/developer-resources/)
