# RDM compatibility

Fixture Intelligence can run simulated discovery and compare a discovered personality against the open profile. Simulated responses include UID, model, footprint, address, optional firmware label and supported parameter IDs. A missing parameter list means it was unavailable. Neither a match nor USB enumeration approves a fixture for physical output.

The packet controller has no physical duplex exchange or compatible-interface approval in this build. Live identification, RDM configuration, sensor queries, and discovering into Add Lights remain pending. Standard DMX alone cannot identify a fixture. Verify the exact interface, firmware and documented RDM capability before a separate bench session.

[ESTA RDM developer resources](https://www.rdmprotocol.org/rdm/developers/developer-resources/)
