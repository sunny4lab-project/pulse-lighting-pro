# Sunday 27 December 2026: readiness report

> **Superseded on 23 December.** The candidate is now `a096e8a` (`FREEZE_FIX_VERIFICATION.md`). Use `SUNDAY_SERVICE_GUIDE.md`
> and `RIG_CHECKLIST_2026-12-27.md`. This version has no Settings › About page: check it with `--version`.

**Candidate:** `a838f78` on `service/rc1`. **Overall: NOT YET ACCEPTED.**

The automated and loopback evidence passes. The Mac build, the Windows build, the macOS
measurements and every supervised physical check are still open. Pulse should not run the
service until the items marked **OWNER** below have been done on the Mac Mini and the rig.

## Evidence so far

| Item | Result | How it was obtained |
|---|---|---|
| 110-minute rehearsal | PASS: 164,686 frames, 0 late, 0 dropped, 7 of 7 faults held blackout through manual and remote commands | Automated, mock USB and loopback, Linux |
| Unit tests (561) and all verify scripts | PASS | Automated |
| Layout sweep, including 1280×720 at 125 % | PASS, 0 problems | Automated |
| Linux .deb (SHA-256 `e813faee…6144`), `--version` gives a838f78, settings survive restarts | PASS | Automated |
| Profile v2 in the owner's library on the Mac; originals unchanged (SHA-256 checked) | PASS | File check on the Mac |
| Owner's `Light-Preset-corrected.json` | Unchanged: SHA-256 `7ee6d3c4…1d4f`, read-only, only copies opened | File check |
| Sunday service show | Prepared (see below) and passed the live-show check on Art-Net loopback | Loopback |
| macOS DMG at a838f78, installed revision, DMX timing, CPU, RAM, native MIDI | **NOT TESTED**: waiting for the local build | n/a |
| Windows installer and portable build | **NOT TESTED**: needs the Windows PC | n/a |
| Physical fade, blackout, communication loss and recovery | **NOT TESTED**: needs the operator at the rig | n/a |
| Independent QA (Codex) | **NOT STARTED** | n/a |

## Sunday service show

`~/Downloads/Sunday Service 2026-12-27.json`, SHA-256 `2c942d74…2044`.

- **How it was made:** the product's own "Create service show" ran on a copy of the corrected show. It used the owner's 8 fixtures exactly as patched, with the corrected channel mapping.
- **Cues:** 12, one per service part. Bank 1 holds Pre-service, Service opening, Praise, Worship, Prayer, Scripture reading, Sermon, Offering, Altar call and Announcements; bank 2 holds Closing and Post-service. Fades are 2–6 s.
- **Check these on the rig:**
  - The show has no position presets yet, so Scripture reading and Sermon keep the heads where they are (pan and tilt 128). Aim them at the pulpit and store a "Pulpit" position before Sunday.
  - Praise runs the template's Wave effect, which moves the heads. Check it physically, or replace it with a static look.
  - The two cues in the owner's show are not in this file. That show is unchanged and still opens.

## OWNER checklist (supervised, at the rig)

Use the steps in `docs/release/PHYSICAL_ACCEPTANCE_TESTS.md` and record each result there with the time.

1. **Install.** Run the Mac build: double-click `~/Downloads/pulse-lighting-pro-phase4/build-macos-rc1.command`. Then install the DMG and confirm that Settings › About shows `a838f78`.
2. **Open the shows.** Open `Light-Preset-corrected.json`, then the Sunday show. Check that the fixtures, profile v2 (under Fixtures › profiles) and your hardware assignment are there.
3. **Fade.** Run every Sunday cue with GO. The fades must be smooth and the colours correct, including White on channel 12.
4. **Blackout.** Press BLACKOUT, then Esc: the rig goes dark. Release it, and the look returns.
5. **Communication loss.** Unplug the ENTTEC during a look. Output stops, and Blackout cannot be released or the look brought back while it is unplugged. Plug it back in: the rig stays dark until you release BLACKOUT and press GO.
6. **Recovery.** Quit Pulse during a look and reopen it. It must not light anything until you choose to.
7. **Fallback.** Keep Lightkey and the backed-up project ready, as described in `PHASE4_SERVICE_READINESS.md` §7.

## Known defects and limits

- **K1:** the macOS benchmark stalled once at 8 fixtures (on `1dc4734`). The new build logs this and is not stopped by it. It is open until the a838f78 log is read.
- **Figma:** the remaining pages (the new Setup steps, stage design, component states) are on `ui/figma-completion` and not in this candidate.
- **Unsigned builds:** the first launch needs right-click › Open on macOS, or More info › Run anyway on Windows.
- **Not supported:** ProPresenter network API and Ableton Link.
