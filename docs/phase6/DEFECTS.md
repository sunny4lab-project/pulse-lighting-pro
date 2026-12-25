# Defect register: Phase 6, Stage Studio (experimental)

Software tests only. Nothing here was used on a real stage, and nothing is in the service candidate.

## Open
| # | Weight | What | What to do |
|---|---|---|---|
| 1 | **Gate** | No photo of the RCN stage was tried. On 20 other real photos: `ROADMAP.md`, Recognition | Photos of the stage, with the owner's yes |
| 2 | **Gate** | The app never asked Claude for real: there is no key. The same model answered the app's question on 20 real photos through the development session | The owner decides about a key and about sending photos |
| 2b | **Gate** | The recognition figures rest on marks no person has checked | "Check the reference photos" in Stage Studio, about 30 to 60 minutes, by somebody other than the maker |
| 3 | High | Apple's people finder misses most of a crowd and people in the dark (measured). It no longer decides alone: the operator sees the exact picture and hides everything below a line | Look at every picture before "Send this picture" |
| 4 | **Gate** | No scene was seen on real lights | Supervised session, after calibration |
| 5 | Medium | On real photos the fixed arithmetic is weak: about one lamp in four, half of the marks wrong; trusses and screens about one in five | Add by hand, or Claude. The window says so |
| 6 | Medium | Lamps that are off: the arithmetic cannot find them, Claude found 63 % | Take the photo with the lamps on, or add them by hand |
| 7 | Medium | Where a head points is unknown until it is calibrated or its zone is chosen. The picture says so | Zones, then calibration |
| 8 | Medium | On Windows the 62 window tests run on GitHub's machine, which has no graphics chip, so the processor drew. Nobody saw it on a real PC. People cannot be blurred there, so the photo question says so | Test before use |
| 9 | Medium | The console works harder while moving scenes play (18 % to 48 % of one core here). No DMX frame was late | Close the studio during a service |
| 10 | Low | One number describes the lens. Fisheye photos stay bent | Stand further back |
| 11 | Low | A rear or side photo must show all four corners of the stage floor | Raise the camera |
| 12 | Low | An older Pulse opens a show with studio data, but saving there drops it | Keep a copy |
| 13 | Low | The photo is not inside the show file. Moved or deleted, it must be added again | Keep photos in one folder |
| 14 | Low | Gobos, prisms, strobes and shadows are not drawn; lamp brightness is unknown | Judge at the stage |
| 15 | Low | On the 3D stage dressed with photos, what stands in front of a wall is painted on it | Use it for orientation only |
| 17 | Low | Costs are Pulse's own account at the prices of December 2026. A price change, or use of the same key elsewhere, is not seen | Set a limit on the company's pages too |
| 18 | Low | The first real question will show whether the estimates (9 and 4 cents) fit | Compare with the bill once |
| 19 | **Gate** | Fixture recognition, chart reading, the guided check and LED bar segments were never used with a real light, label or manual | One unknown light at the stage, supervised |
| 20 | Medium | Reading photos of labels and charts was tried on drawn charts only. Claude's reading was never tried | Photos from the owner |
| 21 | Low | Colour wheels and gobos are plain values; no suggested scene uses them | Open work |
| 22 | Low | An LED bar is drawn one metre long until its length is typed in (View, "Length of the LED bars"), and always straight across the stage | Type it in; direction is open work |
| 16 | Low | No Figma frame exists for this window | The owner or designer decides |

## Found and fixed
| What | Proof |
|---|---|
| The rehearsal judged light in blackout on the first DMX line only and stopped its readings after some reconnects | tools of QA revision `9697877`; a segment left on in blackout is found |
| The chart reader took "Dimmer curve", "Red fine" and "Prism 2" for the dimmer, red and the prism, and a sister model for the light itself | `measure_fixture_recognition.py`; `test_a_word_beside_the_function_makes_it_another_channel` |
| Five library profiles with irregular segments stopped the whole library from opening | they are named, not driven; `test_an_irregular_set_is_named_but_never_sent` |
| The rehearsal check read a light without a dimmer from its neighbour's channel | `verify_service_rehearsal.py` |
| While Claude was thinking, no pictures were drawn: both waited in one queue | the outage check, "pictures go on" |
| The key could be read by other programs for a moment while it was saved, and fell back to a file when the Keychain refused | `test_the_key_never_stands_in_a_command_or_a_file` |
| A question whose line broke could be asked, and paid for, twice without notice | one try each, counted; `test_a_request_counts_in_full_until_its_cost_is_known` |
| **People would have been sent to Claude unblurred:** the finder saw people in only 4 of 17 photos that show some | the check before sending; `test_only_the_picture_the_operator_has_seen_is_sent`, `test_nothing_can_be_recognised_below_the_line` |
| Bright spots took faces, sleeves, screens and beams for lamps in real photos (28 % right, now 48 %) | `measure_recognition.py --answers` |
| An outdoor stage was called "not a stage"; labels piled up when many things were found | real photo 19 |
| Suggested movement ignored each head's stored limits | `test_movement_stays_inside_what_each_head_may_do` |
| Things found in a photo were forgotten when the photo was changed or the show closed | `test_everything_found_can_be_corrected...` |
| Corners of LED walls were taken for lamps (70 % right, now 91 %); slanted LED walls were missed | `measure_recognition.py` |
| A picture process that ended by itself stopped the studio; now another starts, three times at most | `test_a_stopped_picture_process_is_replaced...` |
| Automatic quality dropped too low while a view was being built | pictures |
| "Only new brightness" did nothing at 100 % | `test_only_the_side_asked_for_is_made_again` |
| Cut or squeezed keys at 150 and 200 % text, and a squeezed "Face height" box | measured at 100, 150, 200 % and 1280 x 680 |
| A photo that was moved or deleted gave the computer's own error instead of advice (found on Windows) | `test_poor_photos_are_told_and_lost_ones_harm_nothing` |
| Leaving the Photos step with an unmarked photo stopped the window with an error | `test_an_edited_scene_becomes_a_cue...` |
| The window redrew 25 times a second even when nothing moved | `..._nothing_is_drawn_twice` |
