# Tasks

## 1. Frame stream

- [x] 1.1 Add Vision Camera and a luma frame output that downsamples to the geometric analyzer at about 10 Hz without polling stills
- [x] 1.2 Drive `advanceGuidedLock` from those samples and publish the detected coin / note / slab / card shape
- [x] 1.3 Capture the vault still with one photo call and keep the normalized uncropped upload path (`auto_crop` stays server-side)

## 2. Capture UX

- [x] 2.1 Draw a subject overlay on the corner brackets, turn the guide green, and fire one haptic when the lock is ready
- [x] 2.2 Default Auto-Snap on, allow turning it off, pause it after the front photo, and keep the manual shutter
- [x] 2.3 Pass the detected `shapeMode` into Scan Review (coin when nothing is detected)
- [x] 2.4 Point autofocus and auto-exposure at the subject center when a box exists
- [x] 2.5 Zoom from 1x toward 2x when a centered subject is too small or still soft, zoom back out when it is cut off, and let a zoom-pill tap pin the preset for that scan
- [x] 2.6 Reject a back photo that matches the front and keep the back step open until the other side is captured

## 3. Tests

- [x] 3.1 Unit-test a flat frame as "no subject" and the existing Guided lock
- [x] 3.2 Jest-test that a steady card sample auto-advances to the back step and that the manual shutter still works
- [x] 3.3 Jest-test that reverse Auto-Snap stays armed off during the post-front cooldown window (`waits before auto-snapping the back after the front`)

## 4. Device verification

- [x] 4.1 Rebuild the iOS dev client and confirm a coin, a note, and a card each get an overlay, a green guide, and an auto-snap without a shape-mode switcher. Android is deferred: no Android device is available. Live evidence on Tobey iPhone (`docs/device-verify/ios-4x/`): `4.1-note-green-20261208-075829.png`, `4.1-coin-green-20261208-080141.png`, `4.1-card-green-20261208-084330.png` (Hurts card, green brackets + Auto-Snap). Empty-room false greens quarantined; classifier rejects sparse low-fill clutter.
- [x] 4.2 Confirm Scan Review category and upload `shape_hint` follow the detected shape, and that the saved photo is the server-trimmed original rather than an on-device circular mask. Live Review evidence: `4.2-review-paper-note-20261208-075844.png` (PAPER), `4.2-review-coin-20261208-080155.png`, `4.2-review-card-20261208-084342.png` (CARD selected pre-identify). Server rectangular/square trims confirmed earlier; note shapeMode taxonomy guard keeps PAPER when AI returns CARD.

## 5. Remaining after this ship (goal stopped)

**2026-12-08 progress:** Hold-still tracking + bottom zoom chrome shipped. Empty-room false greens quarantined. Live note/coin/card greens + PAPER/CARD Review shots captured under `docs/device-verify/ios-4x/`. Manual torch (hint only). Tasks 4.1 and 4.2 complete — ready to sync specs and archive.

1. [x] Capture live iOS screenshots: note + card + coin with **green** guide corners + Auto-Snap (`4.1`).
2. [x] Screenshot Scan Review with detected category **before** identify finishes (`4.2`).
3. [x] Harden live classifier so inset-coin novelty cards stay `card`/`slab`, not circular coin overlay (`looseLooksLikeCard` / `insetCoinOnCard` in `cameraMetrics.ts`; Jest `insetCoinCard.test.ts`).
4. Android device verification (deferred — no device).
5. Archive `native-frame-processor-guided-capture` into main specs after `4.1`/`4.2` are checked.
6. [x] Rebuild/install the native client with the latest JS bundle after any post-merge CaptureScreen / classifier changes (App Store / TestFlight is separate from K3s). Installed `/tmp/StackersStash.app` (Hermes `main.jsbundle` ~9.1MB) via `launchctl asuser` + `devicectl` onto Tobey iPhone `00008120-001831A621EB401E` → `INSTALL_OK`, launched `com.stackerstash.mobile` (databaseSequenceNumber 4768). Helper `mobile/scripts/install-staged-ios.sh` now prefers `launchctl asuser` (agent shells miss Aqua CoreDevice).
7. [x] Re-verify one live PSA sports-card slab + one desk Hurts card cutout on production after K3s rollout (backend `0.1.27` pod `process_item_image` on `ohtani-psa-*` + `hurts-card-desk.jpg` → `PROD_CUTOUT_OK`).
8. [x] Restore frontend vitest thresholds to 100/100/100/90 and backend `cov-fail-under` to 100; add coverage suites for App-imported pages/APIs (Deal Finder, Emergency, Group Grading, Insurance, Submissions, Verification Lab, BLE scale, liquidity, etc.).
9. [x] Publish multi-arch `stackerstash-frontend:0.1.13` via `FROM --platform=$BUILDPLATFORM` Vite build (avoids qemu EPIPE); removed temporary `kubernetes.io/arch=arm64` nodeSelector on frontend Deployment.
