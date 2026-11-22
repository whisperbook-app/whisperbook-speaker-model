# Phase 4: passages ready faster than they are heard (started 2026-11-21)

Phase 3 put the ranker in the app and made a long book import and prepare without breaking. Phase 4 is about speed after the import: **the phone must prepare audio faster than the owner listens to it.** Before this phase it made 0.35 s of audio per second of preparation.

The owner asked for it on 2026-11-21: "plan the next phase and start implementing it and look for what we can do in parallel if we have room for it in memory, another option would be pipelining where we split the work over the cpu gpu and npu while minimizing context switches".

Each statement is marked **measured**, **read** (from code), **proposed**, **decided** or **unknown**. Nothing here is decided yet: the plan is proposed, and steps 1 and 2 were done on the owner's "start implementing it". Per-step entries go in [journal.md](journal.md).

## Where it stands (2026-11-22)

| Seconds of audio per second of preparation | Emulator, 5 minutes | Phone, 15 minutes |
|---|---|---|
| Before: app 1.5.7 | 0.43 | 0.35 |
| Step 1, Voice: app 1.5.8 | 1.66 | not run |
| Steps 1 and 2, Voice and Conductor: app 1.5.9 | **3.67** | 1.13, then stopped at chapter 3 |
| 1.5.9 with that stop fixed: app 1.5.10 | not run | **1.20–1.23** screen on, **0.14** screen off |
| Step 2b, a wake lock: app 1.5.11 | 2.97 (3 minutes, screen off; this emulator never sleeps) | **1.24** screen off, not charging (1.23 in full Doze) |
| Step 3, the next passage voiced ahead: app 1.5.12 | **4.96** against 3.37 for 1.5.11 on the same 174 passages (3 minutes, from one snapshot) | **1.36** screen on, not charging (chapter 5) |
| Step 3b, a render request no longer rebuilds the book: app 1.5.13 | 5.01 on the same 174 passages; a command 0.060 s instead of 0.118 s | **1.79** screen on, not charging (chapter 5) |
| Step 3b, an unchanged book decoded once: app 1.5.14 | 5.11 on the same 174 passages; Conductor calls 43.7 s instead of 72.5 s in 3 minutes | **1.93** screen on, **2.40** screen off, not charging |
| Step 3c, waiting while the phone is hot: app 1.5.15 | no wait (the emulator reports no heat); byte-identical audio | **1.78** screen off, 190 s of pauses; thermal status 2 in 11 of 96 samples |
| Step 3c, gradual rests: app 1.5.16 | paced by the emulator's fake thermal HAL (2.75 s rest per passage); byte-identical audio | 1.93 screen off, but only 9.4 minutes: the chapter ended; thermal status 1 at most |
| Step 5, one reconciliation and a worker kept: apps 1.5.17 and 1.5.18 (1.5.16's pacing) | not run | **1.37** screen off, 238 s of rests and stops; **thermal status 1 at most in all 84 samples** |

- **Steps 1 and 2 are written, committed in their repositories, and measured on the emulator and on the phone.** The app branch and this repository's `phase-1` are on their private remotes (pushed 2026-11-22 20:46); the Conductor, Voice and Cast branches are not pushed.
- **The phone runs found two problems** (see [The phone runs](#the-phone-runs-2026-11-21-and-22)):
  - 1.5.9 stopped at chapter 3, on a speaker the ranker names without evidence. App 1.5.10 fixes it.
  - With the screen off, preparation nearly stops, because the app holds no wake lock.
- **Step 2b fixes the screen-off case** (app 1.5.11 `5bdc3d6`, not pushed). The phone in full Doze kept its CPU running while the worker held its wake lock. Preparation made 1.24 s of audio per second with the screen off and not charging, as much as with the screen on.
- **The check is half met.**
  - Screen on: 1.20–1.23 s of audio per second, against 1.5. Not met.
  - Screen off: 1.24, against 1.0. Met.
  - Memory and heat are within the check.
- **Speech synthesis is now about half of a recording on the phone:** 1.2–1.9 s for about 3.3 s of audio.
- **The book on the phone is now fully prepared** for its chosen chapters. The 1.5.11 run ended on "Ready to listen" after 583 s, so the next rate run there needs more chapters chosen, or a fresh copy of the book.
- **Step 3 is written and measured** (app 1.5.12 `cf7756a`, not pushed).
  - On the emulator it made the same 174 passages 1.47 times faster than 1.5.11, with byte-identical audio.
  - On the phone, with the screen on, it made 1.36 s of audio per second, against 1.20–1.23 for 1.5.10. The check's screen-on item (1.5) is still not met.
- **The Conductor is now the slower lane on the phone.** A command took 0.54 s beside a synthesis and 0.41 s alone. It took 0.22–0.30 s in earlier runs, with less of the book prepared.
- **Step 3b, first part, is written and measured** (Conductor `ad52c88`, app 1.5.13 `7856923`, neither pushed).
  - A passage's render registration no longer rebuilds every line of the book. That rebuild was 54% of a command in a profile.
  - On the emulator a command takes half the time, with byte-identical audio.
  - On the phone, with the screen on, preparation makes **1.79 s of audio per second**, so the check's speed items are both met. A command takes 0.22 s instead of 0.52.
- **Heat is now the check item not met:** thermal status 2 in the last 3 minutes of that run, with the battery at 41 °C.
- **Step 3b, second part, is written and measured** (Conductor `f3d0bac`, app 1.5.14 `3bb1ff3`, neither pushed).
  - The Conductor keeps the state it decoded or stored, and reuses it while the stored row is byte for byte the same.
  - On the emulator, a head takes 0.005 s instead of 0.016 s, and all Conductor calls take 40% less time. The audio is byte-identical.
  - **On the phone, with the screen on, preparation makes 1.93 s of audio per second.** Thermal status stayed at 1 while it ran, and reached 2 just after it stopped. The voice lane sets the pace again.
- **With the screen off, 1.5.14 makes 2.40 s of audio per second,** but thermal status reached 2 after 9 minutes.
- **The check:** every speed item is met with room to spare. Heat is not met: preparation runs at full speed until the phone is hot, because nothing paces it.
- **Step 3c is written and measured** (app 1.5.15 `6f5a301`, not pushed; it was `b717875` before its phone result was added).
  - Preparation waits while the phone is within about 1 °C of thermal status 2, by Android's headroom forecast.
  - With the screen off it made 1.78 s of audio per second, with 190 s of pauses.
  - The status still reached 2 in 11 of 96 samples, and 3 in 2, each time just as a pause began: the phone's skin reading jumps 2–3 °C when the CPU goes idle.
- **The check:** every speed item and memory are met. Heat is better than with 1.5.14, but still not met.
- **The gradual pacing is written** (app 1.5.16 `d331cf7`, not pushed). Before each passage it rests, from nothing at about 40 °C of skin up to 6 s about 0.6 °C under status 2. The long stop is kept only at status 2.
- **Measured on the phone, 2026-11-22 evening** (see [The phone runs of 1.5.16 and 1.5.18](#the-phone-runs-of-1516-and-1518-2026-11-22-evening)):
  - 15 minutes with the screen off (1.5.18, with 1.5.16's pacing): **thermal status 1 at most in all 84 samples**, at 1.37 s of audio per second.
  - At a chapter start: **55.6 s** from the import's end to the first recording, against about 102 s for 1.5.14. The gain is 1.5.17's; 1.5.18's kept process shows none at a run's start.
- **The check:** every item is now met on the phone, heat included, from one 15-minute run sampled every 10 s.

**Open for the owner:**
1. The check's numbers, below.
2. The two-second rule. The Conductor records a file only once its last change is two seconds old. Voice `91c9036` and Cast 1.5.3 `da20cb1` now do the same (2026-11-22, on branches, not yet in the app), so the three agree. Open: whether to ship them.
3. Release numbers. Voice (`2098948`, then `91c9036`) is still 1.1.1, and Conductor (`f57c7d2`, `ad52c88`, `f3d0bac`) still 1.4.3. Cast `da20cb1` is 1.5.3.
4. The `sha2-asm` download for SHA-256 with the ARM instructions. It now matters little.

## Where a passage's time goes today (measured)

**The run:** the 15-minute preparation test on the Nothing Phone (3), app 1.5.7 (Voice 1.1.1, Conductor 1.4.3), the omnibus, screen on and charging. It is the run at the end of [phase-3.md](phase-3.md). Its files are in `work/phase3/app/prep-rate-phone-1.5.7/`.

**The tool:** `bench/android/native_timing.py` reads the app's native timing lines from a logcat. It gives the time per recording and per operation, and how many native calls were in flight at once.

```sh
python3 bench/android/native_timing.py work/phase3/app/prep-rate-phone-1.5.7/logcat.txt \
    --rate-json work/phase3/app/prep-rate-phone-1.5.7/preparation-rate.json
```

**One passage, 80 recordings in one `:preparation` process:**

| Operation | Calls per recording | Each | Share of the wall time |
|---|---|---|---|
| `voice.synthesize` | 1 | 3.46 s | 36% |
| Conductor `command_bounded` | 2 | 1.29 s | 28% |
| `voice.prepare` | 1 | 2.17 s | 23% |
| Conductor `head` | 5 | 0.125 s | 7% |
| `voice.timing` | 1 | 0.65 s | 7% |
| Conductor `page` | 4 | 0.05 s | 2% |
| **One recording** | | **9.61 s** | |

- **Audio:** 3.38 s per recording, so **0.35 s of audio per second of preparation**. The 3.38 s is the average passage of the test's playlist; this run's own takes were not collected.
- **One call at a time:** one native call was in flight for 90% of the wall time, two for 7%, none for 3%.
- **Cores:** the process used 1.05–1.21 of the phone's 8 cores.
- **Memory:** `:preparation` peaked at 2.10 GB. The phone's available memory never fell under 5.8 GB, of 15.5 GB.
- **Heat:** thermal status reached 1 at the end, with the battery at 38 °C.
- **Between chapters:** the worker stopped, `:import` attributed the next chapter, and a new worker started. No recording was finished for 35 s, against 9.6 s for a normal cycle.

**What those calls do with the time (measured):** a profile of the same loop already exists, taken with `simpleperf` on the phone for the correction work (app 1.5.6, Voice 1.1.1, Conductor 1.4.2; `work/phase3/app/conductor-correct-profile/perf-prep.data`). Read again for the five threads that prepared ordinary passages, 87,330 samples:

| Share of those threads' CPU cycles | |
|---|---|
| Voice (`wb_voice_call`) | 63.7% |
| Conductor (`wb_conductor_call`) | 20.4% |
| **SHA-256, in software** (`sha2::sha256::compress256`), in both | **33.5%** |
| Voice checking the closure before each operation (`Store::verify_tree`) | 24.0% |
| Voice `prepare`, called by `voice.prepare` and again inside `voice.synthesize` | 23.7% |
| └ decoding JSON artifacts and re-serialising them to check the canonical form | 17.5% |
| Conductor's verification of references (`VerificationSession::reference`) | 17.5% |
| **The speech model itself** (`SherpaOnnxOfflineTtsGenerateWithConfig`) | **12.0%** |

- **Only about an eighth of the work is speech.** The rest re-reads, re-hashes and re-checks the book's files on every call.
- **Estimate, not measured:** if cycles follow the wall time, the model takes about 1.2 s of a 9.6 s cycle. The profile counts CPU cycles on the calling threads. It does not show the model's second thread or time spent waiting for `fsync`.

**Why (read, Voice `cbfbb7f`, `src/lib.rs`):**
- **Every operation checks the whole closure first.** For a JSON artifact that means reading and hashing its bytes again. A passage's closure holds the 25.4 MB reading book and the 14.6 MB raw book.
- **`voice.prepare` decodes the whole reading book** into a JSON tree and re-serialises it to check its canonical form. It then reads one block's text from it.
- **`voice.synthesize` runs `prepare` again** to check its render request, so the book is decoded twice per passage.
- **The digest cache forgets.** Voice keeps file digests for 128 paths and empties the cache when it is full.
- **SHA-256 runs in software.** `sha2` 0.10.9 uses the ARM SHA instructions only with its `asm` feature, which Voice, Conductor and Cast do not enable.
- **One speech engine per process, behind a lock.** Two syntheses in one process run one after the other.
- **The thread count, the step count and the provider are part of each render's identity,** in Voice and in the Conductor. Changing one makes a book's existing takes stop matching their renders.

**Why (read, Conductor `1438d37`, 1.4.3):**
- **Every command reads and hashes its whole closure again:** the same book JSON as Voice, and the render's seven model files, 145 MB. That is about 230 MB per command. The Conductor keeps no digest between calls.
- **It holds the database's write lock while it does so.**
- **Every command also decodes and rewrites the whole book state,** and `accept_artifacts` runs two passes over every utterance of the book. These grow with the book and are not part of step 2.

**Why (read, app `d4acd9f`):**
- **The loop is serial.** For each passage: `voice.prepare`, `voice.synthesize`, then `voice.timing` beside the first Conductor command, then the second command, then the playlist. The next passage starts after that.
- **Nothing in Voice needs the previous passage.** `voice.prepare` needs the script, the utterance id and two settings from the work item. The Conductor's commands must stay in order, and a process-wide lock already serialises them.
- **The work page is asked for one item.** The Conductor's page can hold 64.
- **The two workers never run together.** `:import` waits for `:preparation` to exit before it attributes a chapter, and the comment gives memory as the reason. The new worker loads the voices again and starts with empty caches.

## What this says about the two options

1. **Do neither first.** Seven eighths of the work is repeated checking. Running it in parallel, or moving the model to another chip, would spend the phone's cores and battery on re-hashing the book. Steps 1 and 2 remove it.
2. **Then run passages in parallel on the CPU. There is room.** Preparation uses about one core of eight and leaves 5.8 GB free. Steps 3 and 4 use them.
3. **Attribution on the NPU beside speech on the CPU.** This is the split over chips that fits today's parts: the ranker already runs on the NPU, and speech runs on the CPU. Today they take turns, at 35 s a turn. Step 5 lets them overlap.
4. **Speech on the GPU or the NPU: not now (proposed).**
   - The model is about an eighth of the work today, so it is not what makes preparation slow.
   - This phone's NPU is fixed point only. Keeping the ranker's answers there took all of phase 2's calibration work, and a speech model's errors are heard, not counted.
   - Supertonic's inputs change length with every passage. The NPU and GPU routes used here load one graph per fixed shape.
   - The app's ONNX Runtime is a CPU build. A GPU route means QNN called directly, as for the ranker.
   - Another provider is another render identity: every take already made for a book would have to be made again.
   - **When to look again:** after step 4, if the model is more than half of a passage's time and the check below is not met. Step 6 is that measurement.

## The check (proposed; the owner decides the numbers)

On the owner's phone, with the omnibus, 15 minutes of preparation with nothing playing:

1. **Speed, screen on:** at least **1.5 s** of audio per second of preparation.
2. **Speed, screen off and not charging:** at least **1.0 s**. This is how a book is listened to. Screen off halved the import's speed in phase 3. Preparation with the screen off made 0.14 s with app 1.5.10, which holds no wake lock, and 1.24 s with app 1.5.11, which does (measured).
3. **The same audio:** each passage's WAV has the same bytes as the serial path makes. Synthesis is seeded, so this can be compared exactly.
4. **Memory:** `:preparation` under 3 GB at its peak, and at least 4 GB of the phone's memory still available.
5. **Heat:** thermal status at most 1.

## Steps, each with its own check

| # | Step | Where | Check |
|---|---|---|---|
| 1 | **Voice checks a book's files once per process.** Keep what was verified while the file is the same file, as Cast 1.5.2 does. Keep the reading book's block texts instead of decoding the book per passage. | `whisperbook-voice`, branch `fix/verify-once-per-process` | Host tests; the same artifacts byte for byte; on the phone, `voice.prepare` and `voice.timing` under 0.1 s |
| 2 | **Conductor does the same** for its commands. | `whisperbook-conductor`, its own branch | The same answers as 1.4.3; on the phone, a command under 0.2 s |
| 2b | **Preparation keeps the CPU awake** (added 2026-11-22, after the phone runs). The preparation worker holds a partial wake lock while it has passages to prepare, and releases it when it stops or waits. The import worker needs the same. | `whisperbook-android` | 15 minutes with the screen off and not charging, at the screen-on rate; the lock released when preparation ends |
| 3 | **The app prepares ahead.** It reads several work items, and prepares and synthesises the next passage while the Conductor commands of the last one run. One long-lived thread per lane, instead of coroutines that move between threads. | `whisperbook-android` | The same playlist and audio; two calls in flight most of the time |
| 4 | **Two or three synthesis lanes**, as many as memory and the six fast cores allow. Voice needs one engine per lane; each keeps the profile's 2 threads, so three lanes fill the six fast cores. | `whisperbook-voice`, `whisperbook-android` | Seconds of audio per second for 1, 2 and 3 lanes; memory per lane; thermal status |
| 5 | **The next chapter is attributed on the NPU while speech goes on.** The worker stays alive between chapters. | `whisperbook-android` | No gap between chapters; memory with both running |
| 6 | **Only if needed:** time Supertonic's parts on the CPU, then try the heaviest on the GPU. | this repository, `bench/` | The model's share after step 4 |

**Also proposed, small:** SHA-256 with the ARM instructions. It needs `sha2`'s `asm` feature and one crate that is not in the offline caches (`sha2-asm`), so it waits for the owner's approval of that download. After steps 1 and 2 it matters only for the first check of each file and for the import.

**Order and what can run side by side:**
- Steps 1 and 2 are in different repositories and do not touch each other.
- Step 3 needs neither, but its numbers are only worth taking after both.
- Step 2b is small and touches only the app's workers. It comes before step 3, so that the screen-off check means something.
- Steps 4 and 5 build on step 3.

**Estimates for the phone (proposed, from the tables above, made before any step; the steps' own sections have what was measured):**

| After | One recording | Audio per second of preparation |
|---|---|---|
| Today | 9.6 s | 0.35 |
| Step 1 | about 4.8 s | about 0.7 |
| Step 2 | about 2 s | about 1.7 |
| Steps 3 and 4 | set by the model and the lanes | 3 or more |

## Unknown

- The model's second thread's work, and the memory one synthesis engine takes. On the phone, `voice.synthesize` takes 1.3–1.9 s a passage (measured).
- The import worker's wake lock at a chapter handoff on the phone. No chapter went to `:import` in the 1.5.11 run.
- How much of `voice.synthesize` waits for `fsync`: each passage commits about 17 audio chunks, a WAV and a take, each with two syncs.
- Why the test's "ready" count stayed at 37 while 94 recordings were made in the 1.5.7 run.
- How a Conductor command and a `head` grow with the book. On the emulator a command takes 0.069 s after step 2. On the phone a `head` took 0.125 s in the 1.5.7 run and 0.011 s in the 1.5.4 run, with more passages prepared in the first; there are five per recording.

## Step 1: Voice checks a book's files once per process (2026-11-21)

**What changed:** Voice `2098948` (branch `fix/verify-once-per-process`, worktree `wb-worktrees/voice-verify-once`, cut from `cbfbb7f`, still version 1.1.1, not pushed).
- **A verified artifact stays verified for the process.** An artifact the process verified, with its whole closure, is taken as verified by later calls while each file is the same file: device, inode, length, mtime and ctime, checked with one `stat` per member.
- **Grants are never kept.** Every member must still be granted to the call at hand.
- **A changed file is checked in full.** So is a replaced or symlinked one.
- **The bytes of such an artifact are read without being hashed again,** and decoded without the canonical re-serialisation they already passed.
- **`voice.prepare` reads its block from kept block texts,** two books within 128 MiB. They give what a search of the decoded book gives, its errors included.
- **A JSON artifact is hashed once on its first check,** not once from its file and once from its bytes.
- **The digest cache drops its oldest paths when full,** 4,096 of them, instead of emptying itself at 128.

**Checked on the Mac:**
- **Tests:** 35 unit (12 new), 1 memory and 24 integration tests pass, 5 ignored. Clippy and rustfmt are clean.
- **The new tests fail when they should.** Each of four deliberate breakages fails at least one: the closure never trusted, bytes never taken as verified, a kept closure's grants not checked, a changed file still trusted.
- **Same artifacts as 1.1.1:** on a 67 MB synthetic closure, the render request, realized text map and audio of six passages have the same digests from `cbfbb7f` and from `2098948`.
- **Time outside the model** (`tests/passage_cost.rs`, release build, the same closure, a 250 ms test tone for speech):

| One passage's three Voice calls | 1.1.1 (`cbfbb7f`) | `2098948` |
|---|---|---|
| First passage of a process | 1,021 ms | 395 ms |
| Each later passage | about 848 ms | **about 84 ms** |

**Measured on the emulator** (`emulator-5554`, AVD `Wisper_API_36`, the omnibus imported with 1.5.2, windowed, 5 minutes of preparation with nothing playing; app 1.5.7, then app 1.5.8 `4ae2c36`, which only swaps the Voice library):

| | App 1.5.7 | App 1.5.8 |
|---|---|---|
| Recordings in 5 minutes | 38 | **149** |
| One recording | 7.79 s | **2.01 s** |
| Audio per second of preparation | 0.43 s | **1.66 s** |
| `voice.prepare` | 2.14 s | **0.042 s** |
| `voice.synthesize` | 2.97 s | **0.49 s** |
| `voice.timing` | 0.86 s | **0.027 s** |
| Conductor `command_bounded`, two per recording | 1.05 s | 0.62 s |
| `:preparation` peak | 1.39 GB | 1.40 GB |

- **No error in either run:** no crash and no revision conflict.
- **The model on this emulator:** 0.49 s for 3.3 s of audio, on the Mac's cores. The phone's figure is still unknown.
- **The Conductor is now 63% of a recording.**
- **Not explained:** why the Conductor's commands got faster too. Voice no longer hashes beside them; that was not checked.
- **The audio is counted from the takes.** `bench/android/prep_rate.sh` runs the app's test and collects the take records written during the run. `native_timing.py` adds up their frames. The test's own playlist stayed at 37 passages in every run, so its average is only a rough figure.
- **Raw files:** `work/phase4/prep-rate-emu-1.5.7/` and `prep-rate-emu-1.5.8/`.

**Not done:**
- The same passage synthesised by both libraries on a device. The phone runs are in [The phone runs](#the-phone-runs-2026-11-21-and-22).
- A Voice release number. `2098948` is still 1.1.1, and its outputs are 1.1.1's.

## Step 2: the Conductor verifies an unchanged artifact once per process (2026-11-21)

**What changed:** Conductor `f57c7d2` (branch `fix/verify-once-per-process`, worktree `wb-worktrees/conductor-verify-once`, cut from 1.4.3 `1438d37`, still version 1.4.3, not pushed). A parallel worker of this session wrote it while step 1 was being written. Its diff was read here, and its tests were run again here.
- **A record of what the process verified:** by store path and full reference, with the file each artifact was read from and the references it names. 16,384 entries, oldest out first. No bytes and no grant.
- **A command takes a reference as verified, with its whole closure,** when every member is recorded, each file is the same file, and the command grants every member.
- **A member the command does not grant** sends the closure to a full verification, which gives that verification's error.
- **A file is recorded only once its last change is two seconds old.** A filesystem stamps files from a clock that ticks, so a rewrite inside the tick of the last change keeps the same times. Voice and Cast do not have this rule.
- **Still read on every command:** the command's own roots, and what it reads for content, such as the script, the realized text map and a take's audio. These are small.
- **Not covered (read by the worker, not measured):** `adopt_script_fragment`, `adopt_analysis` and `open_book` still read their whole closure.

**Checked on the Mac:**
- **Tests:** 308 pass, 4 ignored (296 and 3 before). No earlier test was changed.
- **The new tests fail when they should:** 9 of the 12 new ones fail when the record answers "not verified".
- **Same results:** two books, one of which forgets the record before every call, give the same receipts, stored rows and bounded reads.
- **Clippy** stops on three findings that were there before, none in this change. Rustfmt is clean.
- **Time** (`tests/verify_once_timing.rs`, release build, 51 MB of JSON and 51 MB of model files): twenty commands took 4,055 ms before and 464 and 478 ms after.

**Measured on the emulator** (the same device, book and test as step 1; app 1.5.9 `806ea16` swaps the Conductor library too):

| | App 1.5.7 | App 1.5.8 | App 1.5.9 |
|---|---|---|---|
| Recordings in 5 minutes | 38 | 149 | **317** |
| One recording | 7.79 s | 2.01 s | **0.94 s** |
| Audio per second of preparation | 0.43 s | 1.66 s | **3.67 s** |
| Conductor `command_bounded`, two per recording | 1.05 s | 0.62 s | **0.069 s** |
| `voice.synthesize` | 2.97 s | 0.49 s | 0.52 s |
| `:preparation` peak | 1.39 GB | 1.40 GB | 1.55 GB |

- **No error:** no crash and no revision conflict. Three passages with nothing to read were left out.
- **What a recording is made of now, on the emulator:** speech synthesis 55%, the two commands 15%, the app's own work between native calls 12%, pages and heads 10%, `voice.prepare` and `voice.timing` 7%.
- **One call at a time, still:** 85% of the wall time. Steps 3 and 4 are what change that.
- **The higher peak** was not looked into. The run prepared twice as many passages.
- **Raw files:** `work/phase4/prep-rate-emu-1.5.9/`.

**On the phone:** see the next section.

## The phone runs (2026-11-21 and 22)

**How:** the owner's Nothing Phone (3) and the omnibus imported earlier. Each run is 15 minutes of preparation with nothing playing, made with `bench/android/prep_rate.sh` (`SCREEN=on` wakes the screen whenever it goes off; `SCREEN=off` turns it off first). The phone was not charging unless the table says so. Runs were made on the owner's "Yes, phone is free", and the owner used the phone during two of them. Raw files: `work/phase4/prep-rate-phone-*/`.

**App 1.5.9 stopped after 9 min 52 s (measured).** At chapter 3's first passage, the import worker's `adopt_script_fragment` failed with `unaccepted_character`.
- **Why (read):** Cast's English speaker ranker names a speaker as a `candidate` decision with `evidence: []` (`whisperbook-cast` `src/ranker.rs`).
  - The app accepted only the candidates that had evidence.
  - The Conductor's planner puts every candidate decision in the Script. It refuses a fragment whose candidate was never accepted (`whisperbook-conductor` `src/authority_windows.rs`).
- **Steps 1 and 2 did not cause it:** apps 1.5.8 and 1.5.9 changed no app code.
- **The fix is app 1.5.10** `36197c1` (`whisperbook-android`, branch `integrate/long-book-1.5.1`, not pushed). Every candidate decision is accepted, with or without evidence; alternatives still are not. A new device test failed on the phone with 1.5.9's code and passes with 1.5.10's.

**Measured:**

| | 1.5.7 (phase 3) | 1.5.9 | 1.5.10 | 1.5.10 | 1.5.10 |
|---|---|---|---|---|---|
| Screen | unlocked | locked, woken every 10 s | locked, woken every 10 s; the owner unlocked it halfway | unlocked, app in front | off |
| Charging | yes | no | no | from minute 10 | no |
| Prepared | 15 min | 9 min 52 s, then stopped | 15 min | 15 min | 15 min |
| **Audio per second of preparation** | 0.35 (rough) | 1.13 | **1.20** | **1.23** | **0.14** |
| One recording, main worker | 9.61 s | 2.83 s | 2.73 s | 3.83 s | — |
| `voice.synthesize` | 3.46 s | 1.36 s | 1.32 s | 1.86 s | — |
| `voice.prepare` | 2.17 s | 0.188 s | 0.151 s | 0.155 s | — |
| `voice.timing` | 0.65 s | 0.099 s | 0.088 s | 0.094 s | — |
| Conductor `command_bounded`, two per recording | 1.29 s | 0.198 s | 0.222 s | 0.313 s | — |
| Conductor `head`, five per recording | 0.125 s | 0.023 s | 0.033 s | 0.050 s | — |
| `:preparation` peak | 2.10 GB | 1.43 GB | 1.65 GB | 1.67 GB | — |
| Lowest available memory | 5.8 GB | 7.10 GB | 7.18 GB | 7.19 GB | — |
| Thermal status, at most | 1 | 0 | 1 | 1 | — |

- **How the audio is counted:** from the take records written during each run, over the whole run, across worker processes. 1.5.7's figure is rough: it uses the playlist's average passage.
- **The longer recordings in the unlocked run** are partly longer passages: 4.27 s of audio each, against 3.27 s.
- **No error in the three 1.5.10 runs with the screen on.** Preparation went past chapter 3 into chapter 4. Two passages with nothing to read were left out.

**What the screen-on runs say (measured, one run each):**
- **Steps 1 and 2 hold on the phone:** about 3.4 times 1.5.7's audio per second. `voice.prepare` fell from 2.17 s to 0.15 s, and a command from 1.29 s to 0.22 s.
- **Speech synthesis is now half of a recording:** 48% of the wall time in each 1.5.10 run.
- **Still one native call at a time** for 88% of the wall time. The app's own code between calls takes 9%. Steps 3 and 4 are what change that.
- **Using the phone slows preparation.** In the woken run, while the phone stayed locked, a recording took 2.50 s with the prime core at about 2.8 GHz. After the owner unlocked the phone, it took 3.04 s, with that core at about 1.9 GHz. The unlocked run was slower again, with thermal status 1 and the battery at 38 °C.
- **The steps' own phone checks:**
  - Step 1: `voice.timing` is under 0.1 s (0.088). `voice.prepare` is not (0.151).
  - Step 2: a command is not under 0.2 s (0.222 and 0.313 with 1.5.10; 0.198 with 1.5.9).
  - Neither was looked into further.

**With the screen off, preparation nearly stops (measured).**
- **What the phone did:** its battery history (`dumpsys batterystats --history`, kept in the run's folder) shows the screen going off at 00:29:01.
  - From 00:29:03 the CPU suspended between bursts, woken by adb's Wi-Fi traffic.
  - At 00:31:41 the phone entered full Doze, and Wi-Fi went off.
  - From then on, the CPU ran 0–7 s a minute.
- **What preparation made:** 14 recordings before 00:31:41, at 0.36 s of audio per second. In the 14.7 minutes after, it made 18, at 0.08. The timing log and the samples stop when Wi-Fi went off.
- **Why (read):** the app holds no wake lock (no `PowerManager` use in `app/src/main`). Its foreground service keeps the process alive, but does not keep the CPU awake.
- **The fix is step 2b (proposed).** Whether Android, and this phone's system, honour a foreground service's partial wake lock in Doze is unknown until measured.

**Against the check:**

| | Check | Measured | |
|---|---|---|---|
| 1. Screen on | ≥ 1.5 | 1.20–1.23 | not met |
| 2. Screen off, not charging | ≥ 1.0 | 0.14 | not met: no wake lock |
| 3. The same audio as the serial path | | | nothing to compare yet: no parallel path |
| 4. Memory | peak < 3 GB, ≥ 4 GB available | 1.67 GB, 7.10 GB | met |
| 5. Heat | thermal status ≤ 1 | 1 | met |

## Step 2b: preparation and import keep the CPU running (2026-11-22)

**Why:** with the screen off, app 1.5.10 made 0.14 s of audio per second on the phone. Its foreground services kept their processes alive, but nothing kept the CPU running (see above).

**What changed:** app 1.5.11 `5bdc3d6` (`whisperbook-android`, branch `integrate/long-book-1.5.1`, not pushed). The native libraries are 1.5.10's.
- **`KeepAwake`** wraps a partial wake lock.
  - `hold` takes it for 30 minutes.
  - `renew`, called on progress, takes it again for another 30 minutes, at most once a minute and only while it is held.
  - A worker that hangs lets the phone sleep 30 minutes after its last progress.
- **The preparation worker** holds `whisperbook:preparation` for a run, and renews it with each "preparing" status.
- **The import worker** holds `whisperbook:import` for an attempt, and renews it with each import status.
- **Both release their lock** when the work ends and when their service is destroyed.
- **The manifest declares `WAKE_LOCK`,** which `media3-exoplayer` already merged in.

**Checked:**
- 6 new unit tests.
- A new device test: `dumpsys power` lists the lock while it is held and not after release. It fails when `acquire` is made to do nothing.
- 205 unit tests pass. Lint has 0 errors and 8 warnings, as before.
- **On the emulator,** 3 minutes of preparation with the screen off: the lock is listed in all 18 samples taken while the worker ran, and no lock after the run. 162 recordings, no error. This emulator never suspends its CPU, so its 2.97 s of audio per second says nothing about the screen-off rate.
- **The sampler:** `bench/android/prep_rate.sh` now records the workers' wake locks every 10 s, with `:disabled` when the system ignores one.

**Measured on the phone** (the owner's "Yes, run it"; 2026-11-22 13:35–13:51, screen off, not charging, the same book and test as the earlier phone runs):

| Screen off, not charging | 1.5.10 | 1.5.11 |
|---|---|---|
| Audio per second of preparation | 0.14 | **1.24** |
| The same, in full Doze | 0.08 | **1.23** |
| CPU running, per minute in Doze | 0–7 s | **60 s** |
| Recordings | 32 in 15 min | 213 in 9 min 43 s, then done |
| `voice.synthesize` | — | 1.18 s |
| Conductor `command_bounded`, two per recording | — | 0.300 s |
| `:preparation` peak | — | 1.48 GB |

- **The lock held in Doze.** The battery history shows `whisperbook:preparation` taken at the worker's start, and the phone in full Doze 2 min 37 s later. The CPU still ran every second until the worker stopped.
- **`dumpsys power` listed the lock** in all 56 samples taken while the worker ran. It was never disabled, and it was gone after the run.
- **The run ended early, and normally.** 583 s in, preparation reported "Ready to listen": every chosen chapter is now prepared on the phone. The worker stopped, and its lock went with it. The rate is over those 583 s.
- **Screen off now matches screen on:** 1.24, against 1.20–1.23 for 1.5.10 with the screen on.
- **Battery:** 71% to 67% over the 10 minutes of preparation. The battery reached 37 °C at most, and thermal status 1 at most.
- **Memory:** at least 6.51 GB available.
- **One interruption:** the power key woke the screen for about 3 s at 13:43:57, which ended Doze until 13:46:37. During the Doze minutes before it, the rate was 1.23.
- **Not exercised:** the import worker's lock. No chapter went to `:import`.
- **Raw files:** `work/phase4/prep-rate-phone-1.5.11-screen-off/`, with `notes.txt`.

**Against the check, now:**

| | Check | Measured | |
|---|---|---|---|
| 1. Screen on | ≥ 1.5 | 1.20–1.23 (1.5.10) | not met |
| 2. Screen off, not charging | ≥ 1.0 | 1.24 (1.5.11) | met |
| 3. The same audio as the serial path | | | nothing to compare yet: no parallel path |
| 4. Memory | peak < 3 GB, ≥ 4 GB available | 1.67 GB, 6.51 GB | met |
| 5. Heat | thermal status ≤ 1 | 1 | met |

## Step 3: the next passage is voiced while the last one's commands run (2026-11-22)

**Why (measured, phone, 1.5.11):** a recording was about 1.4 s of Voice work (`voice.prepare` 0.12 s, `voice.synthesize` 1.18 s, `voice.timing` 0.08 s), then about 1.2 s of Conductor work and the app's own. One native call was in flight 90% of the time.

**What changed:** app 1.5.12 `cf7756a` (`whisperbook-android`, not pushed). Windowed preparation only.
- **A voice lane:** one long-lived thread runs each passage's Voice work: render request, take and its checks, then timing.
- **Voicing ahead:** the loop reads two work items. Once passage N's Voice work is done, the lane starts N+1's while the loop runs N's `accept_artifacts`, `adopt_take` and playlist.
- **`Lookahead` holds that one piece of work ahead:**
  - It is used only for the very same work item, compared as canonical JSON. Anything else drops it, and the item is voiced again.
  - The check before `adopt_take` is unchanged.
  - A failure ahead reaches the loop when it takes that item.
  - The loop returns only once work ahead has stopped.
- **`PassageWork`:** each item gets its own copy of the Voice settings, with the loop's seed and variant rules. A dropped item's changes to them are undone.
- **Not done (proposed in the plan, not needed for this step):** a lane of its own for the Conductor. The loop's coroutine runs the Conductor's calls, as before.

**Checked:**
- 9 new unit tests for `Lookahead`, and 6 new device tests for `PassageWork`.
- 214 unit tests pass. Lint has 0 errors and 8 warnings, as before.
- **Same audio, measured:** both runs started from one emulator snapshot (`pre-step3`) and prepared for 3 minutes.
  - Every one of the 174 passages that 1.5.11 made was made again by 1.5.12, from the same render request, with byte-identical audio.
  - No passage has a second take, and nothing was dropped.

| `emulator-5554`, the same 174 passages | 1.5.11, serial | 1.5.12, voiced ahead |
|---|---|---|
| Time | 175.4 s | **119.2 s** |
| Audio per second of preparation | 3.37 | **4.96** |
| Two native calls in flight | 2.7% of the time | **46%** |
| No call in flight (the app's own code) | 9.9% | 2.6% |
| `:preparation` peak | 1.29 GB | 1.29 GB |

- **Raw files:** `work/phase4/prep-rate-emu-1.5.11-serial/` and `prep-rate-emu-1.5.12-ahead/`. An earlier 1.5.12 build, without the drop log, gave the same result: `prep-rate-emu-1.5.12-ahead-first/`.

**Estimate for the phone (proposed, not measured):**
- On the phone the two halves are about equal, so voicing ahead could bring a recording from 2.7 s to about 1.5 s. That would be about 2 s of audio per second.
- The emulator gained less than the halves suggest, because synthesis there is most of a recording.

**Measured on the phone** (the owner's "Yes, run it"; 2026-11-22 14:28–14:43, 15 minutes, screen on with the app in front, not charging):
- **The book:** the next listening session was chosen first, through the app's "Prepare the next listening session?" (chapter id `chapter-5`, about 79 minutes).
- **The import lock, seen on the phone for the first time:** the import worker held `whisperbook:import` while it attributed that chapter, about 20 s. Then preparation started.

| Screen on, not charging | 1.5.10 (chapters 3–4) | 1.5.12 (chapter 5) |
|---|---|---|
| Audio per second of preparation | 1.20–1.23 | **1.36** |
| One recording | 2.73–3.83 s | 2.59 s |
| Two native calls in flight | about 3% | **59.5%** |
| `voice.synthesize` | 1.32–1.86 s | 1.47 s |
| Conductor `command_bounded`, two per recording | 0.222–0.313 s | **0.518 s** |
| Conductor `head`, five per recording | 0.033–0.050 s | 0.084 s |
| `:preparation` peak | 1.65–1.67 GB | 1.74 GB |

- **The run itself:** no work ahead was dropped. There was no error, and one passage with nothing to read was left out.
- **Where a recording's 2.6 s go now (measured, per recording):**
  - **The loop's lane, about 2.1 s:**
    - two commands, 1.06 s;
    - five heads, 0.43 s;
    - pages, 0.47 s;
    - grants and closures, 0.12 s.
  - **The voice lane, about 1.7 s:** synthesis 1.47 s, `voice.prepare` 0.16 s, `voice.timing` 0.09 s.
- **Why the commands are slower (measured):**
  - **Contention:** a command took 0.541 s while a synthesis ran beside it (589 calls), and 0.408 s alone (123 calls).
  - **Growth:** even alone, a command now takes about 0.41 s, against 0.22–0.30 s in the earlier runs, which had less of the book prepared. This is the growth noted in the plan (read, Conductor 1.4.3): every command decodes and rewrites the whole book state.
- **Heat:**
  - Synthesis took 1.24 s for the first 6 minutes, then 1.45–1.69 s.
  - From about 14:31 the prime core was capped at 2.52 GHz instead of 3.21.
  - From about 14:34 the phone was at thermal status 1. The battery reached 40 °C.
- **Battery:** 64% to 55% in 15 minutes with the screen on.
- **Not measured:** 1.5.11 at the same point in the book. Without a snapshot on the phone, this run's gain over the serial loop there is unknown. The emulator's equal-state comparison is above.
- **Raw files:** `work/phase4/prep-rate-phone-1.5.12-screen-on/`, with `notes.txt`.

**What it says (proposed):**
- **The loop's lane is now the critical one.** Voicing ahead cannot gain more until the Conductor's side of a recording is under the voice lane's 1.7 s.
- **Step 3b:** find why a command grows with the book, and fix it in the Conductor. Cut the heads per recording in the app. Publish the playlist less often than once per recording only if playback never runs short.
- **Step 4 waits.** More synthesis lanes would add load to the lane that is already waiting.

**Not run:**
- The phone with the screen off.
- A run that drops work ahead, such as a correction or a change of chapter during preparation.
- The system-voice path.

## Step 3b: why a Conductor command grows with the book (2026-11-22)

**The owner's go-ahead:** "Yes, start 3b".

**Profiled (measured):**
- **How:** `simpleperf` (cpu-clock, frame-pointer call graphs, 500 Hz) on the emulator for 90 s of preparation with app 1.5.12. 36,472 samples fell on the thread that makes the Conductor calls, 80% of them inside the Conductor. Raw files are in `work/phase4/conductor-profile-emu/`, with each sample's call chain.
- **The emulator's book:** 922 lines in a 3.58 MB state row, 2.9 MB of it the lines. Each prepared line adds about 3 KB.

| Share of the Conductor thread's samples | |
|---|---|
| Commands (`command_internal`) | 45.4% |
| └ `rebuild_overlays` | 24.5% (54% of a command) |
| └ `refresh_wanted`: three keys per line, canonical JSON and SHA-256 | 18.4% |
| └ decoding and encoding the whole state, and SQLite | about 11% |
| Pages | 18.2%: decoding the whole state (40%), checking each row's size (27%) |
| Heads | 15.4%: decoding the whole state (60%) and freeing it (30%) |

**Why (read, Conductor `f57c7d2`):**
- **Every passage's render registration rebuilt the whole book.** `accept_artifacts` always ran `rebuild_overlays` and `refresh_script`. These recompute every covered line's speaker, voice binding and keys, then match each line against the previous copy of the whole list.
- **A render request feeds neither.** `adopt_take` does not rebuild.
- **Every command, head and page decodes the whole state** from one JSON row. Every command also encodes the whole state and writes it back.

**Changed (first part):** Conductor `ad52c88` (branch `perf/command-cost` on `f57c7d2`, still 1.4.3, not pushed) and app 1.5.13 `7856923` (`whisperbook-android`, not pushed; no app code; it was `503f361` before its phone result was added).
- **No rebuild for render requests:** an `accept_artifacts` of render requests alone skips the rebuild and the script projection. It still binds the render and resumes progressive playback.
- **Fewer keys:** `refresh_wanted` computes its two legacy keys only when the wanted key changed. Exactly equivalent: an unchanged key leaves the line as it is.
- **No quadratic search:** the rebuild finds each line's earlier copy through an index by id.

**Checked:**
- **Conductor tests:** 310 pass, 4 ignored.
  - A render-only acceptance does not rebuild. This test fails against the old behaviour.
  - Two books given the same 13 steps keep the same state and receipts after each step, one of them through the full rebuild. The steps are takes, playback, a heard line, a correction, a later window, a restart, an undo and a voice change. After the fixture's setup the scenario accepts only render requests, so it checks the changed case and nothing wider.
- **The readings cache in tests:** under `cfg(test)` it is per test thread. Shared, the new test's book made the count tests beside it read their reading again.

| `emulator-5554`, 3 minutes, from the snapshot `pre-step3` | 1.5.12 | 1.5.13 |
|---|---|---|
| Conductor `command_bounded` | 0.118 s | **0.060 s** |
| The same 174 passages took | 119.2 s | 118.1 s |
| Recordings | 236 | 238 |

- **The same audio:** byte-identical with 1.5.12 on 236 passages, and with 1.5.11 on 174.
- **Synthesis is the slower lane on the emulator,** so the rate barely moves there.

**Estimate for the phone (proposed):**
- The two commands of a recording took 1.06 s there. At half, the Conductor's side of a recording would be about 1.6 s, under the voice lane's 1.7 s.
- That would make about 1.9–2.0 s of audio per second, if the lanes compete no more than they did.

**Measured on the phone** (the owner's "Yes, run it"; 2026-11-22 15:10–15:26, 15 minutes, screen on with the app in front, not charging, chapter 5 after 1.5.12's run):

| Screen on, not charging, chapter 5 | 1.5.12 | 1.5.13 |
|---|---|---|
| Audio per second of preparation | 1.36 | **1.79** |
| One recording | 2.59 s | 2.16 s |
| Conductor `command_bounded`, two per recording | 0.518 s | **0.219 s** |
| Conductor `head`, five per recording | 0.084 s | 0.102 s |
| `voice.synthesize` | 1.47 s | 1.50 s |
| Two native calls in flight | 59.5% | 61.0% |
| Thermal status, at most | 1 | **2** |

- **The estimate held:** 1.79 against about 1.9–2.0 proposed.
- **The voice lane is the slower one again:** about 1.74 s per recording, against about 1.6 s for the loop's Conductor calls.
- **The loop's lane:** commands take 0.44 s per recording, heads 0.51 s and pages 0.55 s. Heads and pages are mostly decoding the whole state.
- **The run itself:** no work ahead was dropped. There was no error, and the memory peak was 1.60 GB.
- **Heat:**
  - Thermal status reached 1 about 4 minutes in, and 2 from 13 minutes in (15:23:22) to the end.
  - The prime core was capped at 2.52 GHz, then 2.40 GHz. The battery reached 41 °C.
  - The rate held at 77–89 recordings every 3 minutes.
- **Battery:** 52% to 43% in 16 minutes, with the screen on.
- **Raw files:** `work/phase4/prep-rate-phone-1.5.13-screen-on/`, with `notes.txt`.

**Against the check, now:**

| | Check | Measured | |
|---|---|---|---|
| 1. Screen on | ≥ 1.5 | 1.79 (1.5.13) | met |
| 2. Screen off, not charging | ≥ 1.0 | 1.24 (1.5.11; not run with 1.5.12 or 1.5.13) | met |
| 3. The same audio as the serial path | | byte-identical on the emulator, 174 passages (1.5.12 and 1.5.13 against 1.5.11) | met on the emulator |
| 4. Memory | peak < 3 GB, ≥ 4 GB available | 1.74 GB, 6.51 GB | met |
| 5. Heat | thermal status ≤ 1 | 2 in the last 3 minutes, screen on (1.5.13) | not met |

**Second part (proposed, not written):**
- **Reuse decoded state:** heads and pages decode the same state row again and again. A process cache of the decoded state, used while the stored row is byte for byte the same, would remove most of those decodes.
- **Fewer heads in the app:** it asks for five heads per recording. Some could be the same head.

## Step 3b, second part: an unchanged book is decoded once (2026-11-22)

**The owner's go-ahead:** "Yes, start it".

**Why (measured, phone, 1.5.13):**
- The loop's Conductor calls took about 1.6 s per recording. Heads took 0.51 s of it and pages 0.55 s.
- Each head, page and command decoded the book's whole stored state from its JSON row: about eleven times per recording.

**What changed:** Conductor `f3d0bac` (branch `perf/command-cost`, on `ad52c88`, still 1.4.3, not pushed) and app 1.5.14 `3bb1ff3` (`whisperbook-android`, not pushed; no app code; it was `e7c2beb`, then `1980030`, before its phone results were added).
- **Kept states:** the process keeps the last two book states it decoded or stored, each with the exact stored row it is.
- **Reuse:** a head, page, work view or command whose row is that row, byte for byte, takes the kept state. A command keeps the state it stored, with the row it wrote.
- **The reading:** a kept state's reading is unloaded first. A reuse is therefore what decoding the row gives, and still reads and verifies the reading when it needs it. The integrity test that corrupts the stored reading still passes.

**Checked:**
- **Conductor tests:** 312 pass, 4 ignored.
  - A head, two pages and a head of an unchanged book decode it once; they decoded it 4 times before.
  - A head after a command decodes nothing; it decoded once before.
  - A row changed by another connection is decoded, and its change seen.
  - In tests, every reuse in the whole suite is checked against decoding its row again.

| `emulator-5554`, 3 minutes, from the snapshot `pre-step3` | 1.5.13 | 1.5.14 |
|---|---|---|
| Conductor `head`, five per recording | 0.016 s | **0.005 s** |
| `page (work)`, two per recording | 0.013 s | **0.002 s** |
| `command_bounded`, two per recording | 0.060 s | 0.046 s |
| All Conductor calls | 72.5 s | **43.7 s** |
| The same 174 passages took | 118.1 s | 115.9 s |
| `:preparation` peak | 1.32 GB | 1.26 GB |

- **The same audio:** byte-identical with 1.5.11, 1.5.12 and 1.5.13 on every passage they share.
- **Synthesis is the slower lane on the emulator,** so the rate moves little there.
- **Raw files:** `work/phase4/prep-rate-emu-1.5.14/`.

**Estimate for the phone (proposed):**
- If heads and pages fall there as on the emulator, the loop's Conductor calls would take about 0.8 s per recording instead of 1.6 s.
- The rate would then be set by synthesis, at about 1.8–2.0 s of audio per second.
- The gain to look for is less work, and so less heat, per minute of audio.

**Measured on the phone** (the owner's "Yes, unplugged now"; 2026-11-22 15:42–15:58, 15 minutes, screen on with the app in front, not charging, chapter 5 after 1.5.13's run):

| Screen on, not charging, chapter 5 | 1.5.12 | 1.5.13 | 1.5.14 |
|---|---|---|---|
| Audio per second of preparation | 1.36 | 1.79 | **1.93** |
| Recordings in 15 minutes | 347 | 417 | 512 |
| One recording | 2.59 s | 2.16 s | 1.76 s |
| Conductor `command_bounded`, two per recording | 0.518 s | 0.219 s | 0.155 s |
| Conductor `head`, five per recording | 0.084 s | 0.102 s | **0.022 s** |
| `page (work)`, two per recording | 0.070 s | 0.086 s | **0.011 s** |
| `voice.synthesize` | 1.47 s | 1.50 s | 1.35 s |
| Thermal status while preparing, at most | 1 | 2 | **1** |
| Battery temperature, at most | 40 °C | 41 °C | 40 °C |

- **Where a recording's 1.76 s go:**
  - The loop's Conductor calls now take about 0.8 s: commands 0.31 s, heads 0.11 s, pages 0.25 s, grants and closures 0.1 s.
  - The voice lane takes about 1.58 s and sets the pace.
- **The run itself:** no work ahead was dropped, and there was no error. Two passages with nothing to read were left out.
- **Heat:**
  - Thermal status stayed at 1 in every sample while the worker ran. It reached 2 in the four samples just after it stopped (15:58:02–15:58:33), then went back to 1.
  - 1.5.13 reached 2 thirteen minutes in, while preparing.
- **Battery:** 50% to 41%, the same as 1.5.13 used for 8% less audio. That is coarse, at the battery's 1% steps.
- **Passage lengths:** the passages were shorter than in 1.5.13's run, 3.38 s of audio each against 3.85 s. Audio per second takes that into account.
- **Raw files:** `work/phase4/prep-rate-phone-1.5.14-screen-on/`, with `notes.txt`.

**Against the check, now:**

| | Check | Measured | |
|---|---|---|---|
| 1. Screen on | ≥ 1.5 | 1.93 (1.5.14) | met |
| 2. Screen off, not charging | ≥ 1.0 | 1.24 (1.5.11; not run since) | met |
| 3. The same audio as the serial path | | byte-identical on the emulator with 1.5.12–1.5.14 | met on the emulator |
| 4. Memory | peak < 3 GB, ≥ 4 GB available | 1.60 GB, 6.97 GB | met |
| 5. Heat | thermal status ≤ 1 | 1 while preparing; 2 for half a minute just after (1.5.14, screen on) | met while preparing, at the limit |

**What it says (proposed):**
- **More synthesis lanes (step 4) would add heat** to a run that is at the limit. It waits, unless the owner raises the speed target.
- **Screen off is the case that matters for listening,** and it has had no run since 1.5.11. It is next.

**Measured on the phone, screen off** (the owner's "Yes, run it"; 2026-11-22 16:13–16:29, 15 minutes, not charging, started once the battery had cooled to 31 °C; chapter id `chapter-6`, chosen in the app just before):
- **Setup before the 15 minutes:**
  - A 2-minute preparation finished chapter 5 (`work/phase4/prep-finish-chapter-5/`, not a measurement), so the app offered the next session, which was accepted in the app.
  - The app was then stopped, so that nothing prepared while the phone cooled.
- **Timeline:**
  - The import attributed chapter 6 with the screen off, holding `whisperbook:import`, the first time that lock was seen working with the screen off.
  - Full Doze came at 16:14:20. The first recording came 139 s after the screen went off.
  - At 16:22:36 the phone was picked up (`NODOZE pickup`), and the screen stayed on to the end with the phone in use.

| 1.5.14, not charging | Screen off, to the pickup | After the pickup, phone in use | Whole run |
|---|---|---|---|
| Audio per second of preparation | **2.40** | 1.76 | 1.88 (chapter start included) |
| Recordings | 204 in 7.0 min | 184 in 6.0 min | 388 |
| Thermal status | 1 after about 4 min, **2 after 9 min** | 2, then **3** after 13 min | |

- **Screen off is faster:** 2.40 against 1.93 with the screen on. The prime core stayed at 3.2 GHz until thermal status 2.
- **The run itself:**
  - Memory: a 1.90 GB peak and at least 4.90 GB available, with the phone in use.
  - The battery went from 38% to 29% and reached 42 °C.
  - No error state. The runner's "OK" line was lost when adb dropped, but the test wrote its result file.
- **Why the heat is not managed (read):**
  - The app never reports the thermal state to the Conductor (`set_conditions`).
  - The Conductor stops handing out work only at "critical".
  - Preparation therefore runs at full speed until the phone is hot.
- **Raw files:** `work/phase4/prep-rate-phone-1.5.14-screen-off/`, with `notes.txt`.

**Against the check, now (1.5.14):**

| | Check | Measured | |
|---|---|---|---|
| 1. Screen on | ≥ 1.5 | 1.93 | met |
| 2. Screen off, not charging | ≥ 1.0 | 2.40 | met |
| 3. The same audio as the serial path | | byte-identical on the emulator | met on the emulator |
| 4. Memory | peak < 3 GB, ≥ 4 GB available | 1.90 GB, 4.90 GB (phone in use) | met |
| 5. Heat | thermal status ≤ 1 | 2 after 9 min with the screen off; 2 just after 15 min with the screen on | **not met** |

**Step 3c, pacing by heat (proposed, for the owner to decide):**
- **The room for it:** both speeds are above their targets: 2.40 against 1.0 with the screen off, and 1.93 against 1.5 with the screen on.
- **How:** the app reads the thermal status, or Android's thermal headroom, between passages, and waits while it is high. It also reports the state to the Conductor, which already stops work at "critical".
- **Open for the owner:**
  - Where to pace: at thermal status 2, or earlier by headroom.
  - Whether a slower but cool preparation is wanted while listening.

## Step 3c: preparation waits while the phone is hot (2026-11-22)

**The owner's go-ahead:** "Yes, start 3c". The owner did not choose the threshold or the speed to give up, so the defaults below are proposed and can be changed.

**What the phone reports (read, `dumpsys thermalservice`, Android 17):**
- **The thermal status follows the skin temperature:** 1 ("light") at 39 °C, 2 ("moderate") at 43 °C, 3 ("severe") at 44 °C.
- **The published headroom thresholds** are 0.833, 0.967 and 1.0 for those statuses. One degree of skin is about 0.033 of headroom.
- **The CPU cores** throttle at 105 °C. That is not what set the thermal status in these runs.

**What changed:** app 1.5.15 `6f5a301` (`whisperbook-android`, not pushed; no native change).
- **When to wait:** before voicing a passage, `HeatPace` reads Android's 10-second headroom forecast. The phone counts as hot within 0.03 of the headroom of status 2, or at status 2. The loop then voices nothing ahead.
- **How long:** it waits, checking every 10 s, until the headroom is 0.07 below status 2 and the status is at most 1. A pause lasts 5 minutes at most.
- **What the user sees:** the notice says "Letting the phone cool down", and each wait is logged.
- **Phones that report less:**
  - Without published thresholds, 0.967 is assumed.
  - Without a headroom, the status alone decides.
  - A phone that reports neither is never paced.
- **Android's rate limit:** it refuses a second headroom within a second, so a reading under 2 s old is reused.
- **Not done:**
  - The app still does not report the thermal state to the Conductor (`set_conditions`).
  - A long wait is not cut short when the listener is about to run out of prepared audio.

**Checked:**
- 8 unit tests and 2 device tests. 222 unit tests pass in all. Lint has 0 errors and 8 warnings, as before.
- **On the emulator, which reports thermal status 0,** a 3-minute run from the snapshot never waited, and its takes are byte-identical with 1.5.14's on all 199 passages.
- **The host, not the pacing, set the speed:** that run made 199 recordings against 243 for 1.5.14 earlier in the day. 1.5.14 run again just after made 183, with the Mac's load average at 8.4.

**The sampler:** `bench/android/prep_rate.sh` now records the skin temperature, which sets the phone's thermal status.

**Estimate for the phone (proposed):**
- With the screen off, preparation reached the moderate status's skin temperature in about 9 minutes, at 2.40 s of audio per second.
- Pacing should hold the skin near 42 °C, preparing about half the time once warm. That would be roughly 1.2–1.6 s of audio per second over 15 minutes, still above the check's 1.0.

**Measured on the phone** (the owner's "Yes, run it"; 2026-11-22 16:48–17:04, 15 minutes, screen off, not charging; started at a 31.4 °C skin; chapter id `chapter-6`, after 1.5.14's run):

| Screen off, not charging | 1.5.14 (to the pickup, 7 min) | 1.5.15 (15 min) |
|---|---|---|
| Audio per second of preparation | 2.40 | **1.78** |
| Waiting for the phone to cool | none | 190 s in 4 pauses (21%) |
| Samples at thermal status 2 or more | from 9 minutes on | 11 of 96 (2 at status 3) |
| Skin temperature, at most | (not recorded) | 44.1 °C |

- **The pacing works as written.**
  - It paused 4 times (50, 50, 30 and 60 s), each when the forecast came within about 1 °C of status 2. The skin was then at 41–42 °C.
  - It resumed when the phone had cooled.
- **Each pause began with a jump of the skin reading:** 41.5 to 43.9, 41.4 to 43.5 and 41.7 to 44.1 °C within 10 s, with the CPU idle. The status went to 2 (3 at 44.07 °C) for 20–40 s, then back to 1.
- **The jump follows the load dropping (measured; mechanism unknown):**
  - Busy to idle between two samples: the skin reading changed by +1.34 °C on average (7 times, up to +3.1).
  - Busy to busy: +0.17 °C (67 times).
  - The phone's "skin" looks like an estimate from internal sensors that reads higher when the CPU stops.
- **The run itself:** the system woke the screen at the start for about 2 minutes (`Wake-up from dozing`); then it stayed off. There was full Doze from 16:53, and no error. The battery went from 28% to 19%.
- **Raw files:** `work/phase4/prep-rate-phone-1.5.15-screen-off/`, with `notes.txt`.

**Against the check, now:**

| | Check | Measured | |
|---|---|---|---|
| 1. Screen on | ≥ 1.5 | 1.93 (1.5.14) | met |
| 2. Screen off, not charging | ≥ 1.0 | 1.78 (1.5.15, paced) | met |
| 3. The same audio as the serial path | | byte-identical on the emulator | met on the emulator |
| 4. Memory | peak < 3 GB, ≥ 4 GB available | 1.65 GB, 6.69 GB | met |
| 5. Heat | thermal status ≤ 1 | 2 in 11 of 96 samples, 3 in 2 (1.5.15) | **not met** |

**Next (proposed):** pacing without sudden stops.
- **What:** short rests between passages, growing as the forecast nears the limit, instead of long pauses. Rests would start earlier, near 40 °C, so the load falls gradually.
- **Why:** the skin reading jumps when the load stops. A gradual fall should not trigger that jump, if the jump follows the size of the load step. That is unknown.
- **What it would cost:** speed, roughly 1.2–1.5 s of audio per second with the screen off (estimate), still above the check's 1.0.
- **The phone first:** it is at 19%. Its next run needs it charged, then cooled, then unplugged.

## Step 3c, second try: rests that grow as the phone warms (2026-11-22)

**The owner's go-ahead:** "Yes, build it".

**Why (measured, 1.5.15):** each long pause began with a 2–3 °C jump of the skin reading as the CPU stopped, enough to reach status 2 and once 3.

**What changed:** app 1.5.16 `d331cf7` (`whisperbook-android`, not pushed).
- **Rests:** before each passage is voiced, `HeatPace.rest` gives a rest that grows linearly with the 10-second headroom forecast. There is none below 0.10 under the moderate status (about 40 °C of skin on the owner's phone), and up to 6 s at 0.02 under it (about 42.4 °C).
- **Where:** a passage voiced ahead rests on the voice lane, so the Conductor's work for the last passage goes on.
- **The long stop** of 1.5.15 now applies only at the moderate status or its headroom.

**Checked:**
- 10 unit tests; 224 unit tests pass in all.
- 20 device tests pass on the emulator.
- **The emulator reads warm:** its fake thermal HAL puts the moderate status at a 32 °C skin and reports 30.1 °C, a headroom of about 0.90. So 1.5.16 rested 2.75 s before every passage there, as those readings call for: 51 recordings in 3 minutes, with byte-identical audio.
- **Emulator speed figures are paced from this version on.**

**Estimate for the phone (proposed):**
- No rest until about 40 °C.
- Then rests that settle where the heat made balances the heat lost, if the skin reading does not jump when the load falls gradually. That is unknown.
- If it holds, roughly 1.2–1.5 s of audio per second over 15 minutes with the screen off.

## While the phone charged: the two-second rule in Voice and Cast, and a design for step 5 (2026-11-22)

**The owner's request:** "we can proceed with the steps that doesn't require this one while the phone is charging".

### The two-second rule in Voice and Cast (done, not in the app)

**The rule:**
- The Conductor (`f57c7d2`) records a file as verified only once its last change is two seconds old. A filesystem stamps times from a clock that ticks, so a rewrite inside the tick of the last change keeps the same device, inode, length and times.
- Voice and Cast trusted a fingerprint at once, so the three disagreed. This was open item 2.

**Done:**
- **Voice `91c9036`** (`whisperbook-voice`, branch `fix/settled-files` on `2098948`, worktree `wb-worktrees/voice-verify-once`, still 1.1.1, not pushed):
  - `file_fingerprint` gives a fingerprint only for a file whose later of mtime and ctime is two seconds before the clock, read first.
  - The older digest cache keeps only settled files.
  - A new test fails without the rule. 61 tests pass, 6 ignored; clippy and rustfmt are clean.
- **Cast 1.5.3 `da20cb1`** (`whisperbook-cast`, branch `fix/settled-files` on 1.5.2 `a08621c`, new worktree `wb-worktrees/cast-settled`, not pushed):
  - `read_fingerprinted` gives a fingerprint only for a settled file.
  - A new test, a reading book rewritten just before a call is not recorded, fails without the rule. 107 tests pass, 1 ignored; clippy and rustfmt are clean.
- **Neither is in the app yet,** so that 1.5.16's phone run measures the pacing alone.
- **What it costs:** a file younger than two seconds is verified in full again on its next use. For a book, that is only what was written in the last two seconds.

### Step 5: the gap at a chapter boundary (design, proposed)

**What happens today (read, app 1.5.16):**
1. **The handover:** preparation reaches a chosen chapter with no attribution. It starts the import worker (`ChapterPipeline.startNext`) and exits.
2. **The import:** it waits for the preparation process to be gone (`awaitExit`; the comment gives memory as the reason). It then attributes the chapter with Cast on the NPU, and starts preparation again.
3. **The restart:** preparation waits for the import process to exit. It loads the voices again, with every per-process cache empty (Voice's record, the Conductor's kept states), then sets up the chapter.
4. **Characters, one at a time:** preparation accepts each character the chapter names but the book has not bound, one by one (`acceptCharacterProposal`). **Each acceptance runs `cast.reconcile` over the mention sets of the whole book.**

**Measured:**

| Chapter start | What took the time |
|---|---|
| 1.5.14, chapter 6, screen off | the import's attribution 18 s; then five `cast.reconcile`, 11.5, 4.2, 4.7, about 6 and 6 s (logcat); the first recording 139 s after the run began |
| 1.5.10, chapter 4, unlocked | 16 s with no recording; two `cast.reconcile`, 7.3 s each |
| 1.5.7 (phase 3) | 35 s with no recording |

**Proposed, in order of value for effort:**
1. **One reconciliation per chapter, not per character.** Done in app 1.5.17 `cd566b6`; see below.
2. **Preparation stays alive across the boundary.** Done in app 1.5.18 `60b3b0b`; see below.
3. **The next chapter attributed while the current one is voiced.**
   - Start the import for the next chosen chapter while the current one still has, say, ten minutes of audio to prepare.
   - **Memory:** preparation peaks at 1.6–1.9 GB on the phone, and at least 4.9 GB was still available. The import's NPU ranker took under half the CPU path's 1.0 GB (phase 3). The two together look affordable; that has to be measured.
   - **The main risk:** both processes write the book's metadata (`current-book.json`), which is locked only within a process today.

**What the gap is worth:**
- A chosen session is about 70–80 minutes of audio, so about 40 minutes of preparation at 1.8 s per second.
- A gap of 60–140 s is then 2.5–6% of preparation.
- It matters more when the listener catches up with preparation at a chapter boundary.

**Needs the phone:** every measurement above. The emulator has no ranker pack, so no chapter goes to the import worker there.

### Step 5, first part: one reconciliation per chapter (done, app 1.5.17)

**The owner's go-ahead:** "Yes, start it".

**Read (Cast 1.5.2, `src/lib.rs`):** `cast.reconcile` builds its candidates from the mention sets alone. The accepted cast it is given is only checked, then recorded as the proposal's `base_cast`. So one reconciliation gives the same candidates as one per character, and the question left open above is answered.

**What changed:** app 1.5.17 `cd566b6` (`whisperbook-android`, not pushed; no native change).
- `acceptCharacterProposals` accepts every unbound candidate of a list from one reconciliation, with one `accept_artifacts` and one `accept_cast` naming them all, as a book's first chapter already does. It then sets each character's suggested voice.
- Preparation accepts a chapter's new characters in one call. The reader's single acceptance is unchanged.

**Checked:**
- **A new device test** imports a book in which four characters speak, twice, through the real Cast and Conductor:
  - one by one: 4 reconciliations and 4 cast revisions;
  - together: 1 and 1;
  - each candidate is bound to the same `character-<candidate>`, with the same aliases. The voices compare empty: these books have no voice assignment yet.
- **The test fails** with a placeholder that loops over the old one-by-one call.
- **24 device tests pass** on the emulator, and 224 unit tests.

**What changes in the book:** the cast's revision counts one acceptance per chapter instead of one per character, and one proposal is accepted instead of one per character. The bindings, characters, aliases and voices are the same.

**Estimate (proposed):** about 25 s saved at a chapter start with five new characters, on the phone with the omnibus.

**Not run:** the phone at a chapter start. The emulator has no ranker pack.

**The app branch:** 1.5.17 sits on top of 1.5.16, whose phone run is still pending. That run should use 1.5.16's APKs, kept in `wb-worktrees/.targets/app-1.5.16-apk/`, so that it measures the pacing alone.

### Step 5, second part: preparation stays alive across the boundary (done, app 1.5.18)

**The owner's go-ahead:** "Yes, start it".

**What changed:** app 1.5.18 `60b3b0b` (`whisperbook-android`, not pushed; no native change).
- **At a chapter with no attribution,** the windowed preparation worker starts the import worker with `preparation_stays`, and waits in its process instead of exiting.
- **The import worker,** for such a request, neither waits for preparation to exit nor starts it again.
- **Once the chapter's plan is saved,** the worker starts its run again in the same process, from the saved book. Its voices and per-process caches stay warm.
- **`ChapterHandover`** decides each second:
  - go on when the chapter is planned;
  - stop with the import's message if the import reports an error or a cancellation;
  - stop if the attempt ended without a plan, or if the import worker has been gone for 10 s without one;
  - otherwise wait.
- **Unchanged:** with an import already running, or on the whole-book path, the handover is as before.

**Checked:**
- 5 unit tests.
- **An opt-in device test on the measured long book,** run on the emulator from the snapshot `pre-step3`:
  - **With 1.5.18:** preparation stayed alive while the import attributed chapter 5 (4 s), then went on in the same process 0.2 s after the import exited, and planned the chapter.
  - **With the new path turned off:** the preparation process died as the import started, and the test failed.
- 229 unit tests and 25 device tests pass.

**Not measured:**
- **The time saved at a chapter start on the phone,** where the import uses the NPU ranker and the old restart took about 100 s before the first recording (1.5.14, chapter 6).
- **Memory with both workers alive.**

**The app branch now:** 1.5.16 (pacing), 1.5.17 (one reconciliation) and 1.5.18 (a worker kept alive). The pending phone runs are:
1. 1.5.16, with the screen off, from the kept APKs, so that it measures the pacing alone.
2. 1.5.18, at a chapter start.


### The phone runs of 1.5.16 and 1.5.18 (2026-11-22 evening)

**The owner's go-ahead:** "Charged, unplugged now", after "Tell me when the phone is charged and unplugged, and I'll run 1.5.16, then 1.5.18".

**1.5.16, the pacing alone** (the kept APKs; 20:38–20:54, chapter 6, a 26.2 °C skin at the start; measured):
- **The run was short:** preparation finished chapter 6 after 9.4 minutes ("Ready to listen"). The power button was pressed after 8.1 minutes, so the screen was on for the rest.
- **Thermal status:** 1 at most; skin 40.9 °C at most. 15 rests, 31 s in all, from about 39 °C.
- **Speed:** 1.93 s of audio per second of preparation. Too short to judge the heat: 1.5.15 met status 2 only after its ninth minute.

**1.5.18 at a chapter start** (`ChapterHandoverAcceptanceTest` through `bench/android/prep_rate.sh`'s new `TEST=`; measured):
- **Chapter 7:** the test failed after 79 s, before the first recording. It read the book page by page while the worker wrote it, and saw it change between two pages. Fixed in app 1.5.19 `a1e43a0`, a test-only change.
- **Chapter 8:** the test passed but ended before any recording, because its end condition was the chapter's coverage being above 0. It now waits for the chapter's first passage to have its take.
- **The process stays every time:** preparation went on 0.3–1.1 s after the import exited, in the same process, on all three chapters.
- **Chapter 9, from the import's end to the first recording: 55.6 s.** The import itself took 14.3 s.
  - the closure check, 11.1 s;
  - one `cast.reconcile`, 15.0 s;
  - the acceptances and the voices, about 14 s;
  - the plan, then the first passage (voice 3.6 s).
- **1.5.14 at chapter 6, the old path, the same breakdown: about 102 s.** It paid a closure check of 7.4 s, then five reconciliation rounds, one per new character: 11.5 s for the first round's reconciliation, and about 15 s for each of the four later rounds.
- **So the 46 s saved come from 1.5.17's single reconciliation.**
- **Keeping the process (1.5.18) shows no gain at a run's start.** The first process loaded nothing before the handover, so the closure check and the first reconciliation are paid after it in both versions.
- **Unknown:** the gain when the worker crosses into an unattributed chapter with warm caches. In these runs preparation stops at the end of the chosen chapter ("Ready to listen") instead of crossing.

**1.5.18 for 15 minutes with the screen off** (21:05–21:20, chapter 7, a 31.1 °C skin at the start; 1.5.16's pacing; measured):

| Screen off, not charging | 1.5.15 (chapter 6) | 1.5.18 (chapter 7) |
|---|---|---|
| Audio per second of preparation | 1.78 | **1.37** (1.40 from the first take) |
| Rests and stops | 190 s in 4 stops (21%) | 47 rests (108 s) and 5 stops (130 s): 238 s (28%) |
| Samples at thermal status 2 or more | 11 of 96 (2 at status 3) | **0 of 84** |
| Skin temperature, at most | 44.1 °C | 42.7 °C |

- **Status 2 never appeared in the samples.** They are 10 s apart, so a shorter spell is possible.
- **The long stops did not go away.** Five came from the 10-second forecast reaching the moderate headroom, at a 41.5–42.3 °C skin, not from the status. The rests alone did not hold the forecast below the limit.
- **The run's start included a chapter start:** the first recording came 74 s in. That is chapter 7's characters, left unaccepted by the failed test, plus the voices loading.
- **The run itself:** the Claude session ended at 21:19, which killed the script; the test went on in the app and wrote its result at 21:20. The run was collected at 21:49 with `COLLECT=only`.
- Peak 1.94 GB; at least 7.72 GB available.
- **Raw files:** `work/phase4/prep-rate-phone-1.5.16-screen-off/`, `chapter-start-phone-1.5.18*/` and `prep-rate-phone-1.5.18-screen-off/`, each with `notes.txt`.

**Against the check, now:**

| | Check | Measured | |
|---|---|---|---|
| 1. Screen on | ≥ 1.5 | 1.93 (1.5.14, unpaced) | met; not run with pacing |
| 2. Screen off, not charging | ≥ 1.0 | 1.37 (1.5.18, paced) | met |
| 3. The same audio as the serial path | | byte-identical on the emulator | met on the emulator |
| 4. Memory | peak < 3 GB, ≥ 4 GB available | 1.94 GB, 7.72 GB | met |
| 5. Heat | thermal status ≤ 1 | 0 of 84 samples at 2 (1.5.18) | **met**, in one 15-minute run |

**Next (proposed):** do the new worker's cold work while the import runs. The closure check (11 s) and, likely, the voices loading come after the handover today, while the worker sits idle for the import's 14 s. Doing them during the wait would cut the 56 s by about 11 s or more. Unknown: how long the voices take to load.

### Step 5, third part: the waiting worker checks the chapter's character files during the import (done, app 1.5.20)

**The owner's go-ahead:** "Yes, start it".

**Read and measured (1.5.18 on the phone, chapter 9):**
- **The closure check:** the first step after the import was the closure check of the book's character candidates and accepted cast. It took 11.1 s, cold in the process; a warm one takes about 0.56 s.
- **That check's cache is per process:** the verified-object hashes and parsed references are kept by the process, which 1.5.18 keeps across the import.
- **Voice loading is not a separate cost** (correcting the guess above): the first `voice.prepare` took 1.4 s in both 1.5.14 and 1.5.18.
- **The first `cast.reconcile` is also cold,** 15.0 s against 4–5 s warm. Cast keeps its own per-process cache. Warming it would mean running a reconciliation whose result is thrown away, written into the store, so this part leaves it.

**What changed:** app 1.5.20 `7d0139a` (`whisperbook-android`, pushed to its private remote; no native change).
- While it waits for the import, the worker runs that closure check on an IO thread. Its result is only warm caches, and a failure is logged, not raised.

**Checked on the emulator,** from the snapshot `pre-step3` and the same chapter in both runs:
- **The check after the import:** 6 ms with 1.5.20, against 1,604 ms with 1.5.19. During the import, it had checked 411 files in 2,060 ms.
- **From the import's end to the first recording:** 33.1 s against 34.5 s.
- **The first take:** the same size, 143,533 frames.
- 231 unit tests pass.

**Expected on the phone (proposed):** about 10 s less than chapter 9's 55.6 s, at a chapter with new characters.

**Measured on the phone** (the owner's "Yes, run it"; 22:11, chapter 10, screen off, a 27.3 °C skin):
- **The check ran beside the import and finished first:** 441 files in 14.2 s, 0.6 s before the import exited (14.8 s). Running alone after the import (chapter 9), it had taken 11.1 s. No slowdown of the import showed: 14.8 s, against 13.7–14.3 s for chapters 8 and 9.
- **Chapter 10 brought no new character,** so no acceptance and no reconciliation followed. The check this version moves was not needed after the import, and the case it targets was not measured.
- **What did gain:** the planned part's closure check took 0.16 s, against 2.5 s cold at chapter 8 with 1.5.18.
- **From the import's end to the first recording: 13.7 s.** That is the plan, two commands and the first passage.

**Measured on the phone, at a chapter with new characters** (the owner's "Yes, run them"; 22:14, chapter 11, the next one; screen off, a 28.3 °C skin):

- **The import itself:** 14.3 s at chapter 9; 14.8 s at chapter 11, with the check running beside it (441 files, 14.3 s).

| From the import's end to the first recording | Chapter 9, app 1.5.18 | Chapter 11, app 1.5.20 |
|---|---|---|
| The worker goes on after the import exits | 0.3 s | 1.2 s (the wait polls once a second) |
| Reading the saved book again | 2.2 s | 1.9 s |
| The acceptance's closure check | 11.1 s | **0.015 s** |
| `cast.reconcile` and the proposal's check | 15.7 s | 16.3 s |
| A gap after the reconciliation | 7.6 s | 0.6 s |
| The acceptances, the plan, the first passage | 18.9 s | 19.0 s |
| **In all** | **55.6 s** | **39.0 s** |

- **What this version moves:** the closure check, 11.1 s, now done inside the import's wait.
- **What it does not explain:** most of the other 5.5 s is the gap after the reconciliation. That is where the app reads the reconciled candidates, once per new character (read), so chapter 9 likely brought more new characters. Unknown; the chapters differ.
- **What is left:** the reconciliation is now the largest step. It is 15–16 s because Cast verifies the book's files cold in this process; a warm one took 4–5 s with 1.5.14.

### Step 5, fourth part: Cast warmed during the import (design, proposed)

**The owner's go-ahead:** "Yes, design it". Nothing here is decided.

**The problem (measured):**
- **The reconciliation is now the largest step of a chapter start:** `cast.reconcile` took 15.0 s at chapter 9 and 15.6 s at chapter 11, out of 39.0 s with 1.5.20.
- **Most of it is cold:** at chapter 6 with 1.5.14, the first reconciliation in a process took 11.5 s. The four after it, in the same process, took 4.2–4.9 s each.

**Why it is cold (read, Cast 1.5.3 `src/store.rs`, `src/inputs.rs`):** Cast keeps two caches per process.
- **`PROCESS_VERIFIED`:** each artifact verified with its whole closure, kept while its file stays the same file.
- **`PROCESS_READINGS`:** the reading book decoded, validated and indexed, for two books. Here the reading book is 25.4 MB.
- **What each call still redoes:** a reconciliation reads every chapter's mention set, each leading to the reading book and a segmentation. The mention sets and segmentations are decoded again on every call; that is part of the warm 4–5 s.
- **So the cold extra, about 7–11 s, is filling those two caches.** Any call that reads the same inputs fills them.

**Options:**
1. **App only:** run a real `cast.reconcile` during the import, on the mention sets known before it. Rejected: it writes an unused `cast_candidates` artifact into the store at every chapter start, 15 MB on this book.
2. **A new wire operation, such as `cast.warm`:** rejected. It changes Cast's wire contract: the operation list that `describe` publishes, and the rule that every operation returns one artifact.
3. **Recommended: a process hint outside the wire protocol, `wb_cast_warm(store_path, request_json)`,** beside the existing `wb_cast_unload_model`.
   - It verifies the closure of the roots the host names, the mention sets and the accepted cast, and decodes their reading book into `PROCESS_READINGS`.
   - It writes nothing, emits no event, and returns a short JSON answer or an error; a panic is caught as in `wb_cast_call`.
   - The real call keeps every check: its grants are authorised again, and each cached file's fingerprint is checked again (`trust_verified`).

**Why it must start at the beginning of the import:**
- 1.5.20's own check takes 14.3 s beside the import (14.8 s).
- Started after that check, a Cast warm-up of about 10 s would end about 10 s after the import, and save next to nothing.
- So it must run beside the import and that check, not after them. It therefore cannot wait for the app's grant list, which that check produces.
- The host names the roots instead, and the warm-up reads only their closure. The real call's grants are the closure of the candidates and the accepted cast, which contains those roots.
- **This is the one contract point for the owner:** for a call that writes nothing, Cast reads what the named roots lead to, without a grant list. The real call enforces the grants as today.

**What would change:**
- **Cast 1.5.4,** on the branch `fix/settled-files` (1.5.3). That branch's settled rule keeps a file still being written out of the cache.
  - The new function, using the input phase that `cast.reconcile` uses today.
  - **Tests:** a warmed process decodes the reading book once across the warm-up and the reconciliation; the warm-up writes no object; a missing or changed file is verified again; a null or invalid argument gives an error answer.
- **The app:**
  - `bridge.cpp` gains a `warm(module, path, request)` that resolves `wb_<module>_warm`. A library without it answers "unsupported", so an older Cast makes the warm-up a no-op.
  - `PreparationService` starts it at the beginning of the wait, beside 1.5.20's check, with the mention sets and accepted cast known before the import.
  - The worker goes on once both warm-ups have ended, so the worst case equals today's.

**Expected (proposed):**
- The reconciliation after the import at about warm speed: 4–5 s instead of 15–16 s.
- A chapter start with new characters in about 28–31 s instead of 39.0 s, if the warm-up ends within the import's 15 s.
- **Unknown:**
  - how long the warm-up takes on the phone beside the import and 1.5.20's check;
  - how much of the cold extra each of the two caches explains.

**Also seen (read), for later:**
- The app reads the 15 MB reconciled proposal once per new character, to find that character (`acceptCharacterProposals`).
- That is likely most of the 7.6 s gap after chapter 9's reconciliation. One reading for all of them would remove most of it.

### Step 5, fourth part, built: Cast warmed during the import (app 1.5.21, Cast 1.5.4)

**The owner's go-ahead:** "Yes, build it". That covers Cast 1.5.4 on 1.5.3, which brings the two-second rule into the app, and a warm-up that reads without a grant list.

**What changed (both pushed to their private remotes):**
- **Cast 1.5.4 `aa1a384`** (`whisperbook-cast`, branch `fix/settled-files`): `wb_cast_warm(store_path, request_json)`, Rust `warm`.
  - It reads a `cast.reconcile` payload's inputs exactly as the operation does, through the same input phase, now one function shared by both. It writes nothing; a warm-up's context refuses to write.
  - **Built for the phone** with the NPU and GPU paths (`bench/cast/build_android.sh`): sha256 `31e5111e864ec780…`. It has the same exports and NEEDED libraries as before, plus `wb_cast_warm`.
- **App 1.5.21 `c2d7109`** (`whisperbook-android`):
  - **The bridge** gains a JNI `warm`.
  - **`warmCastReconcile`** sends the payload that the acceptance will send.
  - **While it waits for the import,** the worker runs that warm-up beside 1.5.20's closure check, both at background thread priority, and goes on once both have ended.
  - **With an older Cast library,** the warm-up answers `unsupported` and nothing else changes.

**Checked:**
- **Cast tests:** 112 pass, 5 of them new. A placeholder warm-up that read nothing failed the main one.
  - **A test fixed in passing:** a 1.5.3 test failed in 2 of 8 runs because it did not wait for its files to settle; it now waits.
- **App:**
  - 231 unit tests pass.
  - 25 device tests pass on the emulator, with a new one through the real library. That one fails when built with the old Cast library.

**Measured on the emulator** (4 cores; from the snapshot `pre-step3`, chapter 5; 1.5.20 and 1.5.21 alternated, two runs each):
- **The reconciliation after the import** took about 1.05 s instead of 3.6 s. The warm-up read 201 mention sets in 8.3–9.2 s during the import.
- **The first build ran the warm-ups at normal priority.** The import then took 11.8–14.9 s instead of 4.1–6.5 s: the warm-ups competed with it for 4 cores.
- **At background priority** the import took 7.8–9.2 s instead of 4.7–5.4 s.
- **From the import's start to the first recording:** 44.4 and 44.8 s with 1.5.21, against 45.5 and 44.5 s with 1.5.20. Even.

**Expected on the phone (proposed):** a gain, but this is unknown until measured.
- **Why there:** the phone has 8 cores, its import runs the ranker on the NPU, and its cold reconciliation is 15.6 s, against 3.5 s on the emulator.
- **What could cancel it:** the import slowing down, as it did on the emulator. Unknown.

**Measured on the phone** (the owner's "Yes, run them"; 2026-11-22 23:58 and 2026-11-23 00:13; screen off, a 28.8 °C skin; **charging**, unlike the 1.5.20 runs; raw files in `work/phase4/chapter-start-phone-1.5.21-ch12/` and `-ch13/`, each with `notes.txt`):

| From the import's start to the first recording | 1.5.20 | 1.5.21 |
|---|---|---|
| A chapter with new characters (11, 13) | 53.7 s | **49.9 s** |
| — the import | 14.8 s | 16.2 s |
| — the wait after it, for the warm-ups | 1.2 s (the wait's poll) | 4.7 s |
| — `cast.reconcile` | 15.6 s | **3.2 s** |
| — the rest | 22.1 s | 25.8 s (more new characters: 5 acceptance commands, against 3) |
| A chapter with no new character (10, 12) | 28.5 s | **36.6 s** |
| — the wait after the import, for the warm-ups | 0.1 s | 7.2 s |

- **Cast's warm-up works:** the reconciliation after it took 3.2 s instead of 15.6 s.
- **The net gain is small, and a chapter with no new character loses.**
  - At background priority, each warm-up takes about 20 s: the closure check 19.2–19.6 s, Cast 20.9–21.7 s. The import takes 14.5–16.2 s, and the worker waits for both warm-ups.
  - With new characters, the start is 3.8 s quicker (7%). With none, it is 8.1 s slower, waiting for work that chapter does not need.
- **Different chapters and different charging:** these are not paired runs.
- **What it suggests (proposed, not started):**
  - The two warm-ups verify the same files twice, once in Kotlin and once in Cast.
  - The worker should not wait for them after the import ends, or should wait only when the chapter has a character to accept.
- **Not in the app's `VERIFICATION.md` yet,** which needs a new app version.
- **Stopped here** at the request of the "Whisperbook merge queue" session, which now runs the phone and the queue (`docs/merge-queue.md`).
