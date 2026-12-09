# Bundled fixture library: sources and licenses

`library.json.gz` holds fixture profiles converted from two openly licensed libraries by
`tools/build_fixture_library.py`. The exact upstream commits are listed in `SOURCES.json`.

| Source | Upstream | License | Full text |
| --- | --- | --- | --- |
| Open Fixture Library | https://github.com/OpenLightingProject/open-fixture-library | MIT, Copyright (c) 2017 Florian & Felix Edelmann | `LICENSE-OpenFixtureLibrary.txt` |
| QLC+ fixture definitions | https://github.com/mcallegari/qlcplus (`resources/fixtures`) | Apache License 2.0 | `LICENSE-QLCplus-Apache-2.0.txt` |

Changes made to the upstream data: each DMX mode was converted to a Pulse profile. A channel
receives a Pulse function name only where the upstream definition declares that function;
all other channels keep their upstream names. Modes that Pulse cannot represent (pixel matrix
modes, modes without an intensity channel) were left out. Fixture names, manufacturers and
channel names are those of the upstream definitions.

Library profiles are not verified by Pulse. Before physical output, every imported fixture's
channel mapping must be checked against the manufacturer's documentation and confirmed in
Patch → Review RDM channel mapping.
