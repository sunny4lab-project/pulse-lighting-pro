# Fixture configuration for Saturday

1. Record the exact manufacturer, model, firmware, selected DMX personality and documented channel chart for each fixture type. Use a separate batch for each personality. For unidentified heads, stop until a verified mapping is available.
2. In **Fixture Intelligence**, import or enter the documented channel offsets and footprint, then select **Validate profile structure**. An Open Fixture Library match is a candidate. Confirm the exact personality and offsets before converting them into a Pulse profile. The example profile is intentionally rejected by Add Lights.
3. Select **Add Lights from verified profile**. Confirm the personality, enter the count, group, and first universe to search. Add all 32 identical units in one batch. For mixed units, repeat with a verified profile for each type. Use Front, Rear, Left or Right for grouped preview placement.
4. Inspect the allocated addresses in **Patch Manager**. The allocator skips occupied ranges and submits the batch only if it fits. The program assigns preview coordinates. Correct positions, mounting height and yaw from the stage's right-click placement menu.
5. Save the show and reopen it while disarmed. Verify fixture count, groups, channels, start addresses and assignments. The virtual church demonstration uses synthetic channels and must never be used as a physical patch.

The isolated bench accepts only a documented single-channel dimmer or analyzer. See the [Saturday acceptance checklist](SATURDAY_HARDWARE_ACCEPTANCE.md) for the separate moving-head gate.

For offline practice, select **Open offline fixture profile** and choose the bundled **Virtual Head**. The app marks the resulting show simulation-only. The bundled profile contains synthetic offsets for training. For an actual fixture, bring its documented profile or an offline OFL JSON candidate and verify the exact personality against the manufacturer's chart.
