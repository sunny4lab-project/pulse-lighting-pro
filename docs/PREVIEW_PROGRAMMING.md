# Preview programming

Open the virtual church demo with physical interfaces disconnected. Select a group in Live, then open **Effects Engine**. The dashboard Pixel Map shortcut and Easy Mode Favorite looks button open the same tools.

- **Pixel Map** maps the selected fixtures' RGB or RGBW channels to draggable cells. Choose an effect and speed, or choose Audio pulse to use the shared audio energy signal. Save or open the cell positions as a JSON preset. Apply a frame to the programmer, then store an executor cue to recall that frame.
- **Movement curve** starts with four editable nodes. Drag to move a node, double-click to add a node, and use Phase and Group spread to sample positions along the smooth loop. Save or open the nodes as a JSON preset. Apply a position to send it to the simulation-only programmer with each fixture's movement limits.
- **Favorite looks** saves up to 32 global color and movement-pattern combinations. Select a color and pattern, name the look, then use its colored button for one-click recall. Recall applies to the current programmer targets.

Use **Store animated cue** in the Pixel Map or Movement curve window to save the effect configuration to an executor in the current bank. GO replays it after the cue fade and HOLD pauses it. These cues require a disarmed simulation-only show. Pixel maps use one mapped RGB/RGBW cell per fixture. Multi-emitter personalities remain pending.

Select **This show** in Favorite looks to store the look in the current show instead of the global library. Use **Search** to filter names. Categories, reordering and favorites exchange remain pending.

## Offline manufacturer references

Fixture Intelligence includes two manufacturer-specific preview profiles. Their channel offsets are transcribed from the cited documentation. They are original compact Pulse mappings of channel facts and bundle no manual pages or artwork. The profiles require a simulation-only patch and have no physical verification.

- Chauvet DJ SlimPAR 56, 7-channel personality. Four preview attributes are mapped. Macro, mode and strobe slots are omitted. [Manufacturer manual, revision 7](https://www.chauvetdj.com/wp-content/uploads/2015/12/SlimPAR_56_UM_Rev7_WO..pdf)
- Chauvet DJ SlimPAR Pro RGBA, 5-channel personality. All five documented channel offsets are mapped. [Manufacturer manual, revision 5](https://www.chauvetdj.com/wp-content/uploads/2015/12/SlimPAR_Pro_RGBA_UM_Rev5_WO.pdf)
- Chauvet DJ Intimidator Spot 260, 14-channel personality, includes 16-bit pan and tilt. The preview profile omits undocumented software behaviors and the strobe, reset and macro controls. The fixture's 8-channel personality has no independent dimmer and is unavailable in the current patch model. [Manufacturer manual, revision 2](https://www.chauvetdj.com/wp-content/uploads/2018/08/Intimidator_Spot_260_UM_Rev2.pdf)
