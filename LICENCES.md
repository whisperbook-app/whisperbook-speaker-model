# Licence ledger

Every dataset, model and tool this repository uses or ships, with its licence and whether that licence blocks commercial use. Licence policy: `rune-whisperbook/docs/adr/0002-permissive-licences-restricted-allowed-for-now.md` (permissive preferred; restricted allowed while the project is non-commercial).

Each row says where the licence was read and when. For datasets, only the README and metadata files were read; no dataset was downloaded. This is a record of what each project states, not legal advice.

## Training data

| Item | Use here | Licence as stated | Blocks commercial use? | Read at | Date |
|---|---|---|---|---|---|
| PDNC, Project Dialogism Novel Corpus: the annotations | Training, phase 1 | **CC BY 4.0.** The README's "License" section reads: "PDNC is free to use under the CC-BY 4.0 License." The repository has no LICENSE file, and GitHub's API reports no licence (`license: null`). | No. CC BY 4.0 allows commercial use; it requires attribution (cite the LREC 2022 paper). | `https://github.com/Priya22/project-dialogism-novel-corpus`, `ReadMe.md` on `master` | 2026-11-18 |
| PDNC: the novel texts (`data/<novel>/novel_text.txt`) | Read during training, never committed to this repository. **Republished (2026-12-01 note):** `hf/build_dataset.py` writes each scene's `text` (windows of at most 4,000 characters of the 20 downloaded novels) into the Hugging Face dataset `chakibmed/literary-speaker-attribution-pdnc`, so the texts of those 20 novels are redistributed there. The script has no copyright filter of its own: it takes the PDNC books named in `runs/v3/config.json`'s splits (`train/ranker.py`'s `SPLITS`) and skips the non-PDNC harness book. The 8 excluded novels are absent because they are in no split and were never downloaded. | **Not stated.** The CC BY statement does not say it covers the texts, and the authors cannot license texts they do not own. Each novel's own copyright applies (see below). | Depends on the novel | Same | 2026-11-18 |
| LitBank: quotation layer | Downloaded by `scripts/fetch_phase1.sh` (87 samples); **not used in training** (2026-12-01: no code under `prep/` or `train/` reads it, and `train/ranker.py`'s splits are PDNC novels and the harness book only) | **CC BY 4.0.** The README reads: "LitBank is licensed under a Creative Commons Attribution 4.0 International License", with the CC BY 4.0 badge. No LICENSE file; GitHub's API reports no licence. | No. Attribution required. | `https://github.com/dbamman/litbank`, `README.md` on `master` | 2026-11-18 |
| LitBank: the text samples | Downloaded, not used in training, never committed | The README says the texts are "drawn from the public domain texts on Project Gutenberg". | No, if they are public domain where they are used | Same | 2026-11-18 |
| `rune-whisperbook/integration/cast-eval/gold.json` | Evaluation only, never training (see the rule below) | The project's own labels, made by Claude and not checked by a person | No | (sibling repository) | 2026-11-18 |

### Rule: Claude's outputs are never training data

**Decided (owner, 2026-11-29):** no label, text or other output made by Claude, or by any Anthropic model, goes into training, fine-tuning or distillation in this repository. That includes `gold.json` above and any later relabelling done in a Claude session. Anthropic's terms restrict using its outputs to train AI models. Such labels may still be used to evaluate or compare models.

Distilling from this repository's own models (for example, phase 2's smaller students taught by v3) is allowed, as long as the teacher was trained only on data that follows this rule. v3 qualifies: the training split in `train/ranker.py` holds PDNC novels only, labelled by people, and no training code reads `gold.json` (checked 2026-11-29).

### PDNC: which novels, and which may still be under copyright

PDNC's `PDNC-Novel-Index.csv` lists 28 novels, and `data/` has a folder for each. The 2022 paper had 22; six were added on 2023-06-29. **Pride and Prejudice is one of them** (code `PRPR`, folder `PrideAndPrejudice`, Gutenberg 1342).

The index gives first-publication years from 1811 to 1934. Most of the novels are public domain everywhere. Some are by authors who died less than 70 years ago, so their texts may still be under copyright in France and the EU (life plus 70 years), even though Project Gutenberg (US) or Gutenberg Canada publishes them:

- *A Handful of Dust* (Evelyn Waugh, 1934; its source is gutenberg.ca, not gutenberg.org);
- *A Passage to India*, *A Room With A View*, *Howards End*, *Where Angels Fear to Tread* (E. M. Forster);
- *The Mysterious Affair at Styles* (Agatha Christie);
- *The Sun Also Rises* (Ernest Hemingway);
- *Winnie-the-Pooh* (A. A. Milne).

**Not checked today:** the authors' death years come from general knowledge, not from a source read on 2026-11-18. **Decided (owner, 2026-11-18):** these eight novels are left out of training, and are not downloaded.

The same rule applies to LitBank (decided by the owner on 2026-11-18). Its 8 samples by authors who may still be under copyright in the EU are neither downloaded nor trained on:
- Forster: *A Room with a View*, *Howards End*;
- Wodehouse: *Piccadilly Jim*;
- Christie: *The Secret Adversary*;
- Maugham: *Of Human Bondage*;
- Du Bois: *The Quest of the Silver Fleece*;
- Ferber: *Personality Plus*;
- Rinehart: *The Circular Staircase*.

Downloaded revisions: PDNC `e507a27b89a8…`, LitBank `3e50db0ffc03…`, Ettin 150M `45d08642849e…` (`scripts/fetch_phase1.sh`).

### LitBank: overlap with the test chapters

LitBank's sample of *Pride and Prejudice* (`1342_pride_and_prejudice_brat.txt`, 9,168 bytes according to the GitHub API) covers about the first 9,100 bytes of the novel, that is chapters 1 and 2. In the harness text, chapter 3 starts at byte 9,093. So **LitBank's quotation labels include chapter 1 of the evaluation set**.

**Resolved (checked 2026-12-01): no leakage.** `scripts/fetch_phase1.sh` never downloads LitBank's *Pride and Prejudice* sample (nor its Dickens samples), and no training code reads LitBank at all (see the table above), so these labels never reached training.

## Models

| Item | Use here | Licence as stated | Blocks commercial use? | Read at | Date |
|---|---|---|---|---|---|
| Ettin encoders (`jhu-clsp/ettin-encoder-17m` … `-1b`) | Base model: v3 is fine-tuned from `ettin-encoder-150m` (in use; the other sizes were only considered) | **MIT**, on the model card and in the Hub's `license:mit` tag. The card says it was trained on open data. | No | `https://huggingface.co/jhu-clsp/ettin-encoder-150m` and the Hub API for the other sizes | 2026-11-18 |
| ModernBERT-base (`answerdotai/ModernBERT-base`) | Fallback base model (proposed) | **Apache-2.0**, from the Hub API's card data | No | `https://huggingface.co/api/models/answerdotai/ModernBERT-base` | 2026-11-18 |

## Evaluation tools (not shipped)

These only measure the BookNLP floor in phase 0. None of them goes into the model file or the app.

| Item | Licence as stated | Blocks commercial use? | Read at | Date |
|---|---|---|---|---|
| BookNLP 1.0.8 (code) | **MIT**: GitHub's licence field and `setup.py` | No | `https://github.com/booknlp/booknlp` | 2026-11-18 |
| BookNLP "big" model weights (entities, coref, speaker) | **Not stated separately** from the code. The README says the speaker model is trained on LitBank's quotations, and the entity model also on "~500 contemporary books" | Unknown; not relevant while they are used only to evaluate | `https://github.com/booknlp/booknlp` README | 2026-11-18 |
| `google/bert_uncased_L-6_H-768_A-12`, `google/bert_uncased_L-12_H-768_A-12` (config and vocabulary only) | **Apache-2.0**, from the Hub API | No | `https://huggingface.co/api/models/google/bert_uncased_L-12_H-768_A-12` | 2026-11-18 |
| spaCy 3.8.18, `en_core_web_sm` 3.8.0 | **MIT**: package metadata, and the model's `meta.json` | No | installed package metadata in `work/booknlp/.venv` | 2026-11-18 |
| transformers 4.57.6, torch 2.15.0 | **Apache-2.0** (torch also bundles BSD, MIT and other permissive parts): package metadata | No | installed package metadata | 2026-11-18 |

## Phase 2: export and on-device runtimes

| Item | Use here | Licence as stated | Blocks commercial use? | Read at | Date |
|---|---|---|---|---|---|
| onnx 1.23.2, onnx-ir 1.1.0, onnxscript 0.7.2, onnxruntime 1.32.0 (Mac), ml-dtypes 0.6.0, protobuf 7.36.2, flatbuffers 25.12.19 | Export, quantisation and checks on the Mac; not shipped | **Apache-2.0** (onnx, onnx-ir, ml-dtypes, flatbuffers), **MIT** (onnxruntime, onnxscript), **BSD-3-Clause** (protobuf): package metadata | No | installed package metadata in `.venv` | 2026-11-19 |
| ONNX Runtime 1.28.2, `libonnxruntime.so` already in `whisperbook-android` (sherpa-onnx 1.13.8's build) | The CPU baseline on the phone; the benchmark loads a copy | **MIT** (ONNX Runtime) | No | version string `VERS_1.28.2` in the library; the app's notices | 2026-11-19 |
| **Qualcomm AI Runtime (QAIRT) 2.44.0.260225 and 2.52.0.261104**, under `~/qairt/`: converters, quantiser, `libQnnHtp*.so`, Hexagon v73 skel | Phase 2 on the phone's NPU (HTP): converting on the Mac in Docker, and running on the phone from `/data/local/tmp`. Never committed to this repository. Phase 3: its HTP runtime libraries ship inside the Android app (decided, see the last column). | **Restricted (ADR 0002):** Qualcomm's proprietary "AI Stack License" (`LICENSE.pdf`). It grants a "non-exclusive, non-transferable, revocable, limited royalty-and-fee-free license" to use the software to develop your applications, to "distribute and sublicense the Software solely in object code format and as incorporated in Your software application", and to benchmark. It gives no right to distribute it standalone, forbids reverse engineering, and lists prohibited uses. | No fee or ban on commercial use is stated, but the licence is revocable and proprietary, so it is restricted under ADR 0002. **Decided (owner, 2026-11-19, "Yes, bundle them"):** QAIRT's HTP libraries ship inside the Android app for the English speaker ranker; the ADR is in `rune-whisperbook/docs/adr/` (0019, accepted; status checked 2026-12-01). **Not settled:** (1) whether a separately installed model pack counts as "incorporated in Your software application" under the licence; (2) which QAIRT files ship. Proposed: the runtime only (`libQnnHtp*`, the Hexagon v73 skel and their stubs), never the converters or the quantiser. **Precedents (2026-11-20):** `docs/research/2026-11-20-qualcomm-licence-precedents.md`. Qualcomm publishes the 2.44.0 runtime on Maven Central (`com.qualcomm.qti:qnn-runtime`) under the "Qualcomm AI Hub Model License", whose grant matches this one, and labels its own published context binaries with the upstream model's licence. **The GPU path (2026-11-20, Cast 1.5.0):** it needs 2.52's `libQnnGpu.so` and `libQnnSystem.so` in the app. Its pack's DLC is converted with QAIRT's tools, never committed to this repository. **Decided (owner, 2026-11-27, "yes"):** the DLC (`encoder.dlc`, `831cfb87…`) is published on Hugging Face under the model's MIT licence, as Qualcomm labels its own published compiled models, so the app downloads the GPU pack; the QNN libraries stay in the app only. The NPU context binaries stay unpublished until the owner says otherwise. **The permissive fallback** stays v3 in fp32 on the CPU (ONNX Runtime, MIT), which gives v3's answers on every line; its speed on the phone is not measured (14–26 ms per line on the Mac). | `~/qairt/2.52.0.261104/LICENSE.pdf`, the grant and restriction sections | 2026-11-19 |
| LiteRT 2.3.0 (`ai-edge-litert` 2.3.0 and `litert-torch` 0.10.0 on the Mac; `com.google.ai.edge.litert:litert` and `litert-gpu` 2.3.0 in `bench/xgpu/litert-app`) | Cross-vendor GPU spike only (`docs/cross-vendor-gpu.md`); not shipped | **Apache-2.0** for the Python packages: their `LICENSE` files and the `ai-edge-litert` classifier. The Android Maven artifacts' licence is **not yet verified**. | No (Python packages) | installed package metadata in `zimage-phone/convert/litert/.venv` | 2026-12-01 |
| MNN 3.6.1 (pip `mnn`) | Cross-vendor GPU spike only, on the Mac; not shipped | **BSD-3**, as the pip package's metadata states (`License: BSD-3`, classifier "BSD License"). The upstream repository's licence file was not read. | No, as stated | installed package metadata in `zimage-phone/convert/mnn/.venv` | 2026-12-01 |
| Gradle Wrapper (`bench/xgpu/litert-app/gradle/wrapper/gradle-wrapper.jar`, committed; Gradle 9.3.1 distribution) | Builds the spike's LiteRT app; not shipped | **Apache-2.0**: the jar's `META-INF/LICENSE` and `SPDX-License-Identifier: Apache-2.0` in its manifest | No | the committed jar | 2026-12-01 |
