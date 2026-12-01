# eval: the BookNLP floor on Cast's labelled English lines

Phase 0 of [HANDOFF.md](../HANDOFF.md). Off-the-shelf BookNLP 1.0.8 ("big" English models) runs on the harness's 12-chapter extract of Pride and Prejudice. Its quote attributions are then scored on the 153 labelled spans of `rune-whisperbook/integration/cast-eval/`, exactly as `score.py` scores the other set-ups. Results and reading: [docs/phase-0.md](../docs/phase-0.md).

```sh
eval/setup_booknlp.sh                                  # once: uv venv in work/booknlp/.venv, models in models/booknlp/ (downloads ~1.2 GB)
work/booknlp/.venv/bin/python eval/run_booknlp.py      # BookNLP on book_en_12.txt, offline, 4 CPU threads -> work/booknlp/out/
python3 eval/score_booknlp.py                          # -> eval/results/booknlp-en.json, per-span detail in work/booknlp/score-detail.tsv
```

| File | What |
|---|---|
| `requirements-booknlp.txt` | Pinned runtime, resolved for Python 3.13 on macOS arm64. `booknlp` itself is installed with `--no-deps`, because it lists TensorFlow but never imports it. |
| `setup_booknlp.sh` | Creates the virtual environment and downloads the three BookNLP model files, plus config and vocabulary of the two Google BERTs they are built on. Writes `models/booknlp/SHA256SUMS`. |
| `run_booknlp.py` | Runs the `entity,quote,coref` pipeline, which quote attribution needs, and writes `timing.json`. Three shims (in its docstring) keep BookNLP's code and weights unchanged on current libraries. |
| `score_booknlp.py` | Places Cast's spans and BookNLP's quotations in the book file by byte position, and takes the speaker of the most-overlapping quotation. It names BookNLP's characters by their most frequent proper name and imports `score.py`'s `verdict()`. Standard library only. |
| `results/booknlp-en.json` | Counts only, no book text: right / wrong / vague / silent, the same on the lines the rules leave open, per chapter, and seconds per line. |
| `pdnc_rescore.py` | Phase 1, decision 3. Finds every Cast span in PDNC's own edition of Pride and Prejudice (by letters and digits) and takes PDNC's human speaker label. Re-scores every cast-eval set-up, BookNLP and Claude's labels against it. Needs `scripts/fetch_phase1.sh`. Writes `results/pdnc-rescore-en.json`, plus `work/pdnc/pdnc-gold-en.json` (the PDNC labels by span id) and a per-span detail file. |
| `phase1_check.py` | The phase-1 check on a ranker run's predictions (`train/ranker.py predict`). Sets the threshold on the validation novel, then scores rules first, then the model, against PDNC's labels on Pride and Prejudice, Dickens and the cast-eval lines. By default it uses the judge decided on 2026-11-19, which counts bare surnames for the one speaking "Mr. <surname>"; `--strict-names` uses the earlier judge. Writes `results/phase1-<run>[-strict-names].json`, counts only. The files up to v3 keep the names they were committed with: `phase1-v1/v2/v3.json` use the strict judge, and `phase1-v3-bare-surnames.json` the decided one. `--descriptions` (v4 on) judges an answer that is a description key by the speaker's article-stripped PDNC names, and adds Oliver Twist's unnamed-speaker lines, the split-voice count and the bar. `--cast-eval` points at cast-eval's folder from a worktree. One entry per run in `docs/journal.md`. |

Everything under `rune-whisperbook/` is read, never written: `score.py` is imported with bytecode writing off. Book text, BookNLP's outputs and the models stay in the ignored `work/` and `models/` folders.
