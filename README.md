# whisperbook-speaker-model

Training and evaluation of a small English model that names who speaks each line of dialogue in a novel, for Whisperbook's character analysis (Cast). It is meant to replace the experimental Qwen profile for English books.

**About.** This is a personal, experimental project, built with substantial help from AI coding agents (Claude Code and Codex); many commits carry `Co-Authored-By` trailers. The dated notes (HANDOFF.md, docs/) were written during that work: "the owner" in them means the maintainer.

This repository produces one pinned model file and its manifest; the Cast processor runs it. Nothing here runs on the phone.

Start with [HANDOFF.md](HANDOFF.md): the goal, what has been measured, the decisions taken and still open, the phases and their checks, and the working rules.

MIT licensed (see [LICENSE](LICENSE)). Datasets, book texts and model weights are not in this repository.

## Pipeline

```mermaid
flowchart LR
    data["PDNC novels (scripts/fetch_phase1.sh)"] --> prep["prep/: chapterize, frozen Cast rules, scenes and rosters"]
    prep --> train["train/ranker.py: Ettin 150M ranker"]
    train --> evalc["eval/phase1_check.py: held-out novels + cast-eval"]
    evalc --> comp["compress/: ONNX fp32, HTP W8A16"]
    comp --> pin["Pinned model file + manifest (SHA-256, licence, threshold)"]
    pin --> cast["whisperbook-cast profile en-speaker-ranker-v1"]
```

## How a line is attributed

```mermaid
flowchart TD
    line["Dialogue span from Cast"] --> rules{"Rules answer is a roster name?"}
    rules -->|yes| keep["Keep the rules' answer"]
    rules -->|no| model{"Model p_name >= threshold?"}
    model -->|yes| name["Model's candidate"]
    model -->|no| unk["unknown"]
```

## Measured versions

Phase-1 check, rules first then model at threshold (precision, coverage); from [docs/journal.md](docs/journal.md). Bar: at least 0.95 precision on held-out novels and more than 30 right on the 97 clean cast-eval spans.

| Run | Threshold | Pride and Prejudice | Dickens | Cast-eval 97 spans | Verdict |
|---|---|---|---|---|---|
| v1 | 1.01 (names nothing) | same as rules: 422 / 3 | 0.981, 0.130 | 24 / 0 | fails |
| v2 | 0.992 | 0.995, 0.209 | 0.988, 0.197 | 24 / 0 | fails |
| v3, strict judge | 0.977 | 0.986, 0.317 | 0.909, 0.282 | 50 / 0 | fails |
| v3, decided judge | 0.977 | 0.986, 0.317 | 0.985, 0.306 | 50 / 0 | passes |

**Read the last row with care.** The decided judge also accepts a bare surname such as "Bounderby" for the one speaking man PDNC lists as "Mr. Bounderby". That rule was found by reading v3's errors on a test novel, *Hard Times* (HANDOFF.md, docs/phase-1.md, "The judge"). Its Dickens figures are therefore optimistic: the test set informed the judge. Under the strict judge, v3 fails the 0.95 bar on Dickens (0.909). `eval/phase1_check.py --strict-names` reproduces the strict judge.

**Cast-eval lines.** The 97 clean spans come from Whisperbook's own integration measurement (`rune-whisperbook/integration/cast-eval`). Their labels there (`gold.json`) were made by Claude and not checked by a person. They are used only for evaluation, never for training (LICENCES.md, "Claude's outputs are never training data"). In this check, those lines are scored against PDNC's human labels, not Claude's (`eval/phase1_check.py`).

On the phone's HTP (Nothing Phone (3), fix 1, W8A16), v3 runs at 11.7 ms per line and 279 ms per scene with 0.38 GB peak per process; phase 2's check is met.

Per-version notes and every later phase: [docs/journal.md](docs/journal.md)

## Data and citations

Licences of every dataset, model and tool: [LICENCES.md](LICENCES.md). The training labels are PDNC's (CC BY 4.0); LitBank (CC BY 4.0) is downloaded by `scripts/fetch_phase1.sh` but not used in training. Please cite:

- PDNC: Krishnapriya Vishnubhotla, Adam Hammond and Graeme Hirst. *The Project Dialogism Novel Corpus: A Dataset for Quotation Attribution in Literary Texts.* LREC 2022. <https://github.com/Priya22/project-dialogism-novel-corpus>
- LitBank's quotation layer: Matthew Sims and David Bamman. *Measuring Information Propagation in Literary Social Networks.* EMNLP 2020 (arXiv:2004.13980). LitBank: <https://github.com/dbamman/litbank>
