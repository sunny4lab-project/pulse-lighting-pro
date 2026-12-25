# Other lights beside the moving heads: what this version can do

For Saturday. Everything here is **simulated**; only the 8 moving heads were ever used with Pulse for real.

| Light | In this version |
|---|---|
| Moving heads: beam, wash, spot, hybrid | Dimmer, pan, tilt, colours, zoom, focus, colour wheel, gobo, gobo rotation, prism, shutter. The wheels and gobos are plain values from 0 to 255 unless the profile names them. Frost and iris are never sent |
| RGB and RGBW PARs and bars **with** a dimmer channel | Yes |
| RGB, RGBW and RGBA PARs and bars **without** a dimmer channel | **Yes, new.** Pulse dims their colours |
| Amber and UV | They **stay dark**: this version can send them but has no knob for them. The light works with red, green, blue and white |
| COB, front and theatrical lights with a dimmer | Yes |
| Strobe | Knob under **Fixtures › Attributes › Dimmer**. No suggested scene uses it. Warn people before you try it |
| Bars with separately controlled segments | **As one light only.** Set the bar's menu to a mode with one shared colour (3, 4 or 5 channels are common). Segment effects are in the experimental version and are not for Sunday |
| Reset, lamp and other service channels | Never driven |

## Adding other lights
Turn **Output** off first.
1. In the light's own menu, choose its DMX mode and write down the number of channels.
2. In Pulse open **Setup › Patch** and click **+ Add lights**.
3. Find the light: search the library, or click **Import the maker's file…** (GDTF, Open Fixture Library, QLC+ or Lightkey), or
   **Type the channels from the manual…**. Choose the line with the **same number of channels**.
   **When you are not sure what a channel does, choose “No function”.** Pulse then leaves it alone.
4. Give the number of lights. Pulse fills in the first free address (after the 8 heads that is **153**) and says so when two lights
   would share a channel.
5. Click **Add to the show**. Set the addresses it names in the lights' own menus. Save the show under a **new name**.
6. Test that one light alone (line 19b of the checklist), then the next.

If a light does something unexpected: `Esc`, remove it in Pulse, and use it from its own menu or from Lightkey.
