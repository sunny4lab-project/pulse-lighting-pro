# Pulse Lighting Pro

Pulse Lighting Pro is a manufacturer-independent enterprise lighting controller. The current branch is a development build with physical USB DMX, Art-Net and sACN paths. Physical equipment acceptance is pending.

**Current state and next steps: [STATUS.md](STATUS.md).**

| Document | Purpose |
| --- | --- |
| [PRODUCT_REQUIREMENTS.md](PRODUCT_REQUIREMENTS.md) | Scope and approved workspaces |
| [PROJECT_HANDOFF.md](PROJECT_HANDOFF.md) | Architecture and hardware compatibility |
| [PHYSICAL_OUTPUT_STATUS.md](PHYSICAL_OUTPUT_STATUS.md) | Installation Output configuration and restrictions |
| [HARDWARE_COMMISSIONING.md](HARDWARE_COMMISSIONING.md) | Supervised first-time hardware tests |
| [HARDWARE_VERIFICATION.md](HARDWARE_VERIFICATION.md) | Physical acceptance procedures and results |
| [docs/](docs/) | Reference guides: fixtures, RDM, diagnostics, integrations, preview API |
| [docs/archive/](docs/archive/README.md) | Historical rehearsal and readiness records |

## Run

The Enterprise Console is the current development entry point. It opens in a window and starts with physical output disarmed.

The [universal integration requirements and compatibility matrix](docs/UNIVERSAL_INTEGRATION.md) define manufacturer-independent capture, clock, control and API support, including pending protocols and real-device verification.

In **Programmer**, choose a group or click a fixture tile. Ctrl-click adds or removes individual targets. Drag the position pad or an attribute dial and release to apply the change. Dials and faders support arrow keys. Use **Exact DMX values** for numeric programming. The Programmer and Live decks share the same executor bank and levels. Double-click a stored executor label to name it, or select a cue in the output monitor and press Enter to play it.

### Show Control and Timeline

**Show Control** is the page for running a show: the cue on stage, the next cue, the grand master and output state, the cue stack, and **GO NEXT CUE**, **Previous**, **Hold** and **Stop**. Double-click a cue to go straight to it. GO follows the timeline sequence when it has cues, otherwise the stored cues in order.

**Timeline** arranges the cue sequence. **＋ Add cue** inserts a stored cue after the selected one with a wait time. Click a cue to edit its wait, move it earlier or later, remove it, or GO to it. **Play** runs the sequence on the chosen clock; the playhead and cue markers follow playback.

### Real 3D stage

On computers with a graphics card, the Visualizer, the Dashboard preview and saved-view thumbnails show a real 3D stage rendered with OpenGL: lit floor, riser, LED wall and truss, fixture heads that turn with pan and tilt, hazy beams and the light pools they throw. **Settings → 3D renderer** chooses **Auto** (real 3D only on real graphics hardware), **GPU** (always try real 3D; heavy on software-only OpenGL) or **Vector** (outline view, lowest CPU). The status line under the setting says which renderer is in use and why. The macOS universal build currently uses the vector view.

### Performance

**Settings → Stage refresh rate** defaults to **Adaptive**: the 3D preview draws up to 15 frames a second while lights change, checks five times a second when the stage is still, and stops drawing while the window is minimised. Fades and timeline cues keep their own timing either way. Fixed 10, 20 and 30 FPS remain available.

### Visualizer

The Visualizer opens in **Perspective**, a 3D camera built from the show's stage dimensions, fixture positions and mounting heights. Beams are traced from each fixture's live pan and tilt to the floor or wall they reach. Drag to orbit, Shift-drag to pan, and scroll or use **−** / **+** to zoom. **Fit stage** resets the camera. On the right, **Stage layers** hides the room, the beams or whole fixture groups, and **Fixture inspector** shows the patch, aim, intensity and mounting of the fixture you click. **Save view…** keeps the current camera and layers with the show; click a saved view to return to it, or right-click it to update, rename or delete it. **Top** is the plan view for dragging fixtures into position, and **Front** shows mounting height. The Dashboard shows the same stage in perspective. On macOS, Tk cannot draw stippled beams, so beams are solid but dimmer.

### Dashboard stage

Open the full-window stage from **Dashboard → Edit stage** or press F12.


Use **Front**, **3D**, and **Top** to switch between elevation, perspective and plan views. The expand button opens the stage fullscreen. Press Esc to return to the console. Right-click the stage to select **2D**, **Performance**, **Realistic**, or **Off**. Lighting programming and playback continue with the stage off.

Choose **Edit fixture positions** from the stage menu, then drag a fixture. Top view edits its footprint on stage. Front and perspective views edit lateral position and mounting height. Right-click after selecting a fixture to enter its exact mounting height and yaw. Positions and mounts are saved with the show. For large patches, **Next group of stage fixtures** cycles the displayed fixtures while the lighting engine retains the full patch.

The default environment is unlit artwork. The app renders beams and projections from the preview engine every frame. Choose a local church-stage photograph without baked lighting if you want to use your own backdrop. The backdrop applies to the current dashboard session. Installing Pillow enables PNG/JPEG backdrop import and transparent haze compositing. Without Pillow, Tk provides PNG import and a layered-beam renderer.

```bash
python enterprise_console.py
python -m unittest discover -v
```

Install the platform's Tkinter runtime and pyserial for the documented USB driver. Open **Network → Installation Output** to configure, import or export a validated route configuration. The last reviewed configuration is offered again next time if it still matches the patch. The application starts disarmed. Configure fixtures from manufacturer channel charts and complete supervised hardware acceptance before using a live rig.

The [official Figma file](https://www.figma.com/design/Jskv4kOlpFENqQ7bgIGAkX/Pulse-Lighting-Pro?node-id=0-1) defines the enterprise workspaces and Sunday service workflow.
