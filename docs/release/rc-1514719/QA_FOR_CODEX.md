# Independent QA instructions for Codex

Claude implemented this; do not rely on Claude's results. Test code `1514719` on `ui/figma-visual`.

**Rules.** Separate clone; throwaway `XDG_CONFIG_HOME`; copies of shows and settings. An ENTTEC is attached to this Mac:
unplug it or run through `installers/test-guard/guarded.sh`. No light output, merge, release or paid build. Report simulated,
loopback and physical results separately.

1. **Identity.** Checksums; `--version` of each app; `git diff 1514719 <branch head>` shows only tests, `run_tests.py`,
   the GitHub workflow and documents.
2. **Unit tests.** `python run_tests.py` (one file per process, one after another). By hand: every `test_*.py` in its own process. Alone: `test_fixtures_workspace`, `test_shortcut_keystrokes`,
   `test_small_layouts` and the files that use port 6454 (`test_lighting_state`, `test_installation_output`,
   `test_network_nodes`, `test_output_transport`, `test_quick_output`).
3. **Layouts.** `verify_small_screens.py --sizes <size> --scale <100..200> --theme <theme> --show <copy>` for the five sizes;
   `verify_layout_settles.py --step 16 --show <copy>`.
4. **Compatibility.** `verify_show_compatibility.py`, `verify_config_persistence.py`, `verify_show_restart.py`. Save a show
   here and open it in `a096e8a`.
5. **Output safety.** `verify_live_show.py`, `verify_hardware_output.py`, `benchmark_console.py --concurrent` on an idle Mac,
   `verify_service_rehearsal.py --minutes 110 --fixtures 32 --fault-every 15`. Escape blacks out from every page and dialog.
6. **Persistence.** Saved views, remembered sign-in until Lock, window, theme and text size after a restart.
7. **By eye.** Every page against `All pages side by side.pdf`; Blackout, Output, NOW and NEXT recognisable at a glance in all
   five themes; dials, pads, faders, tiles and the new cameras by mouse and keyboard.
8. **Installers.** Windows from GitHub run 51614019098: install, start, open a copied show on a real PC. Preview beside the installed app; it must write only to `~/.config/PulseLightingPro-Preview`. The universal
   app on a real Intel Mac if there is one.
9. **Code review first:** `responsive.py`, `workspace_layout.py` (FitScroll), `fluid_text.py`, `enterprise_controls.py`,
   `enterprise_console.py` (stage, Shows), `stage3d.py`, `show_status.py` (writes a temporary copy to compare),
   `usb_known_devices.py`.

Answer with: accept or reject per section, defects with steps, and whether defect 10 matters for Sunday.
