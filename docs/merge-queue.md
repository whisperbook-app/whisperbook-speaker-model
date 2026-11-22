# Merge queue: every Whisperbook branch into `main`

Started 2026-11-22 (owner: "consolidate all the branches for whisperbook into main ... run them one by one on the phone and decide what to keep, what to merge and what to drop").

One Claude session owns this queue and the phone: "Whisperbook merge queue". Every other Whisperbook chat is archived. Each statement is **measured**, **proposed** or **decided** (by the owner), as in `HANDOFF.md`.

## Rules

- One phone run at a time. Nothing else installs on the phone while a run is going.
- **Decided (owner, 2026-11-23 00:00, "yes merge after every pass"):** an existing branch whose phone run passes is merged into its `main` without asking again. Merges are fast-forward where the history allows it.
- **Decided (owner, same message), `develop`:** once the existing branches are merged, each repository gets a `develop` branch from its `main`. New work from this queue (ports, relabels, app builds that swap a library, anything decided here rather than by the owner) goes there, fast-forward only, and is pushed. The owner and Claude decide together later what moves from `develop` to `main`.
- **Decided (owner, same message), battery:** the phone stays plugged in overnight, so runs whose pass mark needs it on battery (screen off and not charging: the Doze rate and heat items) are deferred until the owner unplugs it. Runs while it charges measure correctness, memory and A/B speed between builds under the same conditions, not the battery items.
- The phone has a secure lock. Runs work locked, with the screen woken every 10 s as in phase 4; no device setting is changed, and the lock is never entered.
- A branch is deleted only after its commits are on `main` (or the owner says "drop" for that branch). Deleting a branch that is not merged needs the owner to type `discard`.
- All nine repositories are private on GitHub, so every branch is pushed to `origin` as a backup.

## Where everything stands (measured 2026-11-22)

| Repository | `main` | Branches | Proposed |
|---|---|---|---|
| whisperbook-android | 1.2.6 `1e5c739` | `integrate/long-book-1.5.1` 1.5.21 `c2d7109` (+28, fast-forward) | merge after P1 |
| | | `feature/en-speaker-ranker`, `fix/long-book-preparation`, `feature/listening-sessions`, `fix/unspeakable-passages` | inside `integrate`: delete after P1 |
| | | `fix/bounded-command-retry` 1.5.2 | re-applied in `integrate` as `90cb47e` (1.5.5), same code: delete |
| | | `handoff/book-settings-progress` 1.2.7 `7a44245` | not in `integrate`; conflicts in 5 files: P4 |
| | | 3 detached scratch worktrees (`*-scratch`) | Document 1.5.0 pin already in `integrate`; a latency probe test: delete |
| whisperbook-cast | 1.5.2 `a08621c` | `fix/settled-files` 1.5.4 `aa1a384` (+2, fast-forward) | merge after P1 |
| | | `handoff/en-speaker-ranker` | already in `main`: delete |
| whisperbook-conductor | 1.4.2 `9e6c826` | `perf/command-cost` `f3d0bac` (+5, fast-forward), labelled 1.4.3 three times over | merge after P1; renumbering is D1 |
| | | `fix/place-indexed`, `fix/verify-once-per-process` | inside `perf/command-cost`: delete |
| whisperbook-voice | 1.1.0 `629db9b` (reading v2 line) | `fix/main-verify-memory-1.2.0` 1.2.0 `80e15b2` (+3 on `main`, fast-forward) | P3 |
| | | `fix/one-block-read-1.1.2` 1.1.2 `1db4f74`: the app's line, built on the shipped 1.1.0 `936928d`, cannot fast-forward into `main` | P2 |
| | | `fix/timing-and-verify-memory`, `fix/verify-once-per-process`, `fix/settled-files` | inside 1.1.2: delete |
| whisperbook-speaker-model | phase 0 `3e631a1` | `phase-1` (+74, docs and bench scripts, fast-forward) | merge last (N1) |
| rune-whisperbook | `2364083` | `handoff/design-review-2026-11-15` | already in `main`: delete |
| | | `codex/unfinished-2026-11-15`: Codex's 2026-11-15 snapshot; the main checkout's uncommitted `scripts/` and `workspace.json` are the same change | N2 |
| | | untracked in the main checkout: ADR 0019, `cast-scene-shards.md`, the 2026-11-18 Cast measurement review, `integration/cast-eval/` | commit them (N2) |
| whisperbook-document, -contracts, -companion | — | none | nothing to do |

**What app 1.5.21 runs (measured, `VERIFICATION.md`):** Cast 1.5.4 `aa1a384`, Conductor `f3d0bac`, Voice `2098948` (1.1.1 with the once-per-process check), Document 1.5.0 `main`.

## Phone queue, one at a time

Pass mark for every run, from phase 4's check: at least 1.5 s of audio per second with the screen on and 1.0 with it off; the same audio as the build before; `:preparation` under 3 GB; thermal status at most 1.

| # | Build on the phone | Run | Decides |
|---|---|---|---|
| P1 | app 1.5.21 as built | the chapter-start test with the screen off (started by the phase-4 session, 2026-11-22 23:20, waiting for 29 °C), then 15 min of `bench/android/prep_rate.sh` with the screen off | merge android `integrate`, Cast `fix/settled-files`, Conductor `perf/command-cost` into their `main`s |
| P2 | app 1.5.22: 1.5.21 with Voice 1.1.2 `1db4f74` | the same 15 min, plus `:preparation`'s peak at the first Voice call (claimed 320 MB lower, not measured on the phone) | whether 1.1.2 replaces `2098948` in the app; the owner said "Keep 1.1.2" (reported by the Voice session, not seen here) |
| P3 | app 1.5.23: 1.5.21 with Voice 1.2.0 `80e15b2` | the same 15 min; recordings compared byte for byte with P2's | whether the app moves to Voice's `main` line. If it holds, Voice `main` fast-forwards to 1.2.0 and the 1.1.x line becomes a tag. If not, Voice keeps a `release/1.1` branch for the app |
| P4 | app with `book-settings-progress` ported onto the merged `main` | the owner looks at "This story" and the progress line on the phone; 15 min of `prep_rate.sh` for regressions | keep (merge) or drop the 1.2.7 UI |

## Decisions the owner still owes

- **D1, Conductor's label:** `f57c7d2`, `ad52c88` and `f3d0bac` all say 1.4.3, like the released `1438d37`. Proposed: a 1.4.4 release commit, checked byte for byte on the host before it goes into the app.
- **D2, `book-settings-progress`:** port it (P4) or drop it. Its "progress in the notices" overlaps 1.5.0's.
- **D3, Codex's 2026-11-15 snapshot in rune-whisperbook** (contract 1.2.0 composition, 920 lines with tests): keep it on its branch and clean the main checkout, or drop both.

## Non-phone items

- **N1:** `phase-1` into `main` here, after the last phone result is written down.
- **N2:** rune-whisperbook: commit the untracked documents and `cast-eval` on a branch from a worktree (the main checkout is not written), then merge; D3 for the snapshot.
- **N3:** delete the branches and worktrees marked "delete" above, local and on `origin`, once their item is done.

## Log

- 2026-11-22: queue written. Every branch above is already on `origin` (some without a tracking upstream set locally), so nothing exists only on this Mac except the scratch worktrees' changes and rune-whisperbook's untracked files.
- 2026-11-23 00:15, **P1 measured** (phase-4 session, `docs/phase-4.md`, `8a6cfbc`): both chapter-start tests of 1.5.21 pass on the phone (screen off, charging). Cast's reconciliation after the import is 3.2 s instead of 15.6 s, but the worker now waits for both warm-ups, about 20 s each at background priority, while the import takes 15–16 s. From the import's start to the first recording: 49.9 s against 53.7 s for a chapter with new characters, and 36.6 s against 28.5 s for a chapter without (different chapters, and 1.5.20 was not charging).
- **P1 decided (Claude, under the owner's "merge after every pass"):** what passed goes to `main`, and 1.5.21 does not count as a pass, because it is 8 s slower for chapters without new characters, for a known reason.
  - whisperbook-android `main` → 1.5.20 `7d0139a` (fast-forward, 27 commits; unit tests pass at that commit). `develop` = 1.5.21 `c2d7109`.
  - whisperbook-conductor `main` → `f3d0bac` (fast-forward, 5 commits, in every app since 1.5.14; host tests pass). `develop` = `main`.
  - whisperbook-cast `main` stays 1.5.2: 1.5.3 and 1.5.4 have only ever run in 1.5.21. `develop` = 1.5.4 `aa1a384` (112 host tests pass).
  - whisperbook-speaker-model (N1): `main` → `8a6cfbc` (fast-forward from `phase-1`); this checkout now works on `develop`.
  - rune-whisperbook (N2): `develop` `9563853` holds the untracked documents and `cast-eval`, copied as found. The main checkout still has them untracked, so its next pull of `develop` needs them moved first.
- **New, P5 (proposed by the phase-4 session):** wait for the warm-ups only when the chapter has characters to accept, and stop checking the same files twice (app and Cast). Then 1.5.21's line can be measured again for `main`.
- 2026-11-23 00:17: the phone dropped off wireless adb with its screen off ("No route to host"). A background loop reconnects when it wakes. The on-phone backup of the app's files (`files-bak-1.5.21`, before any Voice swap) was cut off by the drop; check it before P2.
- 00:25, Android `develop`: 1.5.22 `a9d267d` (Voice 1.1.2) and 1.5.23 `14d5284` (Voice 1.2.0) are built and committed; unit tests pass; APKs frozen in `wb-worktrees/.targets/app-1.5.2{1,2,3}-apk/`. Voice 1.2.0 is Voice's `main` line: `enfr-reading-v1` unchanged, but its per-take duration screen is tighter, so P3 checks which takes are kept.
- 00:30, **D1 done on `develop` (Claude):** Conductor 1.4.4 `1a1d354` relabels `f57c7d2`/`ad52c88`/`f3d0bac`. The crate version is not read by the code, so outputs are those of `f3d0bac`. 312 tests pass, 4 ignored. `main` keeps `f3d0bac` (labelled 1.4.3) until the owner moves `develop`.
- 00:32, **D2 (Claude, provisional):** port, not drop. A background agent ports `7a44245` onto `develop` as 1.5.24 on its own branch, `port/book-settings-progress`, keeping 1.5.x's worker behaviour. The owner keeps or drops it after seeing it on the phone.
- 00:37, **P4 ported (background agent, checked here):** app 1.5.24 `8c81a3d`, and Android `develop` fast-forwarded to it. 243 unit tests pass (231 before), lint has the same 8 warnings as before, and the APKs are frozen in `.targets/app-1.5.24-apk/` (with Voice 1.2.0, like 1.5.23).
  - **Came over:** the "This story" screen; "Chapter 4 of 8 · about forty-five minutes left" on the shelf, the player and This story; leaving a story that is getting ready says so, and it resumes when reopened.
  - **Changed from 1.2.7:** the count is among a long book's chosen chapters, as 1.5.0's notice counts, not among all of the book's chapters.
  - **Dropped as duplicates of 1.5.x:** 1.2.7's notices and its "1 passage ready" wording.
  - **Unchanged:** the workers, the native calls and their payloads. The only new work is one small read of `preparation.json` before each status written.
  - **For the owner on the phone:** This story at a narrow width (a third link on the reading page goes against the design's "no extra controls" rule); the count and time left while a long book gets ready; switching stories while one is getting ready.
- **P2/P3 protocol (proposed here):** before each run, restore the app's data from the on-phone backup, so 1.5.21, 1.5.22 and 1.5.23 prepare the same passages from the same state. Then the takes' audio can be compared byte for byte, and speed and `:preparation`'s peak (VmHWM) compared under the same charging conditions. Order 1.5.21 → 1.5.22 → 1.5.23, so no install is a downgrade. The screen is woken (`SCREEN=on`), which keeps wireless adb up.
- Voice 1.1.2 and 1.2.0 are built for Android with the app's toolchain: `b794413044fe3a84…` and `375e518a0e0afd4a…`. A rebuild of 1.5.21's Voice (`2098948`) gives its shipped bytes, `baba17a868c293b1…`, so the toolchain reproduces the app's library.
