---
license: cc-by-4.0
language:
- en
pretty_name: Literary speaker attribution scenes (from PDNC)
task_categories:
- token-classification
- text-classification
tags:
- speaker-attribution
- quotation-attribution
- literature
- novels
- dialogue
size_categories:
- 10K<n<100K
configs:
- config_name: default
  data_files:
  - split: train
    path: data/train.jsonl
  - split: validation
    path: data/validation.jsonl
  - split: test
    path: data/test.jsonl
---

# Literary speaker attribution scenes (from PDNC)

Scenes from 20 public-domain English novels. Each dialogue line is labelled with who speaks it, chosen from a roster of names that occur nearby. This is the training and evaluation data of [chakibmed/literary-speaker-attribution-ettin-150m](https://huggingface.co/chakibmed/literary-speaker-attribution-ettin-150m), the speaker model of the Whisperbook reader.

The speaker labels come from **[PDNC, the Project Dialogism Novel Corpus](https://github.com/Priya22/project-dialogism-novel-corpus)** (CC BY 4.0), aligned to the dialogue spans that Whisperbook's character processor (Cast) finds. Please cite PDNC:

> Krishnapriya Vishnubhotla, Adam Hammond and Graeme Hirst. *The Project Dialogism Novel Corpus: A Dataset for Quotation Attribution in Literary Texts.* LREC 2022.

## Splits

Split by book, as the model was trained:

| Split | Books | Scenes | Dialogue spans |
|---|---|---|---|
| train | 16: Alice's Adventures in Wonderland, Anne of Green Gables, Daisy Miller, Emma, Mansfield Park, Night and Day, Northanger Abbey, Persuasion, Sense and Sensibility, The Awakening, The Gambler, The Invisible Man, The Man Who Was Thursday, The Picture of Dorian Gray, The Sign of the Four, The Sport of the Gods | 1,898 | 45,530 |
| validation | The Age of Innocence (also used to set the model's abstention threshold) | 168 | 2,873 |
| test | Pride and Prejudice, Hard Times, Oliver Twist | 562 | 14,605 |

PDNC's 8 other novels are not included. Their authors died less than 70 years ago, so they may still be under copyright in the EU: Waugh, Forster (4 novels), Christie, Hemingway and Milne. Public-domain status here is judged from authors' and translators' death years, from general knowledge. It is not a legal review.

## Fields

One row per scene: a window of at most 4,000 characters of a chapter, preceded by up to two earlier paragraphs as context, with one paragraph per line.

- `book`, `chapter`, `window`: where the scene comes from.
- `text`: the scene's text.
- `roster`: candidate speaker names, at most 40. They are the names found in the chapter, titled names such as "Mrs. Bennet" kept whole, then the previous chapter's names. Aliases are not joined: "Lizzy" and "Elizabeth" are two entries, and both count as right for her.
- `mentions`: each occurrence of a roster name in `text`: `name` (index into `roster`), `start`, `end` (character offsets).
- `spans`: the scene's dialogue spans:
  - `start`, `end`: character offsets in `text`; `paragraph`: the paragraph's index.
  - `speaker`: PDNC's speaker for this line, or null when PDNC marks no quotation there.
  - `gold`: the roster indices that name `speaker`. It is `[]` when the speaker is not in the roster, where the right answer is "no one", and null when there is no label.
  - `rules`, `rules_label`: the answer of Cast's rules, as a roster index and as the name the rules found (null when they found none).
  - `facts`: for each candidate, twelve cues the model also reads. In order:
    - `named_inside`: named inside the span;
    - `tag_adjacent`: named in a reporting clause within 60 characters on the same line;
    - `same_line`: named on the same line;
    - `distance`: log-scaled distance to the nearest mention;
    - `rules_choice`: chosen by the rules;
    - `turn_own`, `turn_prev1`, `turn_prev2`, `turn_next1`, `turn_next2`: tags this paragraph, or the dialogue paragraph one or two before or after;
    - `addressed_before`: named inside the previous dialogue paragraph;
    - `addressed_in_turn`: named inside another span of this paragraph.

## How it was made

The novels' texts are PDNC's. Cast (rules profile) segments each chapter and finds the names, and PDNC's quotation annotations are aligned to Cast's spans. The examples are the exact inputs the model was trained and evaluated on, in a flatter format.

## Licence

**CC BY 4.0**, as PDNC's annotations. Attribution: cite the PDNC paper above, and link this dataset. The novel texts are in the public domain (see above).
