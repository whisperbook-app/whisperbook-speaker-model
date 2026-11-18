# prep: Cast-aligned scene examples from PDNC

Phase 1 of [HANDOFF.md](../HANDOFF.md). Training and test examples use Cast's own segmentation, so the model learns from the spans it will see on the phone. Results and reading: [docs/phase-1.md](../docs/phase-1.md).

```sh
scripts/fetch_phase1.sh                                         # once: PDNC, LitBank, Ettin 150M (approved 2026-11-18)

# 1. Docker, offline: mark chapter headings so Document finds chapters
docker run --rm --network none -e PYTHONDONTWRITEBYTECODE=1 -v "$PWD":/repo -w /repo rust:1.99-trixie \
  python3 -I prep/chapterize.py

# 2. Native: the frozen Document and Cast binaries are macOS arm64
for f in work/texts/pdnc-*.txt; do
  PYTHONDONTWRITEBYTECODE=1 ../whisperbook-contracts/.venv/bin/python prep/cast_books.py --text "$f" --name "$(basename "$f" .txt)"
done
PYTHONDONTWRITEBYTECODE=1 ../whisperbook-contracts/.venv/bin/python prep/cast_books.py \
  --text ../rune-whisperbook/integration/handoff-e2e/books/book_en_12.txt --name harness-en12

# 3. Docker, offline: scenes, rosters and PDNC targets
B=../rune-whisperbook/integration/handoff-e2e/books
docker run --rm --network none -e PYTHONDONTWRITEBYTECODE=1 -v "$PWD":/repo -v "$(cd $B && pwd)":/books:ro -w /repo \
  rust:1.99-trixie python3 -I prep/build_examples.py --books-dir /books
```

| Step | Where | Why there |
|---|---|---|
| `chapterize.py` | Docker | Document starts a chapter at a paragraph beginning with "# ", "Chapter " or "Chapitre ". Gutenberg's "CHAPTER II." or a lone "IV" matches none of them, so each marker paragraph gets "# " in front, as the harness books do. `inserted_at` keeps PDNC's offsets usable. |
| `cast_books.py` | native | Runs the frozen r17 processors (`wb-worktrees/.frozen-bins/r17`) like cast-eval's `measure.py`: Document, then per chapter Cast's segment and mentions, one reconcile, and the rules (`default`) attribution. These binaries are Mach-O arm64, so they cannot run in a Linux container. |
| `build_examples.py` | Docker | Builds scenes of at most 4,000 characters plus 2 context paragraphs, a cleaned roster per chapter (titled names kept, with particles such as "van der"; bare titles, sentence openers and contractions dropped), per-candidate facts, and PDNC targets. |

The Docker image is the local `rust:1.99-trixie` (image `sha256:8a4e90c7…`), used only for its Python 3.13.5; nothing is pulled and the container has no network. Every output goes to the ignored `work/` folder: chapterized texts, Cast outputs, and examples, which all contain book text.
