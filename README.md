<img src="docs/assets/repository-icon.png" width="112" height="112" alt="" align="right">

# Whisperbook Speaker Model

Training, evaluation and export for Whisperbook's English dialogue speaker ranker. The model ranks candidate characters for a quotation. [Cast](https://github.com/whisperbook-app/whisperbook-cast) runs the exported model and can leave a line unresolved when confidence is too low.

## From labelled novels to a Cast model pack

![English speaker ranker workflow from labelled novels and scene preparation through training, evaluation and export to inference in Cast.](docs/assets/workflow.webp)

<details>
<summary>Workflow in text</summary>

1. **Start with PDNC.** Use novels with human quotation labels.
2. **Prepare scenes.** Align dialogue spans and candidate rosters.
3. **Train Ettin 150M.** Learn to score a scene’s candidate speakers.
4. **Evaluate on held-out text.** Measure precision and coverage together.
5. **Export and pin.** Check runtime builds and pin assets and thresholds.
6. **Run through Cast.** Rules come first. The model ranks unresolved lines.

</details>

Start with [Handoff](HANDOFF.md) for reproduction steps and phase checks. The pipeline is organized into [preparation](prep/), [training](train/), [evaluation](eval/) and [export](compress/). The [licence ledger](LICENCES.md) records where the training data, model and tools come from. Datasets, book texts and model weights are provisioned separately.

## Read the evaluation

[Phase 1](docs/phase-1.md) reports precision and coverage together, since the ranker can abstain. The strict-name check gave v3 a precision of 0.909 on the Dickens set, below the project's 0.95 gate. The revised name-matching rule was informed by inspection of a test novel. Treat that revised score as exploratory.

[Phone measurements](docs/phase-3.md) and the [cross-vendor GPU spike](docs/cross-vendor-gpu.md) document specific runtime builds. See the [journal](docs/journal.md) for changes across phases.

## Data and citations

Training uses human quotation labels from the [Project Dialogism Novel Corpus](https://github.com/Priya22/project-dialogism-novel-corpus) (Vishnubhotla, Hammond and Hirst, LREC 2022). The fetch script also downloads [LitBank](https://github.com/dbamman/litbank) (Sims and Bamman, EMNLP 2020). Training uses PDNC labels exclusively.

This is part of the experimental Whisperbook project, built with help from Claude Code and Codex. Code is [MIT licensed](LICENSE). Third-party work keeps the terms recorded in the [licence ledger](LICENCES.md).
