# Sunday lights: simple guide

RCN Houston, Sunday 27 December 2026. For Pulse version **d724be7** and the show **RCN Houston Service 2026-12-27**.
Use it only if the checklist at the lights has passed. Otherwise use Lightkey.

**If anything looks wrong, press `Esc`.** The lights go dark. Nothing breaks, and you can take your time.

## 1. Before people arrive (20 minutes)

1. Quit **Lightkey**. Only one program can use the lights at a time.
2. Plug the ENTTEC box into the Mac. Turn on the lights at the wall. Keep people away from the moving heads.
3. Open **Pulse Lighting Pro**.
4. Click **Show › Open show…** and choose **RCN Houston Service 2026-12-27**.
5. Check the top right: **Output: OFF** and **BLACKOUT ACTIVE**.
6. Click **Output: OFF**. It changes to **Output: ON**. Sign in if it asks. The lights stay dark.
7. Click **BLACKOUT ACTIVE** to release it.
8. Click **LIVE**, then the big **GO** button. *Pre-service* fades in.

## 2. During the service

Press **GO** (or the space bar) once when each part begins.

| GO | Part | What you see | Fade |
|---|---|---|---|
| 1 | Pre-service | Soft warm light | 5 s |
| 2 | Opening prayer | Calm blue | 5 s |
| 3 | Fast praise | Full light, changing colours. **The heads move** | 2 s |
| 4 | Slow praise | Blue drifting to violet. The heads stop | 4 s |
| 5 | Worship | Violet that breathes gently | 5 s |
| 6 | Choir ministration | Bright warm white | 3 s |
| 7 | Scripture reading | Bright near-white | 3 s |
| 8 | Sermon | Full near-white | 3 s |
| 9 | Offering | Warm orange | 3 s |
| 10 | Altar call | Deep blue-violet, low | 6 s |
| 11 | Closing prayer | Calm blue | 5 s |
| 12 | Post-service | Warm light | 5 s |

| You want to | Do this |
|---|---|
| Go back one | **PREVIOUS**, or the left arrow |
| Jump to any part | **SHOW CONTROL**: double-click its name |
| Go dark now | **BLACKOUT**, or `Esc` |
| Come back from dark | Click **BLACKOUT ACTIVE** |
| Pause a fade | **HOLD**. Press it again to go on |
| Make everything dimmer | Lower **Master** at the top |
| Dim half of the lights | **LIVE › Group levels**: *Heads 1-4* or *Heads 5-8* |
| Another colour for a moment | **LIVE › Presets**: 12 colours. **Release programmer** brings the scene back |

*Heads 1-4* and *5-8* go by DMX address, not by place on the stage.

## 3. After the service

Press **BLACKOUT**. Click **Output: ON** so it says **OFF**. Quit Pulse. Turn off the lights at the wall.

## 4. If something goes wrong

| What happened | Do this |
|---|---|
| Lights look wrong | `Esc`, then click **BLACKOUT ACTIVE**, then **PREVIOUS** or **GO** |
| The USB cable came out | Plug it back in. The lights stay dark on purpose. Click **BLACKOUT ACTIVE**, then **GO** |
| Pulse closed by itself | Open it and the show again, then section 1 from step 5. If the Mac asks about reopening windows, choose **Don't Reopen** |
| Still not working after 2 minutes | Press `Esc`, turn **Output** off, quit Pulse, open Lightkey. Never run both |

## 5. One time only: aim the lights

**No aim is stored.** Every scene points straight ahead until you do this, at the church, with someone watching the heads.

1. Do section 1. Press **GO** until *Scripture reading*.
2. Click **PROGRAM › Fixtures**. Click one light in the list. Drag the dot in **Pan / Tilt**, slowly, until it points at the
   pulpit. Repeat for each light.
3. Click **All** above the list, so all 8 are selected.
4. Click **PROGRAM › Scenes**. Under **Palettes** choose **Position**, type **Pulpit**, click **Store palette**.
5. Click **SHOW CONTROL**, click *Scripture reading* once, then **Update cue**. Only the aim changes.
6. Double-click *Sermon* and wait for its fade. In **LIVE › Presets** choose **Pulpit**, then **Update cue** for *Sermon* too.
7. Do the same for *Choir ministration* with a position called **Choir**.
8. Press `Cmd` + `S` to save.

Adding a bar, PAR or front light: `MIXED_FIXTURES.md`.

## 6. Changing a scene

1. In **SHOW CONTROL** double-click the scene and wait for its fade.
2. In **PROGRAM › Fixtures** click **All**, then change the colour or brightness.
3. Back in **SHOW CONTROL** click the scene once, then **Update cue**. The fade times are beside it.
4. Press `Cmd` + `S`. The file before your change stays next to it, ending in `.bak`.
