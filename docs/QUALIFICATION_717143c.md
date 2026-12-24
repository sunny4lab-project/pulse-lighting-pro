# Qualification of `717143c` (interface branch)

| | |
|---|---|
| Code under test | `717143c9dfd5578b9825c95e17cf3a048809f845` on `ui/figma-completion`. Later commits add documents, screenshots and Windows build scripts only. |
| Contains | The macOS freeze correction (`a096e8a`), all Figma workspaces, and the fixes in §2 |
| Installer | `PulseLightingPro-macOS-interface-717143c.dmg`, 24,292,029 bytes, Apple Silicon, ad-hoc signed, not notarized |
| SHA-256 | `dac11ecb71019e9a588c623ff6fbc4ca1109aca1b11e48b7b29c807431c0b047` |
| Tested on | Church Mac mini, Apple M4, macOS 15.7.9, 23 December 2026 |
| State | **Not accepted, and not Sunday's version.** Sunday's candidate stays `a096e8a`. No physical test was done. Nothing was merged or released, and no GitHub build was run. |

## 1. Results

**Simulated**

| Check | Result |
|---|---|
| Unit tests, one process per file | 82 files, 599 tests, 12 skipped, 0 failed |
| No-freeze sweep, 100–200 %, five themes, four window sizes, with and without fixtures selected | 18 of 18 jobs, 11,818 steps, longest stall 947 ms with 6 jobs in parallel |
| GO, HOLD, STOP, Output, Blackout, Master whole and on screen at 1280×720, 1366×768, 1920×1080 and 2560×1440, 100–200 %, with the Sunday show | Passed on every page that has them |
| Show from the previous version, both owner shows and both Sunday shows: open, save, compare | Unchanged (copies) |
| Settings folder (a copy) opened, closed and changed | Kept |
| Recovery after a restart, RDM rig, fixture detection, cues, effects, timeline, groups, workspaces | All check scripts passed |
| Phone and tablet remote in a real browser (`verify_remote_browser`) | Passed; first run on this Mac |

**Loopback and mock USB**

| Check | Result |
|---|---|
| Live-show check with both owner shows and the show with positions | Passed |
| Integrations | 16 of 16 |
| USB unplugged and replugged, several interfaces | Passed; reopens in blackout |
| DMX timing at 8, 32, 128, 512 and 1,024 fixtures, quiet and loaded | 0 late, 0 dropped, 0 write errors |
| 110-minute service rehearsal | **Passed**: 164,679 frames, 0 late, 0 dropped, longest interval 54.7 ms; 7 of 7 unplugs held blackout; 163 blackout checks, 0 failures; widgets 2,286 at start and end; memory about 259–266 MB. The 14 write errors are the 7 unplugs. Ran from source with 32 fixtures |

| Fixtures | Longest interval, quiet / loaded (limit 60 ms) | CPU, output on / loaded |
|---|---|---|
| 8 | 55.9 / 41.9 ms | 20.9 / 45.0 % |
| 32 | 50.2 / 41.9 ms | 23.9 / 47.8 % |
| 128 | 41.9 / 42.7 ms | 27.6 / 51.1 % |
| 512 | 59.6 / 50.4 ms | 36.0 / 59.0 % |
| 1,024 | 54.3 / 57.1 ms | 38.5 / 64.5 % |

At 512 fixtures the margin was only 0.4 ms in one run.

**Packaged app**

- Started and shut down 5 of 5 times from the DMG. Slowest text-size change 938 ms, theme change 166 ms.
- Upgrade in a stand-in Applications folder with copies of the owner's settings and shows: shows, profiles,
  installation and preferences unchanged. The accounts file gained two empty tables; its account and 508 log lines
  are the same. The ENTTEC assignment kept its universe; its key was written as the USB serial instead of the case
  serial because the test blocks the port. Both forms are accepted.

**Physical:** nothing. **Windows:** nothing; see §4.

## 2. Fixed on this branch since `a096e8a`

| Fault | In `a096e8a` too? |
|---|---|
| GO and HOLD vanished from the Program bar, and Output was cut, at 1280×720 with 200 % text | Yes |
| Live hid GO below the fold at 1280×720 with 175–200 % text | Yes |
| Stored position and colour palettes did nothing when pressed under Live › Presets | Yes. The Sunday guide uses another route |
| Coming from Live, the workspace list stayed blank until the pointer moved over it | Yes |
| Colour keys followed the theme: "Cyan" was lime in Graphite while it sent cyan | Yes |
| After a crash, macOS could hold the start back with a "reopen windows?" question | Yes |
| The typeface could differ between launches | Yes |
| Effects, Live and Fixtures did not fit small windows | Yes |
| Changing text size from another page at 1536×1024 could freeze the console | Not seen: `a096e8a` passed the sweep, also with fixtures selected (9 jobs, 5,909 steps) |

## 3. Known defects and limits

1. At 1280×720 and 1366×768 with 150 % text or more, Fixtures, Timeline, Stage design and Setup scroll sideways,
   and the Executors bank is squeezed. With the Sunday show nothing
   overflows at 100–125 %, nor at 1920×1080 and 2560×1440 at any text size.
2. Live is 2 % too wide at 1366×768 and 125 % with the 32-fixture demo show (its status line is longer). The Sunday
   show fits. Not fixed, so that this revision stays the one that was rehearsed.
3. At 1776×1095 and 150 %, the hint "Drag to orbit · scroll to zoom" on Programmer is slightly cut.
4. Not code-signed: the first launch needs right-click › Open.
5. Native MIDI was not repeated on this version (passed on `a096e8a` with a virtual port).
6. Deliberate differences from the frames are listed in `FIGMA_COMPLETION_STATUS.md`.

## 4. Outstanding

- Rig acceptance by the owner: `RIG_CHECKLIST_2026-12-27.md` is for `a096e8a`. This version needs its own.
- Windows build and native tests: on a Windows PC, run `packaging/build-windows.cmd`. The scripts have not been run.
- Independent verification by Codex.

## 5. Test conduct, for the record

- On 23 December one screen check ran before the serial-port block was in place, with the ENTTEC attached. It
  probably sent RDM discovery queries. No levels were sent. Every later run was blocked by macOS itself.
- Seven check scripts first ran against the owner's real settings folder and added two empty tables and
  `sacn-cid.txt`. The folder was restored and compared equal to the 22 December backup. Test runs can no longer write there.

## 6. Pictures

- `release/figma/717143c/`: each Figma frame (left) beside the application (right), 1536×1024.
- `release/screens_717143c/`: the five themes, and 1280×720 at 125 % and 200 % before (left) and after (right).
