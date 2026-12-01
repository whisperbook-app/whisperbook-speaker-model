---
license: mit
language:
- en
base_model: jhu-clsp/ettin-encoder-150m
datasets:
- chakibmed/literary-speaker-attribution-pdnc
pipeline_tag: token-classification
tags:
- speaker-attribution
- quotation-attribution
- literature
- novels
- dialogue
- onnx
- on-device
- qualcomm
- snapdragon
---

# Literary speaker attribution, Ettin 150M (English)

A small model that names who speaks each line of dialogue in an English novel, or says it does not know. It is the speaker model of Whisperbook, an offline audiobook reader that gives each character a voice. It runs inside the reader's character-analysis processor (Cast), on the phone, with no network.

- **Base model:** [jhu-clsp/ettin-encoder-150m](https://huggingface.co/jhu-clsp/ettin-encoder-150m) (MIT), fine-tuned as a ranker.
- **Training data:** [chakibmed/literary-speaker-attribution-pdnc](https://huggingface.co/datasets/chakibmed/literary-speaker-attribution-pdnc), scenes from 20 public-domain novels labelled by [PDNC, the Project Dialogism Novel Corpus](https://github.com/Priya22/project-dialogism-novel-corpus) (CC BY 4.0): 16 novels for training, *The Age of Innocence* for validation and the threshold, three for testing.
- **Weights licence:** MIT. Training labels: CC BY 4.0. Please cite the PDNC paper (Vishnubhotla, Hammond and Hirst, LREC 2022).

## What it does

Cast segments a chapter into narration and dialogue, finds the names, and groups them into candidates. Its rules attribute the lines they can: a line with "said Elizabeth" next to it. For each scene (at most 4,000 characters, two blocks of context, a roster of at most 40 names), the model scores every roster name, plus "no one", for each line the rules leave open. It names a speaker only when the best name's probability reaches the path's threshold; otherwise the line stays **unknown**. The probability is not calibrated, so Cast reports no confidence.

## Measured (Whisperbook's own checks, scored against PDNC's human labels)

- **Precision on held-out novels:** 0.986 on *Pride and Prejudice*, and 0.985 on the two Dickens novels (*Hard Times*, *Oliver Twist*), on the lines it names. The Dickens figure uses the judge decided on 2026-11-19, which accepts a bare surname such as "Bounderby"; under the earlier strict judge it was 0.909. That rule was found by reading the model's errors on a test novel, *Hard Times*, so the 0.985 is optimistic: the test set informed the judge.
- **cast-eval** (Whisperbook's labelled lines, 97 clean spans): 50 right, 0 wrong, the rest unknown. Whisperbook's own labels for these lines were made by Claude and not checked by a person; they are used only for evaluation, never for training. Here the lines are scored against PDNC's human labels.
- These are agreement and precision figures on a small set of 19th-century novels. They are not a general accuracy claim, and lines the model leaves unknown are not counted as right.

## Files

Three packs. Each file is pinned by SHA-256 in the app and in Cast; a file with other bytes is refused.

### `cpu/`: any phone or computer (ONNX Runtime)

| File | Bytes | SHA-256 |
|---|---|---|
| `ranker-fp32.onnx` | 603,161,133 | `2168a69e5267283c0bea760a79fad98686d74f07542eb4719d4348dbd6062b04` |
| `tokenizer.json` (Ettin's, unchanged) | 2,132,967 | `9fd55248d51d33976b324fc11592e28071da7d41e0e9401dfb7082e30574b7b1` |

Threshold **0.977**. Cast profile `en-speaker-ranker-v1`.

### `npu-htp-v73/`: Snapdragon phones with a Hexagon v73 NPU (QAIRT 2.44)

The encoder's 22 attention and 22 MLP blocks run on the NPU in W8A16, in three sequence-length buckets: 1,024, 1,536 and 2,048 tokens. The residual stream runs in fp32 on the CPU, and the heads run on ONNX Runtime. Its answers differ from the CPU pack's on about 1% of lines, so it has its own threshold, **0.974**, set on *The Age of Innocence*. Cast profile `en-speaker-ranker-v1-htp`.

| File | Bytes | SHA-256 |
|---|---|---|
| `heads.onnx` | 6,589,713 | `e2f5a8a104be6d653bba6e9c9cc629a8b9d6e5f39fccf8a629fe95ca85a0c3fd` |
| `tokenizer.json` | 2,132,967 | `9fd55248d51d33976b324fc11592e28071da7d41e0e9401dfb7082e30574b7b1` |
| `manifest.txt` | 257 | `a727af52b1d3405d5c86bb9edbc6e25ec2e6c368f6908e6b3d71d13283e8c2e3` |
| `emb.f32` | 154,730,496 | `2a3da5b03931c97120fe331c0d027f860a35a5a8538e3dc7b10d927931d96a20` |
| `norms.f32` | 138,240 | `41d04d22d3c57cc246caa50bacefcef85c5d6867757531b5b2a5e68dd1084704` |

**Not published here:** the six QNN context binaries this pack also needs (`branches_T1024.bin`, `branches_T1536.bin`, `branches_T2048_p0.bin` … `p3.bin`, 425,529,344 bytes). They are compiled with Qualcomm's QAIRT 2.44.0.260225 for the v73 HTP and are not published yet, so the NPU pack is installed in the app by import, not downloaded from here. The QAIRT runtime libraries ship inside the app, under Qualcomm's licence.

**Measured on one phone** (Nothing Phone (3), SM8735): in Cast, the NPU pack gives the same answers as the NPU build measured during development, on every line of *The Age of Innocence* and of a 12-chapter English test book. A whole book runs 5.8 to 6.3 times faster than with the CPU pack, at under half its peak memory.

### `gpu-adreno-fp16/`: Snapdragon phones with an Adreno GPU (QAIRT 2.52)

The whole encoder, unquantised, in fp16 on the Adreno GPU through QNN's GPU backend: one DLC holding a graph per bucket (1,024, 1,536 and 2,048 tokens) with fp16 weights shared between them. No per-chip build: the GPU builds its kernels on the phone at first load. The graphs stop before the final norm; the heads (`npu-htp-v73/heads.onnx`, with `npu-htp-v73/tokenizer.json`) apply it in fp32 on ONNX Runtime. Cast profile `en-speaker-ranker-v1-gpu`.

| File | Bytes | SHA-256 |
|---|---|---|
| `encoder.dlc` | 316,589,248 | `831cfb87821c831357028453aa6cfc8930a03a951f1c8e507252fab34500879c` |

It was converted with Qualcomm's `qairt-converter` from QAIRT 2.52.0.261104, from this repository's fp32 encoder, and is published under this model's MIT licence. It contains no Qualcomm runtime; the QNN GPU and System libraries ship inside the app, under Qualcomm's licence.

**Measured** in Cast: the CPU pack's answers on 99.96% of the test novels' lines, at threshold 0.977. On a Nothing Phone (3) (SM8735) *The Age of Innocence* takes 127 s, against 80 s on the NPU and 498 s with the CPU pack, at a 1.4 GB peak. On a OnePlus 6T (SDM845, Adreno 630) it gives the CPU pack's answers on every line of a short sample but runs about 5.8 times slower than the CPU pack, so it does not pay on that generation of GPU.

## Using the ONNX graph (`cpu/ranker-fp32.onnx`)

**The text the model reads:** the scene's roster as a header, then the scene: `"<name 0> | <name 1> | … | <name R-1>\n\n<scene text>"`. It is tokenised with Ettin's `tokenizer.json` and truncated to 2,048 tokens. Let T be the tokens, S the dialogue spans that kept at least one token, and R the roster names.

| Input | Shape | Meaning |
|---|---|---|
| `input_ids` | int64 [1, T] | the tokens |
| `span_pool` | float [S, T] | row j averages span j's tokens (1/n on each) |
| `para_pool` | float [S, T] | the tokens of every span in span j's paragraph |
| `name_pool` | float [R, T] | name i's tokens in the header |
| `mention_pool` | float [R, T] | the tokens of name i's mentions in the scene (zeros if none) |
| `facts` | float [S, R, 12] | the twelve cues per span and name, as in the dataset's `facts`; `[0,0,0,1,0,0,0,0,0,0,0,0]` for a name with none |
| `has_mention` | float [S, R, 1] | 1 when name i is mentioned in the scene |

The output `logits` is float [S, R + 1]. Take a softmax over each row; the last column is "no one". Name the best roster name only when its probability reaches 0.977, and otherwise answer unknown. The [dataset](https://huggingface.co/datasets/chakibmed/literary-speaker-attribution-pdnc) holds the rosters, mentions, spans and cues in this form.

## Limits

- English only, whole books only: the roster uses the previous chapter's names.
- Trained on 19th- and early 20th-century novels. Modern dialogue conventions are untested.
- Cast joins people who share a label. Its rules, not the model, decide what counts as dialogue.
- "Unknown" is the expected answer for many lines; it is not an error.
