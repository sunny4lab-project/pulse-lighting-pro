# RDM compatibility

Fixture Intelligence can run simulated discovery and compare a discovered personality against the open profile. Simulated responses include UID, model, footprint, address, optional firmware label and supported parameter IDs. A missing parameter list means it was unavailable. Neither a match nor USB enumeration approves a fixture for physical output.

Simulated protocol tests cover signed sensor values and explicitly authorized unicast start-address and identify commands. Live RDM, sensor definitions, personality configuration and discovering into Add Lights remain pending. Ordinary DMX cannot identify a fixture.

ENTTEC lists Open DMX USB 70303 as RDM-incompatible, DMX USB Pro 70304 as RDM-capable with RDM firmware v2.4, and DMX USB Pro Mk2 70314 as RDM-capable. These are vendor capabilities. Pulse has no physically accepted duplex exchange in this build. USB discovery alone does not identify firmware or approve the transport. [ENTTEC device comparison](https://support.enttec.com/dmx/usbdmx/usbdmx-compare-enttecs-dmx-usb-devices)

[ESTA RDM developer resources](https://www.rdmprotocol.org/rdm/developers/developer-resources/)
