# Rollback procedures — 0.1.0 RC1

## Application on a show computer

1. Disarm output (Installation Output → Disarm) and close the app.
2. Back up the settings folder (see `INSTALL.md`): `preferences.json`, `installation.json`, `usb-dmx.json`, and your show files.
3. Uninstall:
   - Windows: Settings → Apps → Pulse Lighting Pro → Uninstall.
   - macOS: move `/Applications/PulseLightingPro.app` to the Trash.
   - Ubuntu: `sudo apt remove pulse-lighting-pro`.
4. Install the previous package from its own workflow run (verify its checksum).
5. Settings:
   - `usb-dmx.json` is new in this release and is ignored by earlier builds; leave it or remove it.
   - An earlier build re-validates `installation.json` against its own rules; if it is refused, configure the installation again in that build.
   - Show files are unchanged in format apart from optional keys (saved stage views, LED screen image) that earlier builds ignore.
6. Before running a show, repeat section A of `HARDWARE_ACCEPTANCE_CHECKLIST.md` on the rolled-back build.

## Source code

The release candidate entered `initial-v0.1-prototype` with merge commit `3d46548` (PR #11). The previous state is `60f2882`.

- To undo the integration on the branch, open a PR that reverts the merge: `git revert -m 1 3d46548`.
- Later RC changes arrive as separate PRs and can be reverted the same way, newest first.
- The development branches of PRs #5–#11 are kept, so any change can be re-applied.
- Nothing has been merged to `main`; `main` needs separate approval.

## Packages

CI artifacts are kept for the repository's artifact retention period (90 days by default). Download and archive the installers you deploy, together with their `SHA256SUMS.txt`.

## Phase 4 service candidate

For Sundays (backups, the Lightkey fallback, one program on the DMX interface, rolling back
mid-service) see `docs/PHASE4_SERVICE_READINESS.md` §7.
