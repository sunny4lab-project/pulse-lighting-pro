# Fixture configuration for Saturday

1. Record the exact manufacturer, model, firmware, selected DMX personality and documented channel chart for each fixture type. Use a separate batch for each personality. For unidentified heads, stop until a verified mapping is available.
2. In **Fixture Intelligence**, import or enter the documented channel offsets and footprint, then select **Validate profile structure**. An Open Fixture Library match is a candidate. Confirm the exact personality and offsets before converting them into a Pulse profile. The example profile is intentionally rejected by Add Lights.
3. Select **Add Lights from verified profile**. Confirm the personality, enter the count, group, and first universe to search. Add all 32 identical units in one batch. For mixed units, repeat with a verified profile for each type. Use Front, Rear, Left or Right for grouped preview placement.
4. Inspect the allocated addresses in **Patch Manager**. The allocator skips occupied ranges and submits the batch only if it fits. The program assigns preview coordinates. Correct positions, mounting height and yaw from the stage's right-click placement menu.
5. Save the show and reopen it while disarmed. Verify fixture count, groups, channels, start addresses and assignments. The virtual church demonstration uses synthetic channels and must never be used as a physical patch.

The isolated bench accepts only a documented single-channel dimmer or analyzer. See the [Saturday acceptance checklist](archive/SATURDAY_HARDWARE_ACCEPTANCE.md) for the separate moving-head gate.

For offline practice, select **Open offline fixture profile** and choose the bundled **Virtual Head**. The app marks the resulting show simulation-only. The bundled profile contains synthetic offsets for training. For an actual fixture, bring its documented profile or an offline OFL JSON candidate and verify the exact personality against the manufacturer's chart.
## Fixture patch migration

Open **Patch Manager → Import / bulk edit fixture patch** with physical output disconnected. Use the [CSV template](../reference_artwork/patch_templates/virtual-patch.csv) or [JSON template](../reference_artwork/patch_templates/virtual-patch.json). The installer also bundles these templates under `reference_artwork/patch_templates`.

Export the current patch first and save a copy of the show. In the exported file, keep fixture names unchanged to bulk-edit their addresses, groups and channel maps. Existing attributes must stay available for saved cues and stage settings. A new name adds a fixture. Rows omitted from the file stay in the show. You can swap addresses in one import because validation checks the final patch. A collision reports the universe, conflicting slot and both fixture names before applying changes.

Supply a documented `footprint` and a JSON object of channel offsets in `channels`, or leave `channels` empty and use the exact `profile` model from the offline library or Fixture Intelligence editor. If a model has multiple personalities, load the documented one and provide the footprint as a cross-check. Every applied migration places the show in blackout and permanently marks that show simulation-only. Save it as a separate rehearsal copy.

[Lightkey documents fixture export in CSV/TSV](https://lightkeyapp.com/en/releasenotes). To migrate an export, map its fixture label, universe and start address to Pulse's `name`, `universe` and `address` headers, then fill in `profile` and optionally `group`. Confirm one-based addresses and provide the exact documented personality. Shared or overlapping Lightkey addresses must be resolved before importing. Native Lightkey projects and profiles are unsupported. A live Lightkey-generated export has yet to be verified.
