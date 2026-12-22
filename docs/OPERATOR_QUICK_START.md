# Pulse Lighting Pro: Sunday service quick start

For volunteers running lights at RCN Houston. One page. The **Live** tab is where you run the service.

## Before the service (about 15 minutes)

1. Plug the ENTTEC DMX USB Pro into the Mac, then open Pulse Lighting Pro.
2. Open your show: **Show › Open show…** (`Light-Preset-corrected.json`, the physically tested show).
3. Check the top bar. It should read **Output: OFF** and **BLACKOUT ACTIVE**. Nothing is lit yet.
4. Press **Output: OFF** to turn output on. The rig starts dark (blackout).
5. Press **BLACKOUT ACTIVE** to release blackout, then press **GO** for your first cue.
6. Walk the room. Every head should light, match colour and move together. If one does not,
   press **Esc** (blackout) and get the lighting lead.

## During the service

| What you want | Do this |
| --- | --- |
| Next cue | **GO** (big button), or Space, Return, Right arrow, Page Down, or a presentation clicker |
| Go back one cue | **PREVIOUS**, or Left arrow, Page Up, Backspace |
| Freeze a fade | **HOLD** or `H`. Press again to resume |
| Stop the cue stack | **STOP PLAYBACK** or `Shift+S` |
| A ready-made look | **Quick looks** buttons, or keys `1`–`9` and `0` |
| Brighter or dimmer section | **Group levels** tab: Off / 50 % / Full per group |
| A colour on every light | **Presets** tab: White, Warm, Blue, Purple, Red, Green (or the show's own colour palettes) |
| Effects to the music's beat | Tap **TAP** (or `T`) on the beat two or more times; the BPM shows next to it |
| Undo a hand-set change | **Release programmer** or `R` |
| Everything dark, now | **BLACKOUT** or `Esc` (works anywhere, no sign-in needed) |
| Stop sending to the lights | **Output: ON** button, or `Shift+O` (only ever turns output off) |

What the screen tells you:

- The progress bar and countdown under the playback keys show the fade in progress
  ("Fading · 1.4 s left", "HOLD · fade paused", "Next cue follows in 3 s").
- The line under the deck shows running effects, fixtures and universes, whether output is live,
  and how many hand-set values the programmer is holding ("3 manual overrides held").
- **A green outline around the Live deck means the lights are being driven.** No outline means preview only.

Keys do nothing while you type in a box, and while a dialog is open. They only act in **Live**.

## Quick looks (the service template)

The ten suggested looks are: Warm white, Cool white, Blue worship, Purple worship, Praise
movement, Pastor spotlight, Choir lighting, Full stage wash, Static look (stops movement) and Blackout.

To change them, open **Show › Service template…**. For each look you can set the colour,
intensity, position preset, effect, effect speed and size, and the transition time. Use
**Try on stage** to see a look (Release programmer puts the cue back), then **Apply**.
The looks are saved with the show.

**Create service show…** writes a *new* show file with one cue per part of the service:
Pre-service, Service opening, Praise, Worship, Prayer, Scripture reading, Sermon, Offering,
Altar call, Announcements, Closing and Post-service. Your open show and its file are never
changed. These are suggestions: adjust each cue's look in Program before using it on a Sunday.

## Small screens and larger text

On a short window (for example 1280 × 720 with text at 125 %) the Programmer folds its executor
strip away. **▸ Executors** in the bank bar shows it again; the full bank is always on
**Executors**. Long fixture names scroll sideways in the Fixtures inventory instead of being cut.

## Saving

- `Ctrl+S` (Windows) or `Cmd+S` (Mac): **Save show**. The previous file is kept next to it as `.bak`.
- `Ctrl+Shift+S` / `Cmd+Shift+S`: **Save show as…**, which starts a new file.
- **Show › Save a copy…** writes a copy and keeps you working on the original.
- Autosave keeps the last versions in `<show>.json.recovery/`. **Show › Recover an autosave…**
  opens one. Output stays off after a recovery.

## After the service

Press **BLACKOUT**, then **Output: ON** to turn output off, then save.

## If something goes wrong

- **Lights stuck or wrong:** press `Esc` (blackout). Output keeps running with every dimmer at 0.
- **USB unplugged or the interface stops:** Pulse turns output off and shows why. While it waits,
  **Blackout stays on**: pressing BLACKOUT, GO, a quick look or a remote command does not release
  it. When the interface comes back it reopens **in blackout**. It never brings back the previous
  look by itself. Then release BLACKOUT and press GO, as at the start.
- **The app will not start or misbehaves:** use the fallback in `docs/PHASE4_SERVICE_READINESS.md`,
  section "Rollback". Lightkey with the backed-up project is the fallback console.

## Keyboard shortcut reference

| Key | Action | Where |
| --- | --- | --- |
| Space, Return, Right arrow, Page Down | GO | Live |
| Left arrow, Page Up, Backspace | Previous cue | Live |
| `H` | Hold / Resume | Live |
| `Shift+S` | Stop playback | Live |
| `R` | Release programmer | Live |
| `1`–`9`, `0` | Quick looks 1–10 | Live (Looks tab) |
| `L` / `G` / `P` | Looks / Group levels / Presets tab | Live |
| `T` | Tap tempo | Live |
| `Shift+O` | Output OFF (never turns it on) | Live |
| `Esc` | Blackout | Everywhere |
| `F11` | Full screen | Everywhere |
| `Ctrl/Cmd+S` | Save show | Everywhere |
| `Ctrl/Cmd+Shift+S` | Save show as | Everywhere |
| `Ctrl/Cmd+Z` | Undo programming | Everywhere |
| `Ctrl+\` | Compact panels | Everywhere |
