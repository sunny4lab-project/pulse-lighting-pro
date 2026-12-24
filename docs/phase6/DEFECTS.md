# Defect register: Phase 6, Stage Studio (experimental)

Software tests only. Nothing here was used on a real stage, and nothing is in the service candidate.

## Open
| # | Weight | What | What to do |
|---|---|---|---|
| 1 | **Gate** | No photo of a real stage was tried. All results come from drawn stages whose sizes are known | 20 real photos, with the owner's yes |
| 2 | **Gate** | Claude was never asked for real: there is no key. Only the connection was tested, against a stand-in. How well it recognises lights is unknown | The owner decides about a key and about sending photos |
| 3 | **Gate** | Apple's people finder was not tried on a photo with real people. It may miss someone, who would then be sent unblurred | Look at "Find people" before every "Ask Claude" |
| 4 | Medium | Wide phone lenses bend straight lines; there is no correction. Places near the edge of such a photo are less exact | Stand further back; correction is planned |
| 5 | Medium | Where a head points is unknown until it is calibrated or its zone is chosen. The picture says so | Zones, or calibration |
| 6 | Low | A rear or side photo must show all four corners of the stage floor | Raise the camera |
| 7 | Low | An older Pulse opens a show with studio data, but saving there drops marks and zones | Keep a copy |
| 8 | Low | The photo is not inside the show file. Moved or deleted, it must be added again | Keep photos in one folder |
| 9 | Low | Gobos, prisms and strobes are not drawn; people cast no shadows; real lamp brightness is unknown | Judge brightness at the stage |
| 10 | Low | Windows and Linux: the window was not opened there. People cannot be blurred, so the photo question says so | Test before use |

## Found and fixed while building
| What | Proof |
|---|---|
| Leaving the Photos step with an unmarked photo stopped the window with an error | `test_an_edited_scene_becomes_a_cue...` |
| The window redrew 25 times a second even when nothing moved | `..._nothing_is_drawn_twice` |
| "Warm, camera-friendly" gave orange, which makes skin look ill on camera | `test_the_four_example_requests` |
| Faces were taken for lamps in the first drawn photo | brightness limit raised; wrong ones are easy to remove |
| Buttons cut off (View, Set stage size, Add as cue while comparing) | pictures |
