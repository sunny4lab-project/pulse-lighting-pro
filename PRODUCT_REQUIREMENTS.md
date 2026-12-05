# Pulse Lighting Pro requirements

Pulse Lighting Pro controls physical DMX lighting independently of fixture manufacturers. The official enterprise Figma frames define the operator interface. Preview and mock transports support programming and engineering tests. Keep DAW, audio-production, broadcast, and standalone training features outside the operator product.

The packaged entry point is `enterprise_console.py`. The patch, saved shows, programmer, playback and effects must share lighting state. Route physical output per universe through validated drivers. Preserve disarmed startup, blackout, documented limits, protected service channels, authorization and fault recovery.

Work in this order. Audit scope, establish driver interfaces, unify physical rendering, then build the shared Figma shell and workspaces. Verify control-to-engine behavior, visuals, performance and packaging. Track physical-device evidence separately from software tests.

The approved workspaces are Dashboard, Live, Programmer, Patch, Fixtures, Scenes, Effects, Timeline, Visualizer, Hardware, Shows and Settings. Use native functional controls, preserve offline operation and run at 800 × 600 through 3840 × 2160 with supported platform scaling.
