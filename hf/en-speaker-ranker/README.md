---
license: mit
language:
- en
base_model: jhu-clsp/ettin-encoder-150m
pipeline_tag: token-classification
tags:
- speaker-attribution
- quotation-attribution
- literature
- onnx
- on-device
---

# Whisperbook English speaker ranker (v3)

A small model that names who speaks each line of dialogue in an English novel, or says it does not know. It is the speaker model of Whisperbook, an offline audiobook reader that gives each character a voice. It runs inside the reader's character-analysis processor (Cast), on the phone, with no network.

- **Base model:** [jhu-clsp/ettin-encoder-150m](https://huggingface.co/jhu-clsp/ettin-encoder-150m) (MIT), fine-tuned as a ranker.
- **Training labels:** [PDNC, the Project Dialogism Novel Corpus](https://github.com/Priya22/project-dialogism-novel-corpus) (CC BY 4.0): 16 novels for training, *The Age of Innocence* for validation and the threshold.
- **Weights licence:** MIT. Training labels: CC BY 4.0. Please cite the PDNC paper (Vishnubhotla, Hammond and Hirst, LREC 2022).

## What it does

Cast segments a chapter into narration and dialogue, finds the names, and groups them into candidates. Its rules attribute the lines they can: a line with "said Elizabeth" next to it. For each scene (at most 4,000 characters, two blocks of context, a roster of at most 40 names), the model scores every roster name, plus "no one", for each line the rules leave open. It names a speaker only when the best name's probability reaches the path's threshold; otherwise the line stays **unknown**. The probability is not calibrated, so Cast reports no confidence.

## Measured (Whisperbook's own checks, scored against PDNC's human labels)

- **Precision on held-out novels:** 0.986 on *Pride and Prejudice*, and 0.985 on the two Dickens novels (*Hard Times*, *Oliver Twist*), on the lines it names. The Dickens figure uses the judge decided on 2026-11-19, which accepts a bare surname such as "Bounderby"; under the earlier strict judge it was 0.909.
- **cast-eval** (Whisperbook's labelled lines, 97 clean spans): 50 right, 0 wrong, the rest unknown.
- These are agreement and precision figures on a small set of 19th-century novels. They are not a general accuracy claim, and lines the model leaves unknown are not counted as right.

## Files

Two packs. Each file is pinned by SHA-256 in the app and in Cast; a file with other bytes is refused.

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
| `branches_T1024.bin` | 127,102,976 | `3bc9fbe80b7d90e6b2a93deb7104e0ae523042179617a7579c4cf5c0bf47d8f7` |
| `branches_T1536.bin` | 147,107,840 | `984a3b3016ed5df62ce36f879f87553b0086ec736e4a064884230ef4a699bcdc` |
| `branches_T2048_p0.bin` | 34,373,632 | `1bb56258f409f541e04cfe68cd8b266e2ec00ac081a3d180131255f6ca3fc5d4` |
| `branches_T2048_p1.bin` | 41,271,296 | `796af37f695cc4bdf80cbe260c5a92b8c80808b7989bc2c86bc5920f5e697de9` |
| `branches_T2048_p2.bin` | 34,476,032 | `f77f2fc2fca131b5b6fed1a17262e0df7ba00aa6e4eaa243d7c6e2a36773a7f9` |
| `branches_T2048_p3.bin` | 41,197,568 | `baafbff528126e7593ed35ecdcedacef98dfecb95808d9b48b5b292d1351489e` |

The `branches_*.bin` files are QNN context binaries, compiled with Qualcomm's QAIRT 2.44.0.260225 for the v73 HTP. They run only with that runtime, whose libraries are not here: the app ships them under Qualcomm's licence.

**Measured on one phone** (Nothing Phone (3), SM8735): in Cast, the NPU pack gives the same answers as the NPU build measured during development, on every line of *The Age of Innocence* and of a 12-chapter English test book. A whole book runs 5.8 to 6.3 times faster than with the CPU pack, at under half its peak memory.

## Limits

- English only, whole books only: the roster uses the previous chapter's names.
- Trained on 19th- and early 20th-century novels. Modern dialogue conventions are untested.
- Cast joins people who share a label. Its rules, not the model, decide what counts as dialogue.
- "Unknown" is the expected answer for many lines; it is not an error.
