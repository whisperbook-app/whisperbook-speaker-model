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
- **D4, the app and Cast checking the same files:** each verifies the bytes it reads, so letting one read serve both means trusting the other's check (contract decision; see P5 and the chapter 18 runs).
- **D5, Android `develop` (1.5.27) into `main` (1.5.20):** both kinds of chapter are now measured from the same data.
  - At chapter 18, with no new character, `develop` is 2–3 s slower to the first take: 19.6–20.0 s from the import's end against 17.4–17.7 s, in both orders.
  - At chapter 19, with new characters, it is **10.9 s quicker**: 40.1 s against 50.4 s. Cast's reconciliation takes 5.3 s warm against 20.1 s cold.
  - Same audio at both. In this book, chapters 13 to 17 and 19 brought new characters; 12 and 18 did not (P1, P5, P8).
  - **Decided (owner, "Yes, merge develop", 2026-11-23 14:26):** done, see the log.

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
- 03:20, **the phone back on adb:** the reconnect loop never got it back, though the phone answered ping and its adb port all along. The Mac's adb server was stuck; `adb kill-server` and one `adb connect` fixed it. A reconnect loop has to restart the server.
- **The A/B script's restore was quoted wrong, and so was the backup command in its header.** `adb shell` joins its arguments into one remote line, so `run-as … sh -c '…; …'` was split at `;` and the rest ran as the shell user, outside the app's directory. Fixed before any restore ran (`bench/android/queue_ab.sh`). For the same reason, the cut-off `files-bak-1.5.21` had never been written. The backup was then made with the app stopped: 7.0 GB, 107,555 entries in both copies.
- 03:21–06:18, **P2/P3 measured** (screen woken, charging at 100 %, 15 min each, every build started from the same copy of the app's data; out dirs `work/merge-queue/ab-*` and `rev-*`):

  | Build (Voice) | From 31 °C, newest first | Forward order, from 27.7 / 33.9 / 33.9 °C | `voice.prepare` + `voice.synthesize` + `voice.timing` per take |
  |---|---|---|---|
  | 1.5.21 (1.1.1 `2098948`) | 1.38 s of audio per second, 334 takes | 1.54, 379 | 0.15 + 1.48 + 0.085 s |
  | 1.5.22 (1.1.2 `1db4f74`) | 1.40, 337 takes | 1.26, 296 | 0.15 + 1.47 + 0.084 s |
  | 1.5.23 (1.2.0 `80e15b2`) | 1.21, 275 takes | 1.10, 248 | 0.57 + 1.96 + 0.022 s |

  - **Same audio:** every utterance two builds both recorded has byte-identical audio (334 of 334, 275 of 275, 296 of 296, 248 of 248).
  - **No take thrown away:** each build made one `voice.synthesize` and one `voice.timing` call per recording, and the logs have no rejection, so 1.2.0's tighter duration screen flagged nothing here. The sets of utterances differ because two workers interleave and a slower build gets less far.
  - **The forward order is not a speed comparison.** 1.5.21 ran first on a cool phone: its first third ran at 34 °C with the big cores at 2.9 GHz, against 38 °C and 2.35 GHz for 1.5.22's. Hence the second run in reverse order, all from 31 °C. 1.2.0 is 12 % slower in both orders, from its own calls.
  - **Memory:** `:preparation`'s peak is 1.64 to 1.71 GB, with thermal status at most 1. At its first plateau, 1.1.2 holds 861 MB against 871 MB for 1.1.1, so the 320 MB claimed on the host does not show on the phone. 1.2.0's peak is about 55 MB lower.
  - **Pass mark:** none of the builds reaches 1.5 s/s while charging from 31 °C, and they were not measured on battery (deferred). This A/B decides between libraries, not the pass mark.
- **P2 decided (Claude, "merge after every pass"):** 1.1.2 passes against 1.1.1: same audio, same speed, same memory, and it adds the settled-file rule and the one-block read. It is the app's Voice.
  - whisperbook-voice: **`release/1.1` = `1db4f74`** (1.1.2, pushed). It is the app's line. It cannot fast-forward into `main`, which is the reading v2 line.
  - whisperbook-android: the pass is on 1.5.21's code, which P1 kept off `main`, so it stays on `develop` until 1.5.21's line goes to `main` (P5).
- **P3 decided (Claude):** 1.2.0 does not hold, 12 % slower. Voice `main` stays `629db9b`, and `fix/main-verify-memory-1.2.0` stays on its branch. Android `develop` goes back to 1.1.2: **1.5.25 `32f9cf0`** (1.5.24 with 1.5.22's Voice library, `b794413044fe3a84…`; 243 unit tests pass; APKs in `.targets/app-1.5.25-apk/`).
- **New, P6 (proposed):** find where 1.2.0's extra 0.85 s per take goes (`voice.prepare` 0.57 s against 0.15, `voice.synthesize` 1.96 against 1.48), on the host, before the app moves to Voice's `main` line.
- **N3, more to delete:** Voice `fix/one-block-read-1.1.2`, `fix/timing-and-verify-memory`, `fix/verify-once-per-process` and `fix/settled-files` are all in `release/1.1`.
- 06:38–06:54, **P4's run for regressions measured** (`work/merge-queue/p4-1.5.25`, same data, from 31 °C, charging): app 1.5.25, which is the ported 1.2.7 UI with Voice 1.1.2, prepares at 1.38 s of audio per second, against 1.40 for 1.5.22 and 1.38 for 1.5.21. 330 of 330 shared utterances have byte-identical audio with 1.5.22's. Peak 1.65 GB, thermal status at most 1. Its per-call times are those of 1.5.22 (`voice.synthesize` 1.49 s, `voice.prepare` 0.15 s). The extra read of `preparation.json` costs nothing measurable.
  - **Still the owner's:** keep or drop the UI after seeing it on the phone (D2). 1.5.25 is installed, with the data this run left. Look at This story at a narrow width, the count and time left while a long book gets ready, and switching stories while one is getting ready.
  - The phone keeps the A/B's copy of the app's data (`bak-ab`, 7.0 GB in the app's own directory) for P5's A/B. Uninstalling the app deletes it.
- **Where the queue stands, 06:55:** every run that can be made while the phone charges is done.
  - **Waiting on the owner:** P5's go-ahead, P6's go-ahead, D2 (the UI on the phone), D3 (Codex's snapshot), N3 (deletions), and unplugging the phone for the battery runs.
  - **`develop` against `main`:**
    - Android: `develop` 1.5.25 `32f9cf0`, `main` 1.5.20.
    - Cast: `develop` 1.5.4, `main` 1.5.2.
    - Conductor: `develop` 1.4.4 `1a1d354`, `main` `f3d0bac`.
    - Voice: `release/1.1` `1db4f74` is the app's line; `main` `629db9b`.
    - rune-whisperbook: `develop` `9563853`.
    - This repository: `develop`, `main` `8a6cfbc`.
- **P5 built (Claude, the owner's "Yes, do P5"):** app 1.5.26 `0caa539` on `perf/warm-ups-on-demand` (whisperbook-android, from `develop` 1.5.25, pushed; APKs in `.targets/app-1.5.26-apk/`).
  - **What it does:** the two warm-ups still start beside the import, but the worker no longer waits for them once the chapter is attributed. It waits only before accepting new characters, the step that reads what both warm (`WarmUps`).
  - **What it doesn't:** the other half of P5, the app and Cast checking the same files. Each verifies the bytes it reads itself, so removing one means trusting the other's check. **That is a contract decision for the owner (D4)**, best taken once the first half is measured.
  - **Tests:** 248 unit tests pass (5 new). Lint has 0 errors; its 15 warnings are all in files P5 does not touch.
  - **Phone protocol (proposed):** the chapter-start test, `TEST=…ChapterHandoverAcceptanceTest` through `queue_ab.sh`, at the next two unattributed chapters, for 1.5.25 then 1.5.26.
    - Each build starts from the `bak-ab` copy, so both meet the same chapters: chapters 14 and 15 after P1's 12 and 13.
    - Each run starts at 31 °C. `bench/android/chapter_start.py` gives where each start went; it reproduces P1's hand-written numbers for chapters 12 and 13.
    - Pass mark: with no new character, 1.5.26 is quicker than 1.5.25; with new characters, it is no slower.
  - **10:05, not run yet:** the phone is unplugged (87 %) and the owner is using it, so the runs wait for the owner's go-ahead. They take over the screen for about 30 minutes.
- 10:04–10:24, **P5 measured, part 1** (the owner's "Yes, run it now"; screen woken, **on battery**, 86 to 83 %; each run from 31 °C; 1.5.25 and 1.5.26 each started from the same copy of the app's data, so both met chapters 14 and 15; `work/merge-queue/p5-*`, `p5-chapter-start.txt`):

  | Seconds from the import's start | Ch. 14, 1.5.25 | Ch. 14, 1.5.26 | Ch. 15, 1.5.25 | Ch. 15, 1.5.26 |
  |---|---|---|---|---|
  | The import ends | 16.8 | 14.7 | 19.4 | 18.9 |
  | The worker goes on | 23.5 (after both warm-ups) | **15.9** | 23.9 | **19.4** |
  | It waits for the warm-ups before accepting characters | (included above) | 4.8 s | (included above) | 1.8 s |
  | `cast.reconcile` | 3.8 s | 3.8 s | 4.6 s | 4.5 s |
  | **First take** | **52.2** | **49.3** | **69.7** | **67.3** |
  | From the import's end to the first take | 35.4 s | 34.6 s | 50.3 s | 48.4 s |

  - **Both chapters brought new characters,** so the case P5 is for, a chapter with none, is not measured yet.
  - **With new characters, 1.5.26 is no slower:** 0.8 and 1.9 s quicker from the import's end. It reads the saved book while the warm-ups finish, then waits for what is left. The reconciliation stays warm (3.8 and 4.5 s against 3.8 and 4.6 s).
  - **Not decided:** `develop` stays at 1.5.25 until a chapter with no new character is measured.
  - **Next (prepared, `scratchpad/p5-next.sh`):** chapter by chapter from here, back up, run 1.5.26, and at the first chapter with no new character, restore and run 1.5.25 at the same one. That needs the phone again, for about 10 minutes a chapter.
- 10:25, the phone's `bak-ab` now holds the state after chapter 15 (107,629 entries in both copies), in place of the state after chapter 13. 1.5.26 is installed. The phone was handed back at 82 %.
- 10:26–10:56, **P5 measured, part 2** (the owner's second "Yes, run it now"; on battery, 81 to 76 %; each run from 31 °C):
  - 1.5.26 ran chapter by chapter from the state after chapter 15. Chapters 16 and 17 brought new characters: 68.5 and 62.0 s to the first take, waiting 2.6 and 7.2 s for the warm-ups before accepting them. Neither has a 1.5.25 run beside it.
  - **Chapter 18 brought none.** 1.5.25 then ran it from the same copy of the data (after chapter 17):

  | Seconds from the import's start | 1.5.25 | 1.5.26 |
  |---|---|---|
  | The import ends | 17.4 | 14.5 |
  | The worker goes on | 26.2 (after both warm-ups) | **14.8** |
  | The closure warm-up ends | 25.1 | 23.7 |
  | **First take** | **41.0** | **35.2** |
  | From the import's end to the first take | 23.7 s | **20.7 s** |

  - **Why only 3.0 s:** the closure warm-up takes 23.7 s at background priority and ends 9 s after the import. 1.5.26's first check after its plan, the next part's grants, waited 6.0 s for it through `GrantDiscovery`'s lock.
- **P5 decided (Claude), for `develop`:** 1.5.26 passes the mark. It is 3.0 s quicker from the import's end with no new character, and no slower with new characters (chapters 14, 15). Android **`develop` → 1.5.26 `0caa539`** (fast-forward, pushed).
- **Still open for `main`:** 1.5.20 has not run at the same chapter. Its chapter 10 (no new character, unpaired) took 13.7 s from the import's end, against 20.7 s here, so the 1.5.21 line may still lose against it.
- **P5, continued: app 1.5.27 `6752056`** on the same branch (pushed; APKs in `.targets/app-1.5.27-apk/`). Once the import has ended, the warm-ups still running get normal priority back (`WarmUps.hurry()`): the import no longer needs the cores, and the worker waits on them.
  - 250 unit tests pass (2 new). Lint is unchanged.
  - **Proposed run:** chapter 18 from the phone's `bak-ab` (the state after chapter 17, 107,705 entries): 1.5.20 (downgrade; the `main` question), then 1.5.26, then 1.5.27. About 25 minutes.
- 12:35–12:55, **chapter 18 measured for 1.5.20, 1.5.26 and 1.5.27** (the owner's third "Yes, run it now"). The phone was on battery, 64 to 59 %, with the screen woken. Each run started from 31 °C and from the same `bak-ab` copy. The three builds ran in order and then in reverse, so a phone warming from run to run favours neither; thermal status stayed 0. Wireless debugging had moved to port 45717 and was found again through mDNS (`dns-sd`). Runs are in `work/merge-queue/ch18-*` and `ch18r-*`.

  | Chapter 18, no new character (forward / reverse) | 1.5.20 (`main`) | 1.5.26 | 1.5.27 |
  |---|---|---|---|
  | The import ends, s from its start | 15.9 / 15.3 | 15.3 / 14.8 | 14.8 / 14.8 |
  | The worker goes on | 19.1 / 18.9 (after its closure warm-up) | 16.1 / 16.0 | 15.9 / 16.0 |
  | The closure warm-up takes | 19.1 / 18.9 s | 23.3 / 24.4 s | 23.2 / 22.5 s |
  | The worker's first closure check (waits on `GrantDiscovery`'s lock) | 0.2 / 0.2 s | 4.2 / 5.3 s | 3.8 / 3.2 s |
  | **First take** | **33.6 / 32.9** | 35.6 / 35.8 | 34.8 / 34.5 |
  | **From the import's end to the first take** | **17.7 / 17.7 s** | 20.3 / 21.0 s | 20.0 / 19.7 s |
  | `:preparation`'s peak | 1.33 / 1.38 GB | 2.13 / 2.12 GB | 2.13 / 2.13 GB |

  - **Same audio:** all six takes are byte-identical to 1.5.20's first.
  - **1.5.27 against 1.5.26:** 0.3 and 1.3 s quicker from the import's end, quicker in both orders. Its closure warm-up ends 7.7–8.4 s after the import, against 8.0–9.5 s. The gain is small because the priority was not the main cost.
  - **Why the 1.5.21 line is still 2.0–3.3 s behind `main` here:** in 1.5.20 the closure warm-up runs alone and takes 19 s. In the 1.5.21 line, Cast's warm-up runs beside it over the chapter's characters: the app checks 453 files and Cast reads 201 mention sets. The closure warm-up then takes 22.5–24.4 s. The worker's first check waits for it on the lock, 3.2–5.3 s against 0.2 s. The two warm-ups slowing each other is inferred from these times, not traced. It would explain why raising both after the import (1.5.27) gains little.
  - **`:preparation`'s peak at a chapter's start** is 0.8 GB higher in the 1.5.21 line, still under the 3 GB mark. The cause has not been checked.
  - **What the 1.5.21 line buys in exchange (P1, P5 part 1):** at a chapter with new characters, Cast's reconciliation after the import takes 3.2–4.6 s warm, against 15.6 s cold in 1.5.20 (P1, different chapters). 1.5.20 has not run a chapter with new characters from the same data as 1.5.26 or 1.5.27.
- **Decided (Claude), for `develop`:** 1.5.27 passes P5's mark against 1.5.26. It is quicker with no new character in both orders. With new characters it is not measured, but the worker waits for the warm-ups there anyway, so raising them can only shorten that wait (expected, not measured). Android **`develop` → 1.5.27 `6752056`** (fast-forward, pushed). It holds the same tree as the commit whose 250 unit tests passed. The phone is left on 1.5.27 with the data restored from `bak-ab` (the state after chapter 17), at 58 %.
- **For `main` (the owner's review, D5):** the 1.5.21 line is 2–3 s slower than 1.5.20 to the first take at a chapter with no new character. Measured, at one chapter, in both orders. At chapters with new characters it is expected to be several seconds quicker, from its warm reconciliation, but that has not been measured at the same chapter. P7 would settle both.
- **P7 (proposed):** start Cast's warm-up only once the closure warm-up has ended, rather than beside it. A chapter with no new character would then get 1.5.20's timing. At a chapter with new characters the accept step may wait longer for Cast, by an amount not known. Run it at chapter 18 against 1.5.20, and at a chapter with new characters against 1.5.20 and 1.5.27 from one copy of the data. That needs a phone backup from before such a chapter: `bak-ab` is after chapter 17, and chapter 19's kind is not known yet. The alternative, one read of those files serving both, is D4.
- 13:10, **P7 built (Claude, the owner's "Yes, build P7"):** app 1.5.28 `62a6539` on `perf/cast-warm-up-after-closure` (whisperbook-android, from `develop` 1.5.27, pushed; APKs in `.targets/app-1.5.28-apk/`).
  - **What it does:** `WarmUps` runs the closure check first and Cast's warm-up after it, and sets the priorities itself. Each warm-up runs at background priority. Once the import ends, `hurry()` raises only the one running, the closure check the worker's next check waits for. Cast's warm-up still starts at background priority, since a chapter with no new character never needs it. Before new characters are accepted, `await()` raises the one running and starts the rest at normal priority.
  - **Its native libraries are 1.5.27's:** Voice `b794413044fe3a84`, Cast `31e5111e864ec780`, Conductor `ac77abe469af103f`, Document `e4e7c41c658139f0`.
  - **Tests:** 253 unit tests pass. `WarmUpsTest` has 10 tests, 4 of them on the order and the priorities; it passed 5 more times on its own. Lint has 0 errors and 8 warnings, none in the changed files. 1.5.27's entry says 15; the difference was not looked into.
  - **Phone protocol (prepared, `scratchpad/p7-run.sh`, about 40 minutes):**
    - A, chapter 18 from `bak-ab`: 1.5.28, 1.5.20, then 1.5.28 again, so a phone warming from run to run favours neither.
    - B, from the state after chapter 18, chapter by chapter: back up, then run 1.5.28.
    - At the first chapter with new characters, restore that backup and run 1.5.27, 1.5.20, then 1.5.28 again. It stops after at most 3 chapters.
    - The state after chapter 17 is kept on the phone as `bak-ch17`. The phone has 110 GB free; each copy is 7 GB.
  - **Pass mark:**
    - At chapter 18, 1.5.28 is within 0.5 s of 1.5.20 from the import's end.
    - At the chapter with new characters, it is no slower than 1.5.27. That would decide D5 in favour of the 1.5.21 line.
    - If it is slower there, the trade-off stays the owner's, with numbers at both kinds of chapter.
- 13:10–13:54, **P7 measured: 1.5.28 fails** (the owner's "Yes, run it now"). The phone was on battery, 57 to 46 %, with the screen woken. Each run started from 31 °C and from `bak-ab`, the state after chapter 17. Runs are in `work/merge-queue/p7-*`.
  - **Both 1.5.28 runs at chapter 18 recorded nothing.** The `:preparation` process aborted about 11 s after the import ended. The test then waited its full 15 minutes for a first take and failed.
    - Abort message (both runs): `Scudo ERROR: internal map failure (error desc=Out of memory)`.
    - The abort came in `malloc`, from `libwhisperbook_cast.so`: `wb_cast_warm` → `reconcile_inputs` → `store::VerifiedInputs` → `serde_json` building a map. That is Cast's warm-up, which in 1.5.28 starts after the closure check, 4.8 s into it.
    - In the second before each abort, Android killed other apps' cached processes for memory pressure (13:11:57 and 13:38:16). So the phone really ran out of memory: the process grew by several GB within seconds, between two of the sampler's 10-second samples. Its last sample was 0.88 GB.
  - **1.5.20 between them passed:** 17.4 s from the import's end to the first take, against 17.7 s at 12:35 and 12:50.
  - **What differs from 1.5.27, where the same warm-up passed six times:** `warmCastReconcile` builds its request from the saved book and the window head when it starts. In 1.5.27 that is before the import has attributed chapter 18, with 201 mention sets. In 1.5.28 it is after, so chapter 18's mention sets are in it too. Which part of that input makes Cast's reading grow by gigabytes was not found. Reading Cast's `reconcile_inputs` and `validated_mentions` (develop `aa1a384`) did not settle it.
  - **The harness stopped and the phone was put back by hand.** The script was cancelled once it moved on to chapter 19 with 1.5.28 (`p7-1.5.28-next1` holds only its `ab.txt`). No app or test process was left running on the phone. It is back on 1.5.27 with the data restored from the state after chapter 17; `bak-ch17` became `bak-ab` again, and the state the failed runs left was discarded.
- **P7 decided (Claude):** 1.5.28 is not merged. `perf/cast-warm-up-after-closure` stays on `origin` unmerged; deleting it needs the owner's `discard` (N3). D5 is unchanged: no number at a chapter with new characters came out of P7.
- **New risk for `develop` (proposed check, P8):** at the chapter after 18, 1.5.27's warm-up runs before that chapter's import, on the state after chapter 18. That is close to the input 1.5.28 crashed on. If it crashes, `develop` stops preparing this book at chapter 19, which is worse than the 2–3 s at stake in D5.
  - **Run:** 1.5.27 at chapter 18 from `bak-ab`, then chapter 19 from the state it leaves (`CONTINUE=1`). `:preparation`'s memory is sampled every second around the warm-up. About 10 minutes, or 20 if it crashes, because the test then waits its 15 minutes.
  - **If it crashes,** also run 1.5.20 at chapter 19 from the same state, so `main` is known too. The cause then goes to Cast as a bug: a warm-up or reconciliation that exhausts the phone's memory on this book's state after chapter 18.
- 14:01–14:24, **P8 measured** (the owner's "Yes, run it now"). The phone was on battery, 45 to 40 %, with the screen woken. Each run started from 31 °C. `:preparation`'s memory was sampled every second, with a force-stop on any crash. Runs are in `work/merge-queue/p8-*`.
  - **1.5.27 does not crash at chapter 19.** Its Cast warm-up read the state after chapter 18 before the import, as feared, and ended normally (201 mention sets, ending 24.0 s after the import's start). `:preparation` stayed at 1.80 GB or less in the 1-second samples (VmHWM 2.12 GB), and no app crash was logged.
  - **Chapter 19 brought new characters.** 1.5.27 ran it from the state 1.5.27 left after chapter 18, backed up on the phone as `bak-ch18`. Then 1.5.20 ran it from the same copy: this is D5's missing half. P8 was approved for the crash case only, so this one 1.5.20 run is the single addition, made within the 15 minutes asked for. No reverse-order repeat was made. Both started at 30.9 °C skin.

  | Chapter 19, new characters | 1.5.20 (`main`) | 1.5.27 (`develop`) |
  |---|---|---|
  | The import ends, s from its start | 16.1 | 15.5 |
  | The worker goes on | 19.1 | 15.9 |
  | Waits for the warm-ups before accepting characters | — | 6.2 s |
  | `cast.reconcile` | 20.1 s (cold) | 5.3 s (warm) |
  | **First take** | **66.5** | **55.6** |
  | From the import's end to the first take | 50.4 s | **40.1 s** |
  | `:preparation`'s peak | 2.16 GB | 2.12 GB |

  - **Same audio:** byte-identical takes at chapter 19, and at chapter 18 against 1.5.20's.
  - **1.5.27 at chapter 18, again:** 19.6 s from the import's end, within the 19.7–20.0 s of 12:35 and 12:50.
  - **What this says about 1.5.28's crash:** the state after chapter 18 is not enough to make Cast's warm-up run out of memory. 1.5.27 read it cold and stayed under 2 GB. 1.5.20's cold reconciliation at chapter 19 read the same state plus chapter 19, and peaked at 2.16 GB. What differed in 1.5.28 was that the warm-up started after the import, while the worker's Conductor commands ran beside it. Why that exhausted memory is **not known**. It only matters to a design that starts Cast after an import; none is on any branch to merge.
  - The phone is left on 1.5.27, with the data restored from `bak-ab` (the state after chapter 17), at 40 %. `bak-ch18`, the state before chapter 19 (a chapter with new characters), stays on the phone for later A/Bs (7 GB; 103 GB free).
- **D5 is ready for the owner.** Measured from the same data:
  - `develop` loses 2–3 s at a chapter with no new character and gains 10.9 s at one with new characters.
  - In this book, 6 of the 8 chapters measured from chapter 12 on brought new characters.
  - **Proposed (Claude):** fast-forward android `main` to `develop` 1.5.27 `6752056`. Cast `main` would also move to `develop` 1.5.4 `aa1a384`, since 1.5.27 ships it. This waits for the owner's word, as the `develop` rule says.
- 14:26, **D5 decided (owner, "Yes, merge develop"), done:**
  - **whisperbook-android `main` → 1.5.27 `6752056`** (fast-forward, 7 commits, `7d0139a..6752056`, pushed). Its 250 unit tests pass at that commit, run again just before the merge.
  - **whisperbook-cast `main` → 1.5.4 `aa1a384`** (fast-forward, 2 commits, pushed). Its 112 host tests pass, 1 ignored.
  - **How:** each main checkout was first checked to be clean (`git status --porcelain` empty) and on `main`, then `git merge --ff-only develop`, as P1 did.
  - **What the app's `main` now ships, all from a `main` or release line:**
    - Cast 1.5.4 (Cast `main`).
    - Conductor `f3d0bac` (Conductor `main`, labelled 1.4.3; its `develop` 1.4.4 `1a1d354` is only the relabel, D1).
    - Voice 1.1.2 `1db4f74` (Voice `release/1.1`, P3).
    - Document 1.5.0 (`main`).
  - **D2 went in with it.** `develop` held the ported 1.2.7 UI (`8c81a3d`, 1.5.24), so Android `main` now has it too. The proposal before the owner's yes did not say so. The owner still decides D2 after seeing the UI on the phone. Dropping it would now be a revert commit on `main`, with a version bump, not a reset; nothing is force-pushed.
  - `main` and `develop` are now equal in both repositories.
  - **N3 grows:** these branches' commits are now all on their `main` and can be deleted with the owner's go-ahead:
    - Android: `integrate/long-book-1.5.1`, `port/book-settings-progress`, `perf/warm-ups-on-demand`, and the four branches already inside `integrate`.
    - Cast: `fix/settled-files`.
    - `perf/cast-warm-up-after-closure` (1.5.28, P7) is not merged; deleting it needs `discard`.
- 14:35, **D2 decided (owner, after looking at 1.5.27 on the phone): keep the ported UI**, "so far it looks good", with two remarks for new work on `develop`:
  - With several books, Settings is hidden: fix that, and split the app's settings from the current book's.
  - Preparation shows only text, so the reader does not notice it. It should get widgets that catch the eye, and not everything should use the same font and accent.
  - That work goes on a branch from `develop` as app 1.5.29. 1.5.28 is taken by P7's unmerged build.
- 15:05, **the owner's UI remarks built as app 1.5.29** `7540fad` on `ui/settings-and-preparation` (whisperbook-android, from `develop` 1.5.27, pushed; APKs in `.targets/app-1.5.29-apk/`). Details are in its `VERIFICATION.md` entry.
  - **Settings:** a button at the top of "Your stories", so no shelf can push it out of sight. Two tabs, **This story** and **App**; switching keeps the way back.
  - **Preparation:** a card in a work hue of its own. A ring fills with the count in figures, beside a pulsing "Getting ready", the step and the time left. The interface is set in the sans with tabular figures, and the book stays in the serif.
  - **Voices:** the ten Supertonic presets are named Claire, Maya, Elise, Lucie, Nora, Hugo, Adrian, Simon, Marc and Leon. Each is described from measurements of the owner's book on the phone: pitch per preset, 172–219 Hz for F1–F5 and 93–124 Hz for M1–M5, and pace.
  - **Checks:** 265 unit tests pass; lint has 0 errors and the same 8 warnings. Seen on the emulator, by day and by night, through the debug preview; three defects were found there and fixed.
  - **Not yet:** seen on the phone with a real book. `develop` moves to it after the owner looks.
- **The owner's third question, answered from the code (measured, not changed):** voices are not chosen by gender.
  - `voice.suggest` (whisperbook-voice, the same on `release/1.1`) gives the storyteller preset 0, a female voice measured at 190 Hz. It gives characters presets 1–9 in turn, by candidate id.
  - Cast's candidates carry no gender. Cast reads he/she only to attribute speech.
  - So the male first-person narrator of *Nine Princes in Amber* gets a female voice.
  - **Proposed as its own piece of work:** Cast records each character's gender from its evidence, and the narrator's. Voice then suggests F presets for women and M presets for men.
- 14:56, **1.5.29 installed on the phone** (the owner's "Yes, install it"; over 1.5.27, data kept: the state after chapter 17). It opened with no crash logged.
  - On the first screen, Settings is at the top right and "Add a story" at the head of the shelf, with the interface in the sans.
  - No preparation was running, so the card did not show.
  - **Seen, not changed:** the drawn cover breaks a long word mid-word ("Chronicl / es of Amber"). That was there before 1.5.29.
  - The shelf also holds test imports from earlier measurements ("Large PDF import measurement <id>"). Archiving them is the owner's call.
- 15:10, **1.5.30** `96033c9` on `ui/settings-and-preparation` (the owner's "Yes, fix it"):
  - The drawn cover sets its title as large as fits, 17 down to 11 dp, so no word is split. With a ribbon, the title starts below it.
  - 267 unit tests pass; lint is unchanged.
  - Installed on the phone over 1.5.29, with the data kept. The Amber cover reads "Chronicles / of Amber, / The - Roger / Zelazny", and no crash was logged.
  - `develop` still waits for the owner's look at the 1.5.29/1.5.30 screens.
- 15:15, **the owner passed 1.5.29/1.5.30 ("Yes, move develop"):** Android **`develop` → 1.5.30 `96033c9`** (fast-forward from 1.5.27 `6752056`, 2 commits, pushed). Its 267 unit tests passed at that commit just before.
  - Android `main` stays 1.5.27 until the owner's next develop→main review.
  - N3: `ui/settings-and-preparation` is now inside `develop`, so it can be deleted once it reaches `main`.
- 15:50, **voices by gender built** (the owner's third question, as its own piece of work; a side session of this queue). One branch `feature/gendered-voices` in each of five repositories, from their `develop` (Voice from `release/1.1`, contracts from `main`), all pushed:
  - **whisperbook-contracts** `62dc49e`: `cast.candidate_gender.v1`.
    - cast_candidates version 2 gives each candidate a `gender` (female, male or unknown) and the book a `storyteller_gender`, from the book's own text only.
    - voice_library version 2 gives each voice a `gender`.
    - `protocol.md`, "Voices by gender", states the `voice.suggest` rule; 3,215 checks pass.
  - **whisperbook-cast** 1.6.0 `f901562`: `cast.reconcile` emits version 2 under the feature. 132 tests pass.
  - **whisperbook-voice** 1.1.3 `9eb613c` (on `release/1.1`): the storyteller takes the first voice of their gender, else preset 0 as before; women and men take voices of their own gender in turn. With no gender known, the output is 1.1.2's byte for byte. 70 tests pass.
  - **whisperbook-conductor** 1.4.5 `1463008`: accepts both version-2 artifacts, a window book included. 314 tests pass.
  - **whisperbook-android** 1.5.31 `74736f6` (code 55, on `develop` 1.5.30):
    - The library states Supertonic 0–4 female and 5–9 male; Piper's voices are unknown.
    - The app's own Cast is asked for genders; an import offloaded to a companion keeps version 1.
    - The listener's own voice choices still win.
    - 271 unit tests pass and lint is unchanged. APKs are in `.targets/app-1.5.31-apk/`.
  - **Measured on the host** with Cast's and Voice's CLIs, on a copy of the Amber book (10 chapters; its text stayed in a scratch folder):
    - **Before:** the storyteller had preset 0 (female). Random was on female presets in 3 of 6 chapters, and Flora on male ones in 3 of 4.
    - **After:** the storyteller is `male`, on preset 5. The seven male leads are on M presets and Flora, Deirdre and Moire on F presets, in every chapter.
    - On 87 LitBank excerpts, 3 storytellers are gendered, all male first-person narrators. No third-person excerpt gets one.
  - **Not done:**
    - The phone run: `bench/android/queue_ab.sh`, 1.5.30 against 1.5.31 at a chapter start on the Amber book, needs the owner's go-ahead.
    - Nothing is merged.
    - Books already prepared keep their voices.
  - **Proposed follow-ups:**
    - Measure Piper's two French voices and state their genders.
    - Give a character one voice across chapters: whole-book mode binds each chapter's candidate separately.
- 16:35, **voices by gender on the phone** (the owner's "Yes, run on phone"; 16:20–16:35; the queue's session was idle and no run was going):
  - **Before**, read from the phone without changing it: the queue's measured copy of the Amber PDF (`ab1213a8`, 1.5.x). The storyteller is on preset 0, and each of 20 leads is on female presets in 30–62 % of their chapters, men and women alike.
  - **A fresh import** under 1.5.31 (50 s, 201 chapters, ranker profile): `storyteller_gender` `male`, and all 20 leads with the right gender. Cast's reconcile took 3.06 s, gender pass included (3.2 s for 1.5.21's, without it).
  - **The first preparation under 1.5.31 failed:** `Schema envelope mismatch`. The app referenced every artifact it writes as version 1, so the version-2 voice library got a version-1 reference. **Fixed in 1.5.32** `91bcfdf` (the version the JSON states; 272 unit tests).
  - **Under 1.5.32**, two minutes of preparation pass (8 passages, 18.2 s of audio). The storyteller is on preset 5 (Hugo), the 12 male leads on M presets and the 8 female leads on F presets in every chapter, and the newest recordings use preset 5.
  - **Afterwards:**
    - The app's data was backed up before the run and put back after it (117,479 files, equal in names and sizes). 1.5.30 is reinstalled from the APK that was installed. The phone is as it was: the owner's current book and the measured book `ab1213a8`.
    - At the owner's word ("you can delete the parsed books if we dont need them"), three import-measurement copies are **archived**: `611af07b`, `69e9157c`, `98cd11e4`. The app has no hard delete, so they can be restored from the shelf and their space is not freed.
    - Kept: `ab1213a8` (used by `prep_rate.sh`) and `e09618f7` (an older 36-chapter import under the book's own name).
    - The app's folder still holds the queue's older backups `bak-ab` and `bak-ch18`, about 7 GB each. They are not this session's, so they were left alone.
  - APKs: `.targets/app-1.5.32-apk/`. Nothing is merged.
- **Gendered voices** (side session, the owner's question 3): Cast 1.6.0 `f901562`, Voice 1.1.3 `9eb613c`, Conductor 1.4.5 `1463008`, contracts `62dc49e` and Android `91bcfdf` (1.5.32) are on `feature/gendered-voices` in each repo. All are pushed and none is merged.
  - Per that session's report, a fresh Amber import under 1.5.32 on the phone puts the male narrator on preset 5, and all 20 leads it checked are on presets of their gender. It found and fixed a bug in 1.5.31 on the phone.
  - The phone went back to 1.5.30 with its data restored, and three test copies of Amber were archived.
  - Not yet decided by the owner.
- 17:49, **Delete in place of Archive** (the owner's "add delete option instead of archive"; side session): Android 1.5.33 `6492189` and Conductor 1.4.6 `a27fd50`, each on `feature/delete-book` from `develop`.
  - **App:** Settings → Your library gives each book Delete, behind a dialog saying it cannot be undone and frees space. Archived books stay listed (tap restores, Delete deletes). The toggle shows only when an archived book exists.
  - **Conductor:** `forget_book` removes one book's rows and receipts. `referenced_digests` lists what the remaining rows name. Both are advertised as `conductor.forget_book.v1`.
  - **The sweep:** after a delete, store objects that nothing remaining names are removed. It follows JSON refs and spares models, other books, archived books, sessions, imports and the companion cache. It skips objects younger than 15 min and never runs during a preparation, import or model setup.
  - README no longer says there is no destructive collection.
- 18:00–18:45, **on the phone** (the owner's "Yes, run on phone" in that session, with a backup since removed at the owner's "Yes, remove it"):
  - 1.5.34 `2fe1d1f` deleted only the three archived Amber test copies (`611af07b`, `69e9157c`, `98cd11e4`). No other book was archived.
  - The store went from 7.08 GB to 3.49 GB (121,870 → 27,323 objects), and the library from 7.6 GB to 3.8 GB.
  - Most of what went (3.41 GB) was 0.2 s PCM chunks that `voice.synthesize` saved as separate objects and no take names.
  - 1.5.35 `3d932c6` added a read-only check: the four remaining books (`e09618f7`, `41f052f4`, `ab1213a8`, `e16ada25`) open. The current book built its queue and played 3.2 s in a standalone player at volume 0. The app's own player was not started, and nothing was heard.
  - The phone now runs 1.5.35.
- **Voice 1.1.4** `12d1587` on `fix/no-chunk-objects` (one commit on `release/1.1`, pushed, not merged): `voice.synthesize` no longer saves each 0.2 s chunk. Per its session, chunks were 45.6% of a chapter's Voice bytes on the host, and its tests pass. The phone keeps writing chunks until an APK with this Voice is installed.
- 18:56, **the owner's "Yes, merge it":** fast-forward, pushed:
  - **Conductor `develop` → 1.4.6 `a27fd50`** (from 1.4.4 `1a1d354`, 1 commit).
  - **Android `develop` → 1.5.35 `3d932c6`** (from 1.5.30 `96033c9`, 3 commits). Android `develop` is what the phone runs.
  - `main` is unchanged in both: Android 1.5.27, Conductor `f3d0bac`.
  - **`feature/gendered-voices` now lags:** its Android 1.5.31/1.5.32 and Conductor 1.4.5 are below `develop`. Bringing it in needs a rebase with new numbers (Android 1.5.36+, Conductor 1.4.7) and small text conflicts in README and VERIFICATION.
  - N3: `feature/delete-book` (Android, Conductor) is inside `develop` and can go once it reaches `main`.
- 19:15, **Voice 1.1.4 on the phone** (chunk-fix session): Android **1.5.36** `2e75e2a` on `fix/voice-1.1.4-no-chunks` (one commit on `develop` 1.5.35, pushed, not merged) was installed over 1.5.35 with the data kept.
  - The phone now runs Voice 1.1.4. Its store is unchanged: 27,320 objects, none of them the chunk size.
  - No preparation has run since, so the fix is not yet confirmed on the phone.
- 19:35, **gendered voices replayed on `develop`** (the owner's "rebase gendered voices onto develop"). The old branches are left as they were and the new ones are pushed; a rebase in place would have needed a force push.
  - **Conductor** `feature/gendered-voices-rebased` **1.4.7** `ea3bba8`: 1.4.5's change on `develop` 1.4.6, one commit. Only the version lines conflicted. A 1.4.7 release note was added to the README. 320 host tests pass, 4 ignored.
  - **Android** `feature/gendered-voices-rebased` **1.5.37** `44530b3` and **1.5.38** `d49b258` (were 1.5.31/1.5.32), two commits on `develop` 1.5.35. 1.5.36 is taken by the chunk fix.
    - Only `VERIFICATION.md` and the version conflicted. The code merged beside Delete's.
    - 284 unit tests pass. Lint has 0 errors and 15 warnings: 1.5.30's 8 plus 7 online version checks.
    - The APKs carry Conductor 1.4.7 `1739c955`, Cast 1.6.0, Voice 1.1.3 and Document 1.5.0. They are signed with the queue key `d296b24a` and frozen in `.targets/app-1.5.38-apk/`.
  - **Not rebased:** Cast `f901562`, Voice `9eb613c` and contracts `62dc49e`. Their bases have not moved.
  - **Not run** on the phone or the emulator.
  - **Voice:** 1.5.38 carries Voice 1.1.3, which still writes the 0.2 s chunks. Joining it with 1.5.36 needs a Voice with both 1.1.3's genders and 1.1.4's single store.
  - **N3:** the old `feature/gendered-voices` branches (Android `91bcfdf`, Conductor `1463008`) are superseded but unmerged. Deleting them needs `discard`.
- 19:45, **Voice's gender change and chunk fix combined** (the owner's "Yes, combine them"):
  - **Voice 1.1.5** `4660917` on `feature/gendered-voices-rebased`: 1.1.3's change replayed on 1.1.4 (`fix/no-chunk-objects`), pushed.
    - 70 host tests pass, 7 ignored, the 5 gender tests among them.
    - Its storage test (30 synthetic passages, macOS `say`) stores no chunk objects.
  - **Android 1.5.39** `fdcfc0a` on `feature/gendered-voices-rebased` (3 commits on `develop` 1.5.35), pushed.
    - It carries Voice 1.1.5 (`1f8862bb`; same exports, linked libraries and alignment as 1.5.36's 1.1.4), Conductor 1.4.7, Cast 1.6.0 and Document 1.5.0. No app code changed since 1.5.38.
    - 284 unit tests pass. Lint has 0 errors and 15 warnings.
    - The APKs are signed with the queue key and frozen in `.targets/app-1.5.39-apk/`.
  - **The gendered set to merge is now:** Android 1.5.39, Conductor 1.4.7, Voice 1.1.5 (to `release/1.1`, which also takes in 1.1.4), Cast 1.6.0 `f901562` and contracts `62dc49e`.
  - 1.5.36 (`fix/voice-1.1.4-no-chunks`) is covered by 1.5.39 if that goes in.
  - **Not run** on any device; the phone stays on 1.5.36.
- 19:48–19:56, **1.5.39 on the phone** (the owner's "Yes, run it"; A024, wireless adb, on battery at 53 %, screen woken every 10 s, never unlocked, nothing playing):
  - **Backup first:** the app's data was copied on the phone to `bak-g139`: 27,404 files, 3,791,874,081 bytes, equal to the original.
  - **Install:** 1.5.39 (`.targets/app-1.5.39-apk`) went over 1.5.36 with the data kept. The owner's PDF was staged as `files/verification/large-import.pdf` (SHA-256 `49e10eb2…`, the same file as before; not in git).
  - **Fresh import** (`ImportAcceptanceTest#measureExplicitlyStagedLargePdf`, 2,390 pages, 201 chapters): passed in 49.8 s, book `05e941df`.
    - Candidates are version 2, with `storyteller_gender` `male`. Of 25,402 candidates, 4,251 are male, 724 female and 20,427 unknown. That is the same split as 1.5.32's run.
  - **Two minutes of preparation** (`bench/android/prep_rate.sh`, `SCREEN=on`): 9 passages and 20.2 s of audio.
    - Peak memory 1.05 GB; thermal status 0; skin at most 33.7 °C.
    - `observe` took 81 % of the wall time (63 calls, 1.5 s each).
  - **Voices by gender:**
    - The narrator is voice 5 (male), and all 9 render requests use preset 5.
    - All 4,975 gendered candidates are on voices of their gender, with none on the other.
    - The 20 named leads are right in every chapter they appear in. The 12 men (Random, Eric, Corwin, Bleys, Julian, Caine, Benedict, Gerard, Brand, Oberon, Merlin, Luke) are on male voices, and the 8 women (Flora, Deirdre, Fiona, Llewella, Moire, Dara, Julia, Coral) on female ones.
    - The labels with the most candidates are sentence openers and setting nouns ("If", "So", "Chaos", "Amber"), the whole-book limit the 1.5.31 entry names. They are unknown or get a gender as names do.
  - **No chunks:** the 9 passages added 9 WAVs, 9 takes, 9 timings, 9 render requests and 9 text maps, and no audio/pcm object. No new object is 17,640 bytes.
  - **Afterwards:**
    - 1.5.36 was reinstalled (`-d`) and the data restored from `bak-g139`: 27,404 files, the same names and 3,791,874,081 bytes. The open book is `e09618f7` again, with 4 books.
    - `bak-g139` was removed, and the pulled copies of the new objects were deleted from the scratchpad. The phone has 105 GB free, as before.
  - **Left on the phone from earlier queue runs:** `bak-ab` and `bak-ch18` (P5/P8). Removing them is the owner's call.
  - **Not done:** listening. The voices were not heard. The 1.5.39 entry in `VERIFICATION.md` still says "not checked on the phone". Correcting it would be a new app commit (1.5.40), so this log is the record.
- 19:59, **the owner's "Yes, merge it": the gendered-voices set is in**. Every branch was fast-forwarded on `origin` (pushed by commit, none forced):

  | Repo | Branch | From | To |
  |---|---|---|---|
  | Android | `develop` | 1.5.35 `3d932c6` | **1.5.39 `fdcfc0a`** |
  | Conductor | `develop` | 1.4.6 `a27fd50` | **1.4.7 `ea3bba8`** |
  | Voice | `release/1.1` | 1.1.2 `1db4f74` | **1.1.5 `4660917`** (with 1.1.4 `12d1587`) |
  | Cast | `develop` | 1.5.4 `aa1a384` | **1.6.0 `f901562`** |
  | contracts | `main` | `f39bc90` | **`62dc49e`** |

  - The `android-develop` and `conductor-develop` worktrees and the local Voice `release/1.1` and Cast `develop` follow.
  - Contracts' main checkout is left at `f39bc90`: it is a main checkout, so it was not written to.
  - `main` is unchanged everywhere: Android 1.5.27, Conductor `f3d0bac`, Cast 1.5.4. Develop→main stays the owner's review.
  - **N3, inside the bases now** (can go once on `main`): Android, Conductor and Voice `feature/gendered-voices-rebased`, Cast and contracts `feature/gendered-voices`, Voice `fix/no-chunk-objects`, Android and Conductor `feature/delete-book`.
  - **N3, superseded but not inside** (deleting needs `discard`): Android `feature/gendered-voices` `91bcfdf`, Conductor `feature/gendered-voices` `1463008`, Voice `feature/gendered-voices` `9eb613c`, and Android `fix/voice-1.1.4-no-chunks` `2e75e2a` (1.5.36, the build on the phone).
- 20:05, **`develop` 1.5.39 installed on the phone for good** (the owner's "Yes, install it"):
  - Installed from `.targets/app-1.5.39-apk` (`5b5e7fdf…`) over 1.5.36 with `install -r`, the data kept. Before and after: 27,404 files, and the open book is `e09618f7`.
  - Opened once: a cold start in 2.8 s, no crash in the log. The home screen shows the open book and the 3 others on the shelf, as before.
  - **Books already on the phone keep their voices.** Their candidates are version 1, so their narrator stays as recorded. Voices by gender apply to books imported from now on. For an existing book, choosing a narrator voice in This story (e.g. Hugo, preset 5) does it by hand.
  - The phone now matches Android `develop`. `main` is 1.5.27.
- 20:20, **bug: deleting the open long book** (the owner: "there is a bug when we try to delete a non existing book"). Seen on the phone, read only:
  - Between 20:07:42 and 20:08:09 the owner deleted all four books: `e16ada25` (their own, the open one since 20:07:35), `ab1213a8`, `41f052f4` and `e09618f7`.
  - `current-book.json` (12.6 MB) stayed, so the home screen kept `e16ada25` with `book_not_found`, and the next start wrote its record back.
  - **Cause:** `LibraryDeletion.finish` read the open book's id with a helper limited to files of 1 MiB.
  - **Fix: Android 1.5.40** `da5a7ff` on `fix/delete-open-long-book` (one commit on `develop` 1.5.39, pushed, not merged).
    - `finish` uses the app's streaming `currentBookId()`.
    - `resume` owes a sweep for a book it finishes.
    - The first screen drops a book finished on start.
  - **Checks:** 2 new tests failed before and pass now; 286 unit tests pass; lint has 0 errors. The APKs are in `.targets/app-1.5.40-apk`.
  - **Not installed:** putting it on the phone was refused without the owner's go-ahead. Once it is installed, its first start should clear `e16ada25` and sweep the store (482 objects, 1.4 GB now).
  - **Left on the phone:** `bak-ab` (10:41) and `bak-ch18` (14:06), older copies of the app's data from P5/P8. They hold the books as they were then.
- 20:19, **1.5.40 on the phone** (the owner's "Yes, install it"; over 1.5.39, data kept):
  - Its first start finished the leftover delete: `current-book.json` and `books/e16ada25.json` are gone.
  - The store went from 482 objects (1.4 GB) to 22 (1.3 GB, the models). No crash was logged.
  - The home screen still showed `book_not_found: e16ada25-…`: the book had been opened before the clean-up ran. Closing it clears it for good.
- 20:30, **Android 1.5.41** `0744392` on `fix/delete-open-long-book` (2 commits on `develop` 1.5.39, pushed, not merged):
  - A book with a tombstone is never the open one (`current()`), and its record is never written back. 1.5.40's start-up refresh is reverted.
  - 287 unit tests pass; lint has 0 errors.
  - **Emulator:** its open long book was given a tombstone by hand. On start there was no open book and no error, and the book was removed and swept. The emulator's data was then restored, byte for byte.
  - The APKs are in `.targets/app-1.5.41-apk`.
  - The phone stays on 1.5.40. Its leftover is already gone, so 1.5.41 changes nothing visible there.
- 20:35, **the owner's "Yes, merge it":** Android **`develop` → 1.5.41 `0744392`** (fast-forward from 1.5.39 `fdcfc0a`, 2 commits, pushed). The `android-develop` worktree follows.
  - `main` stays 1.5.27. The phone runs 1.5.40, one commit behind `develop`; 1.5.41 changes nothing visible there now.
  - N3: `fix/delete-open-long-book` is inside `develop` and can go once it reaches `main`.
- 21:35, **Android 1.5.42** `cf7bbf5` on `feature/reader-ui`: the owner's five interface requests. It is one commit on `develop` 1.5.41, pushed and not merged.
  - **Library** is its own page, reached from an icon beside Settings on the shelf.
  - **Offline models** is a list of packs like extensions (on this phone, available, not for this phone). Each pack has its own page, and packs describe themselves, ready for plugins.
  - **Chapters** are chips under the reading page's top bar; a tap starts listening there, with Undo.
  - **The sentence menu** opens after a 250 ms hold.
  - **The page scrolls slowly with the voice.** The cause of the jump was the long-book window: it started at the line being played. The reading page's window now starts 12 lines earlier and stays put while the voice moves through it.
  - **Checks:** 303 unit tests pass (16 new); lint has 0 errors. On the emulator, the spoken line stays on a reading line 30% down while the text slides up, and a hand scroll pauses the follow for 3 s.
  - **Files:** the APKs are in `.targets/app-1.5.42-apk`; the screens and `reading-follows-voice.gif` are in `.targets/app-1.5.42-screens`.
  - **Emulator left on 1.5.42**, with its test data changed (narration prepared for the long PDF book). Wiping its data before a restore was blocked by a safety check. The 1.5.35 backup is `.targets/emulator-backup-1.5.35/data.tar`.
  - **Not installed on the phone**, which waits for the owner's go-ahead.
- 21:52, **1.5.42 on the phone** (the owner's "Yes, install it"):
  - Installed from `.targets/app-1.5.42-apk` (`0e7f40b6…`) over 1.5.40 with `install -r`, the data kept.
  - Before and after: 9,211 files under `files/` (not counting the older `bak-ab` and `bak-ch18` copies). The one book `1e5e8c29` is kept.
  - A cold start reached `MainActivity`, with no crash and no error from the app in the log.
  - The phone was locked with its screen off, so the new pages were not seen there. The owner checks them on the phone.
  - The phone now runs `feature/reader-ui`, one commit ahead of `develop` 1.5.41. `develop` and `main` are unchanged.
- 2026-11-24 09:57, **1.5.42 shipped stale native libraries; Android 1.5.43** `b76168e` on `feature/reader-ui` (one commit on 1.5.42, pushed, not merged). Found by the remote-engine session, confirmed here from the frozen APKs:
  - 1.5.42's `jniLibs` (not in git) were 1.5.27's, as the `android-develop` worktree's still are: Cast 1.5.4 `31e5111e864ec780` (no `cast.candidate_gender.v1`), Conductor `f3d0bac` `ac77abe469af103f`, Voice 1.1.2 `b794413044fe3a84`. 1.5.41 ships Cast 1.6.0 `e47aeb5a…`, Conductor 1.4.7 `1739c955…` and Voice 1.1.5 `1f8862bb…`. So **the phone's 1.5.42 has no voices by gender and stores passages in chunks again**; what it prepared there since 21:52 was not looked at.
  - **1.5.43** copies the 12 libraries from `android-delete-fix` (1.5.41's build); no app code changes. 303 unit tests pass; lint 0 errors.
  - Its APK has 1.5.41's 14 libraries, 13 byte-identical. The bridge is built here from unchanged source; it is 1.5.42's file and differs from 1.5.41's only by the worktree path in it.
  - Signed with the queue key `d296b24a`, versionCode 67. `app-debug.apk` `80d3c6e7…`, frozen in `.targets/app-1.5.43-apk/`.
  - **Not installed** on the phone or the emulator: the phone stays on 1.5.42 until the owner's go-ahead.
  - **Before any build:** check the worktree's `jniLibs` against the last verified APK. `android-develop`'s are still 1.5.27's.
- 2026-11-24 10:10, **the owner's "ok merge it then install it":** Android **`develop` → 1.5.43 `b76168e`** (fast-forward from 1.5.41 `0744392`, 2 commits: 1.5.42's interface and 1.5.43's libraries; pushed). The `android-develop` worktree follows, and its `jniLibs` are now 1.5.43's (all 12 files checked against the APK), so a build there no longer picks up 1.5.27's libraries.
  - `main` stays 1.5.27. N3: `feature/reader-ui` is inside `develop`.
  - **Install pending:** the phone was not on adb (only `emulator-5554`; no wireless-debugging service found by mDNS).
- 2026-11-24 10:52, **`develop` 1.5.43 installed on the phone** (the owner's "merge it then install it", then "connected"; A024, wireless adb, on battery at 83 %):
  - Installed over 1.5.42 with `install -r`, the data kept, from `android-reader-ui/app/build/outputs/apk/debug/app-debug.apk`, checked first to be `80d3c6e715a7ed8d…`, the APK verified at 09:57. Now `versionName` 1.5.43, code 67.
  - Before and after: the same 9,314 file names under `files/` (not counting `bak-ab` and `bak-ch18`), against 9,211 at 1.5.42's install. The open book is still `1e5e8c29` (*The Chronicles of Amber*).
  - A cold start reached `MainActivity` in 2.3 s, with nothing in the crash buffer. The app's process logged only system lines (HWUI, a missing `androidx.car.app` provider, one invalid resource ID 0).
  - **Not checked:** voices by gender in use. The open book was imported under 1.5.40, and what 1.5.42 prepared for it since 21:52 (with Voice 1.1.2) was not looked at.
  - The phone now matches Android `develop`. `main` is 1.5.27.
- 2026-11-24 10:50, **`wb-worktrees/.targets` is gone:** every frozen APK (`app-1.5.x-apk`), `app-1.5.42-screens`, `emulator-backup-1.5.35/data.tar` and the frozen native libraries. The owner removed it to save space. Lost for good: the emulator's clean test data (the emulator keeps the data 1.5.42's test changed), and byte-identical copies of older APKs (their hashes stay in `VERIFICATION.md`). From now on, a build to install is frozen again before it goes on the phone. 1.5.43's APKs (the phone's build) are frozen again in `.targets/app-1.5.43-apk/` (owner's "Yes, freeze it"): `app-debug.apk` `80d3c6e7…` and `app-debug-androidTest.apk` `bb69f037…`, 55 MB.
- 2026-11-24 11:56, **remote-engine check 1 not run: three blockers** (the owner's "ok you can run a test the phone is free"; check 1 is "with nothing remote, the phone behaves as `develop`": the same audio bytes and a preparation rate within 5 %). The phone was only read: nothing installed, backed up, restored or deleted. It is an A024 on wireless adb, on battery at 79 %, running 1.5.43 (code 67).
  - **B = Android 1.6.20** `dd60bd1` (`feature/remote-stages`, code as 1.6.19 `77afc8d`), built with `scripts/build-android.sh assembleDebug assembleDebugAndroidTest`: `app-debug.apk` `ebe25e9c…` (versionCode 87), `app-debug-androidTest.apk` `a2d46913…`.
  - **Blocker 1, signing key:** B is signed with `a97cf56b…`, not the queue key `d296b24a…` that A (1.5.43) has. The worktree's `.toolchain/android/debug.keystore` was generated on 2026-11-24 00:06; every other Android worktree holds the queue key. Installing B over 1.5.43 would fail or need an uninstall. Its APKs are kept apart in `.targets/app-1.6.20-apk-key-a97cf56b/`, not to be installed.
  - **Native libraries, B against A:** Cast, Voice, Document, sherpa (2), ONNX Runtime, the 5 QAIRT libraries and androidx graphics are byte-identical. Two differ: Conductor (1.4.8 `b742489c…` against 1.4.7 `1739c955…`) and the bridge (`b8e97c5b…` against `8e95e4b5…`). The bridge's source (`app/src/main/cpp`) is unchanged between them; B's binary holds its worktree's path, not checked further.
  - **B is not on `develop`:** `feature/remote-stages` branches from 1.5.41 `0744392`. It is 21 commits ahead of `develop` and 2 behind (1.5.42's reader interface and 1.5.43's library commit).
  - **Blocker 2, the measured book is gone:** `files/verification/large-import-result.json` (2026-11-21) names book `ab1213a8`, which the owner deleted at 20:07 yesterday (`books/ab1213a8….deleted`). The rate test opens that id with `savedBook`, which reads `books/<id>.json`, so it would fail before preparing anything (read in the source, not run). The phone's one book is `1e5e8c29`.
  - **Blocker 3, `bak-ab` already exists:** dated 2026-11-23 10:41, 107,360 files, 7.1 GB, holding five books as they were then (four since deleted, `ab1213a8` among them). The backup command in `queue_ab.sh`'s header starts with `rm -rf bak-ab`, and `queue_ab.sh` restores from whatever `bak-ab` holds. So either would lose that copy, or put the 2026-11-23 data over the owner's. `bak-ch18` (14:06, 107,378 files, 7.1 GB) holds the same five books. The live `files` is 9,314 files, 2.2 GB.
  - **Owed before check 1 can run:** B rebuilt with the queue key and frozen again; a measured book on the phone (for example `large-import-result.json` pointed at `1e5e8c29`, the owner's call); and the old `bak-ab` kept under another name or removed by the owner, before a fresh `bak-ab` is made.
- 2026-11-24 12:15–13:34, **remote-engine check 1 on the phone, on Amber** (the owner's "Yes, use Amber", then "there is no need to backup the data"; A024, wireless adb, on battery from 77 % to 52 %, screen woken, never unlocked, nothing playing). Out dir `work/merge-queue/remote-engine-check1-2026-11-24`.
  - **B rebuilt with the queue key:** `.targets/app-1.6.20-apk/` `app-debug.apk` `9a99c4ef…` (versionCode 87) and `app-debug-androidTest.apk` `5eb6e3ab…`, both signed `d296b24a`. Native libraries as in the 11:56 entry: 12 of 14 identical to 1.5.43's; Conductor (1.4.8 against 1.4.7) and the bridge differ. The rate test is the same in both builds (no diff in `ImportAcceptanceTest.kt`).
  - **Before the run:**
    - App stopped. `files` held 9,314 files, 2,269,619,386 bytes; `shared_prefs` and `no_backup` were empty. A SHA-256 list of `files` was kept in the out dir.
    - The owner's old `bak-ab` was renamed `bak-ab-20261123` (7,096,808 kB, 107,360 files, unchanged).
    - `large-import-result.json` was saved as `large-import-result.json.orig-ab1213a8` at the data root. Its `book_id` was set to `1e5e8c29`, nothing else changed.
    - A fresh `bak-ab` was taken as in `queue_ab.sh`'s header: 9,314 files and the same bytes. Its hashes equal the list's, except the repointed file.
  - **Three turns, 15 min each, each from the fresh `bak-ab`:**

    | Turn | Start (skin, battery) | Audio per second of preparation | Recordings | Peak `:preparation` | Waits for the phone to cool | Rests |
    |---|---|---|---|---|---|---|
    | A 1.5.43 | 12:17, 26.2 °C, 77 % | 1.50 | 379 | 1.66 GB | 0 | 72, 168 s |
    | B 1.6.20 | 12:54, 34.0 °C, 66 % | 1.06 | 283 | 1.64 GB | 5, 160 s | 65, 161 s |
    | A again (1.5.43, `DOWNGRADE=1`) | 13:16, 34.0 °C, 59 % | 1.30 | 335 | 1.66 GB | 0 | 86, 216 s |

  - **Same audio:** every utterance two turns both recorded has byte-identical audio: B against A 283 of 283, B against A again 283 of 283, A again against A 335 of 335.
  - **Speed:** A started 7.9 °C cooler than B, so the reverse order was run.
    - From the same 34.0 °C, B made 18.5 % less audio per second than 1.5.43 (1.06 against 1.30).
    - Each call takes as long in both (`voice.synthesize` 1.37 s against 1.41 s, `voice.prepare` 0.16 s). The gap is B's five waits for the phone to cool (160 s of its 899 s). A again never waited, though its skin reached the same 41–42 °C.
    - Both builds pace with the same thresholds (`HeatPace`; B only adds `before()`, which skips pacing for work on a server).
    - Whether B trips the wait more often than 1.5.43, or this was one run near the threshold, is not known.
    - Thermal status was at most 1 in all three turns.
  - **Check 1 does not pass as measured:** the audio is the same, but the rate is 18.5 % below `develop`'s, not within 5 %.
  - **Afterwards (the owner's change: no data restore; 1.6.20 stays for the next checks):**
    - Reverse turn's leftovers: the reverse turn had already put 1.5.43 back and restored `files` from `bak-ab` at 13:10. So B's data was gone before the change arrived.
    - App and data: the app was stopped and the original `large-import-result.json` put back (SHA-256 `f54d0732…`, the 2026-11-21 file). 1.6.20 was installed over the data the reverse turn left (`install -r`, both APKs): `versionName` 1.6.20, code 87. `files` now holds 11,669 files, 2,479,858,039 bytes, and the one book is still `1e5e8c29`.
    - Clean-up: this run's `bak-ab` was deleted. `bak-ab-20261123` went back to `bak-ab`: 7,096,808 kB and 107,360 files, as before. The saved copy of the result file was removed once it compared equal. `bak-ch18` was not touched.
    - Cold start: `MainActivity` in 2.5 s, with an empty crash buffer. The app logged only the usual system lines (HWUI, the missing `androidx.car.app` provider, one invalid resource ID 0).
  - **The phone now runs 1.6.20** (`feature/remote-stages`), not `develop` 1.5.43.
- 2026-11-24 13:37–14:54, **remote-engine checks 4 and 7 on the phone** (the owner's "Yes, tell me when"; the owner unlocked the phone, accepted Supertonic's licence and turned on the server switch themselves; A024 on 1.6.20, battery 51 % to 38 %, 27–36 °C, thermal status 0). Companion 0.2.5 on `127.0.0.1:9443`, reached through `adb reverse` over wireless debugging. Out dir `work/merge-queue/remote-engine-check4-2026-11-24`; report `rune-remote-engine/.superpowers/sdd/2026-11-23-remote-engine-plan/phone-check4-7-report.md`; results in rune-whisperbook `design/remote-engine` `7b203ba`.
  - **Pairing and import:** paired as `a024-owner` (token typed over adb, never shown). `book_en_12.txt` imported with Cast on the server (26 jobs for the import); the book page read "English · Voices on 127.0.0.1".
  - **Check 4 passes:** 2.19 s of audio per second of preparation with the screen on (920.8 s in 421.2 s), 1.77 with it off (754.5 s in 427.1 s, dozing), against 1.5 and 1.0. The same phone voicing on its own ran at 2.99.
  - **Check 7's phone half fails at the switch (F-P1):** the server was stopped while it voiced a passage it had prepared. The phone voiced that passage locally from the server's render request and its Voice refused it (`invalid_render`), so preparation stopped until "Try preparing again". After that it voiced locally (33 passages), and went back to the server 24 s after the restart. Likely cause, not proven: the server runs Voice 1.1.5, the phone 1.1.0.
  - **Whole book:** 1,206 passages, 1,194 takes (1,161 from the server, 33 from the phone), none twice.
  - **Deletion:** the owner deleted the book on the phone at 14:53:57.9; the server's copy was gone 3.7 s later, with no deletion left owed.
  - **Also found (F-P2, minor):** the panel's "Supertonic 3 licence" link reads as the acceptance; the owner's first try saved nothing.
  - **Check 1 code read:** the cooling rule for a book on the phone is the same in 1.5.43 and 1.6.20, and 1.6.20 does not poll the Conductor more. The 18.5 % gap stays open until a second 1.6.20 turn from 34 °C.
  - **Afterwards:** the test file, the UI dump, the start marker and the adb tunnel were removed from the phone. The phone keeps 1.6.20 and its pairing with 127.0.0.1.
- 2026-11-24 15:50–16:07, **remote-engine F-P1 fix checked on the phone** (the owner's "Yes, run it"; the owner turned on the server switch and deleted the test book themselves; A024 charging, 78 % to 88 %, 31–32 °C). Out dir `work/merge-queue/remote-engine-fp1-2026-11-24`. Results in whisperbook-android `feature/remote-stages` `f33c884` (VERIFICATION 1.6.22) and rune-whisperbook `design/remote-engine`.
  - **Installed 1.6.21** (`.targets/app-1.6.21-apk/`, `c844223b…`, signed `d296b24a`; branch `a8aeb73`) with `install -r` over 1.6.20: data, pairing and licence acceptance kept.
  - **F-P1 fixed on the phone:** the server was stopped while voicing a passage it had prepared. The phone prepared that passage again itself and went on, with no `invalid_render`, no error and no tap (29 passages here). It was back on the server 10 s after the restart. 74 takes for 74 passages, none twice. Deleting the book removed the server's copy 2.6 s later.
  - **Found before the run:** the owner's Amber book (`1e5e8c29`) was deleted at 14:53, in the same minute as the first test book. No command of this session deleted it.
  - **Afterwards:** the test file, the UI dump, the start marker and the adb tunnel were removed, and the server stopped. **The phone now runs 1.6.21** (`feature/remote-stages`), still paired with 127.0.0.1.
- 2026-11-24 17:20–17:35, **remote-engine 1.6.24 checked on the phone** (the owner's "Yes, check it"; the owner unlocked the phone, turned on the server switch and deleted the test book; A024 on battery at 87 %, 25 °C). Results in whisperbook-android `feature/remote-stages` VERIFICATION 1.6.25.
  - **Installed 1.6.24** (`.targets/app-1.6.24-apk/`, `653f1730…`, signed `d296b24a`; branch `631ab9e`) with `install -r` over 1.6.21: data, pairing and licence acceptance kept.
  - **Panel:** "Read the Supertonic 3 licence" then "You accepted its use restrictions for 127.0.0.1." (F-P2's accepted wording, first seen on a screen).
  - **A routed story stays with its server:** the import's Cast ran on the server. In the first minute of narration, 26 passages were voiced there and none on the phone, with no errors. Deleting the book removed the server's copy 0.9 s later.
  - **Afterwards:** the test file, the UI dump and the adb tunnel were removed, and the server stopped. **The phone now runs 1.6.24**, still paired with 127.0.0.1.
- 2026-11-24 23:15 – 2026-11-25 00:25, **remote-engine check 1 run again on the phone** (the owner's "Yes, run check 1"; A024 charging, 60 % to 100 %; screen woken, never unlocked, except the import, which ran while the phone was unlocked and idle). Out dir `work/merge-queue/remote-engine-check1b-2026-11-24`. Results in whisperbook-android `feature/remote-stages` VERIFICATION 1.6.26 and rune-whisperbook `design/remote-engine`.
  - **Measured book:** "Chronicles of Amber" imported again from Downloads with the server stopped (no route), book `78b21893`, 2,390 pages, 46 s. `large-import-result.json` pointed at it for the run, and the original (`f54d0732…`) put back after.
  - **Backups:** the owner's `bak-ab` (2026-11-23) was renamed aside and a fresh `bak-ab` (778 files) restored before each turn. After the run the fresh one was deleted and the owner's put back (7,096,808 kB, 107,360 files).
  - **Turns (15 min each, `queue_ab.sh`):**

    | Turn | Start skin | Audio per second of preparation | Cool waits |
    |---|---|---|---|
    | 1.6.24 | 31.2 °C | 1.25 | 1 (30 s) |
    | 1.5.43 | 33.9 °C | 1.11 | 0 |
    | 1.6.24 | 33.8 °C | 1.21 | 0 |

  - **Audio:** byte-identical, 304/304 and 321/321. Peak memory 1.60–1.62 GB.
  - **Check 1:** the audio passes, and there is no regression on 1.6.24: from the same temperature it was 9 % faster. The same build varies by more than 5 % between turns, so the literal 5 % bound is not resolvable this way.
  - **The phone now runs 1.6.24**, paired with 127.0.0.1, with the re-imported Amber in its library.
- 2026-11-25 00:45–01:10, **remote-engine check 3 (same voice)**. The phone was only read (`run-as cat` of the last check-1 turn's takes); nothing was installed or tapped. Out dir `work/merge-queue/remote-engine-check3-2026-11-25` (numbers and object hashes only, no book text). Results in rune-whisperbook `design/remote-engine`.
  - **Method:** 20 passages of 60–300 characters that the phone had voiced itself (1.6.24, Voice 1.1.0) were each prepared and synthesized again by the Mac's Companion 0.2.5 (Voice 1.1.5). The host-check client sent the app's profile, and the server book was deleted after. Each pair was transcribed with `bench/voice-engines`' Whisper turbo.
  - **Result:** 0 of 20 byte-identical, but every pair has exactly the same length. The waveforms correlate 0.56–0.93. The error against the text was identical passage by passage (median 0), and the words heard were identical in 18 of 20. The other two differ only in Whisper's padding or punctuation. **Check 3 passes by transcription.**
  - **F-P1's cause confirmed:** the two render requests differ only in `text_normalization` (the phone's `enfr-reading-v1`) and the `realized_text_map` derived from it.
  - The server was stopped afterwards. The book text copied to the Mac for the run was deleted.
- 2026-11-25, **remote engine part 1 merged into `develop`** (the owner's "Yes, merge them"; the queue's rule: new work reaches `develop` fast-forward only, and `main` is decided together later). Every `develop` was pushed. The branches stay until their commits reach `main`.
  - **whisperbook-conductor:** `develop` fast-forwarded `ea3bba8` → `2456f4e` (1.4.8, the unheld pinned model rule).
  - **whisperbook-companion:** it had no `develop`. One was made from `main` (`8c7b5de`) and fast-forwarded to `49609f9` (0.2.5, the remote stages host).
  - **rune-whisperbook:** `develop` fast-forwarded `9563853` → `aca1434` (design, plan, ADR 0020, rulings, results).
  - **whisperbook-android:** `develop` (1.5.43 `b76168e`) had moved on, so it was merged into `feature/remote-stages` first. The merge is 1.6.27 `2171fbe`, with its verification entry in 1.6.28 `b74f268`. Then `develop` was fast-forwarded to `b74f268`.
    - **Conflicts:** the version line; `SettingsScreen.kt`, where the library types moved to `LibraryScreen.kt`; and `ReaderHost.kt`, where `develop`'s screens keep the remote engine's route, offload note, server choice and companion panel.
    - **Checks:** 381 JVM tests and lint 0 errors. On the emulator the remote suites pass (19, 12, 18, 3, 12), and the home, Settings, companion panel and library were seen on screen. APKs are frozen in `.targets/app-1.6.27-apk/` (`37fadcfb…`).
    - **Not yet:** the merged build has not run on the owner's phone, which still has 1.6.24.
- 2026-11-25 11:58–12:03, **the merged Android 1.6.27 checked on the phone** (the owner's "Yes, check it"; the owner turned on the server switch and deleted the test book; A024 on battery at 86 %). Results in whisperbook-android `develop` VERIFICATION 1.6.29 `c0c847f`.
  - **Installed 1.6.27** (`.targets/app-1.6.27-apk/`, `37fadcfb…`) with `install -r` over 1.6.24: data, pairing and licence acceptance kept.
  - **`develop`'s screens with the remote engine:** the Settings tabs, "Offline models", "Companion server", and the companion panel with the accepted licence line. With the switch on, the "Next import: … on 127.0.0.1" line also shows.
  - **A routed story stays with its server:** the import's Cast ran on the server. In the first minute of narration, 19 passages were voiced there and none on the phone, with no errors. Deleting the book removed the server's copy 3.3 s later.
  - **Afterwards:** the test file and tunnel were removed and the server stopped. The owner also deleted the re-imported Amber (`78b21893`). **The phone now runs 1.6.27**, the code on `develop`, still paired with 127.0.0.1.
- 2026-11-25, **remote engine part 1 moved from `develop` to `main`** (the owner's "Move to main now", after the merged 1.6.27 passed on the phone). Every move was a fast-forward of `main` on `origin` to `develop`, with no merge commits:
  - whisperbook-conductor `f3d0bac` → `2456f4e` (+5, Conductor 1.4.8)
  - whisperbook-companion `8c7b5de` → `49609f9` (+19, Companion 0.2.5)
  - rune-whisperbook `2364083` → `aca1434` (+21, the remote-engine design, plan, ADR 0020, rulings and results)
  - whisperbook-android `6752056` → `c0c847f` (+42: app 1.6.29, the code of 1.6.27, which also brings `develop`'s 1.5.42/1.5.43 screens to `main`)
  - **The main checkouts were not written.** Their local `main` is behind `origin/main` until the owner runs `git pull --ff-only` there. rune-whisperbook's main checkout holds the owner's uncommitted files, which were left untouched.
  - The feature branches (`feature/remote-stages` in Android and Companion, `feature/unheld-model-assets`, `design/remote-engine`) are now fully on `main`, so under the queue's rule they can be deleted. They are kept until the owner says so.
- 2026-11-25, **remote-engine branches and worktrees deleted** (the owner's "Yes, delete them"; every branch was checked on `origin/main` first). Deleted locally and on `origin`: whisperbook-android `feature/remote-stages`, whisperbook-companion `feature/remote-stages`, whisperbook-conductor `feature/unheld-model-assets`, rune-whisperbook `design/remote-engine`. Their worktrees under `wb-worktrees/` were removed without `--force`, and their build folders went with them.
  - **Kept first:**
    - **Conductor library:** Conductor 1.4.8 (`b742489c`) was copied into `wb-worktrees/android-develop`'s untracked `jniLibs`, since `develop`'s code needs it. That worktree had 1.4.7 (`1739c955`), now kept in `.targets/jniLibs-replaced-2026-11-25/`. Every other library was already the same.
    - **Records:** the build ledger, briefs, reports and phone-run reports (`.superpowers/sdd/2026-11-23-remote-engine-plan/`) now live in `wb-worktrees/rune-develop/.superpowers/sdd/2026-11-23-remote-engine-plan/`, with the other three worktrees' folders as `from-android/`, `from-companion/` and `from-conductor/`. Earlier log entries name the old `rune-remote-engine/` path.
    - **Throwaway signing key:** the key from the 2026-11-24 mix-up (`a97cf56b`) sits with the APKs it signed in `.targets/app-1.6.20-apk-key-a97cf56b/`. They were never installed.
- 2026-11-25/26, **Benchmark merged into whisperbook-android `develop`** (the owner's "Yes, merge"). Fast-forward on `origin`, no merge commit: `develop` `c795b9a` (1.6.36) → `8e266b1` (1.7.8, +9). `wb-worktrees/android-develop` was fast-forwarded too; its untracked `jniLibs` are unchanged. `main` was not touched.
  - **What it is:** Settings → App → Benchmark times each installed English speaker ranker pack on a one-chapter sample in the `:import` worker, offers the fastest for new books, and on phones whose NPU is not measured offers "Request an NPU model" (Qualcomm) or "Request a faster model" as an email draft. 1.7.7 names the SoC on Android 9–11 from `Build.BOARD`/`Build.HARDWARE`. Design and plan: rune-whisperbook `design/benchmark`, fast-forwarded into rune `develop` the same day (`10571b3` → `a114786`). Records: that branch's `VERIFICATION.md` entries 1.7.0–1.7.8.
  - **Phones:** the owner's A024 got 1.7.5 over 1.6.27 (`adb install -r`, same key `d296b24a`, data and pairing kept): CPU 8.9 s, NPU 4.6 s (99.3 % same answers). **The A024 now runs 1.7.5.** The owner's old OnePlus 6T (SDM845, Android 11) got 1.7.7 fresh with the CPU and GPU packs: CPU 25.0 s, GPU 143.9 s warm (100 % same answers), so it keeps the CPU.
  - **Open:** `npu.request.email` is unset in `local.properties` (release builds refuse to build without it); the email draft has not been seen in a signed-in mail app; five minor items listed in the benchmark design's record. `feature/benchmark` is kept until the owner says it can go.
- 2026-11-27, **Benchmark moved from `develop` to `main`** (the owner's "merge the branch into main"). Fast-forwards of `main` on `origin`, no force, no merge commits:
  - whisperbook-android `c795b9a` → `8e266b1` (+9, app 1.7.8)
  - rune-whisperbook `10571b3` → `a114786` (+7, the benchmark design, plan and what is left)
  - **The main checkouts were not written**, as before: their local `main` is behind `origin/main` until the owner runs `git pull --ff-only` there (rune-whisperbook's holds the owner's uncommitted files, left untouched).
  - `main` builds a release only with `npu.request.email` set in `local.properties`. `feature/benchmark` and `design/benchmark` are now fully on `main` and kept until the owner says they can go.
- 2026-11-27, **the whisperbook-android main checkout's native libraries brought up to `main`'s code** (the owner's "yes", after the owner pulled `main` to `8e266b1`). Its untracked `jniLibs` were 1.5.27-era (Cast `9dad7642`, Conductor `330df313`, no QNN libraries). They now match `wb-worktrees/android-develop`'s 12 files, hash for hash: Cast `e47aeb5a`, Conductor 1.4.8 `b742489c`, Document `e4e7c41c`, Voice `1f8862bb`, and the five QAIRT libraries. The 7 old files are kept in `wb-worktrees/.targets/jniLibs-main-checkout-replaced-2026-11-27/`.
