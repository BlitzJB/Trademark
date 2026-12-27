# Reading names out of logos

About 60% of recent India journal applications are pictures with no typed name.
This reads the name from the picture so the name alarms can use it. First draft:
the results below have not been independently reviewed.

There are two readers:

- **Main:** two open vision models on a rented GPU, plus IndicOCR for logos with
  Indian letters. Best results.
- **Without a GPU:** `LogoReader`, an ordinary text reader on a CPU. English letters only.

Neither sends a logo to a hosted service. A `failed` logo has not been read:
never treat it as one without a name.

## Repeat the main run

`SET=FOLDER` means a folder with a `marks.jsonl` and its pictures, for example
`open=failure-corpus/open`.

    pip install -r logo_reading/requirements.txt
    python -m logo_reading.gpu.pack pack.tar open=CORPUS/open week=WEEK

    # on the GPU machine, with pack.tar and logo_reading/gpu/job.py copied over
    pip install "vllm==0.36.*" && tar xf pack.tar && python job.py q8vl,q35_9b

    # on any machine with llama.cpp, and IndicBlockOCR-Q8_0.gguf with its
    # mmproj file from huggingface.co/Hansda/indic-ocr-GGUF, revision 086a07a5
    python -m logo_reading.indic llama-server MODEL MMPROJ readers/indic.jsonl \
        readers/q8vl.jsonl readers/q35_9b.jsonl -- open=CORPUS/open week=WEEK

    python -m logo_reading.combine NAMES/names-open.jsonl open readers/q8vl.jsonl readers/q35_9b.jsonl readers/indic.jsonl
    python -m logo_reading.score_names checked_logos.csv NAMES/names-checked.jsonl     # what is passed on
    python -m logo_reading.score_readers checked_logos.csv CORPUS readers/q8vl.jsonl   # accuracy
    python -m logo_reading.alarm CORPUS NAMES WEEK/marks.jsonl results/logo-reading    # alarms

The raw answers of every reader are in the project files, `logo-reading/readers/`,
so everything after the GPU step repeats without a GPU. The A40 run of six models over
about 5,000 logos cost about $0.47. `job.py` is a tidied copy of the script used in that
run, with the same prompt and settings. It has since read 32 corrected pictures with vLLM 0.36.0, none failed.

The alarm step stops, and writes nothing, if any picture has no usable reading. Name the
ids you accept as unread with `--allow-unread`; their pairs are written as `na` with the reason.

### Frozen inputs for the held-out run

The held-out readings are not made again: the raw answers exist and `combine.py` joins
them. That check is frozen at an earlier commit: combine.py as of 15fa2c73, alarm.py as of
6a53d8c. Later rules, such as `second` for every logo, are not in it. At those commits `sha256sum` gives:

| File | Starts with |
|---|---|
| readers/q8vl.jsonl | f74104c00475 |
| readers/q35_9b.jsonl | 70bcf24dbde4 |
| readers/bodhan_routed.jsonl | 32f43231a7c9 |
| names-heldout.jsonl | 130130cbac70 |

## What each name is passed on as

`combine.py` gives every line a role. `main`, `indic` and `second` are candidate names
for all the name alarms. `other` (taglines, pack text) is for strict alarms only.

- `second` is the first other line that looks like a brand, one per vision model:
  DIAMATRIX under KGK, GREEN MIRACLE under Stanes. 1,404 of 3,311 week logos have one, and
  most are only taglines. Use it for new applications, never for a client's own logo,
  whose names a person should confirm once at intake.
- `--if-unsure` adds the names from two more vision models where the main two disagree. It
  is off by default, because it recovers little. See the results below.
- Outside Devanagari the vision models often invent a name, so IndicOCR's text and its
  spelling in English letters come first and theirs get a low confidence.

## Results

**Names passed on to the alarms.** This is the figure that matters for matching: each
name counts on its own, and `other` lines do not count (`score_names.py`).

| Checked logos | Contains the name | Equals the name | First name equals it |
|---|---:|---:|---:|
| Random journal logos (188) | 97% | 95% | 86% |
| Kept-back logos (95) | 97% | 91% | 83% |
| Indian script (46) | 87% | 78% | 37% |

These count the first brand-like line of every logo, which adds names and so chances to be right;
before that rule the first two rows were 95% and 96%. The Indian-script rules were changed after seeing these 46 logos (80% before), so that
row is optimistic.

**Any line read.** Looser: it counts `other` lines, and lines run together. Use it to
compare readers, not to predict matching (`score_readers.py`).

| Reader | Random journal logos (188) | Kept-back logos (95) | Indian script (46) | Brazil refusals (196) | Logo disputes (193) | US decisions (71) |
|---|---:|---:|---:|---:|---:|---:|
| Qwen3-VL-8B | 94% | 97% | 46% | 82% | 81% | 77% |
| Qwen3.5-9B | 97% | 98% | 57% | 87% | 82% | 83% |
| Qwen3.5-4B | 96% | 93% | 33% | 88% | 83% | 77% |
| Gemma 4 E4B | 94% | 95% | 41% | 84% | 77% | 77% |
| **Main reader** (first two and IndicOCR) | **98%** | **98%** | **91%** | **90%** | **84%** | **83%** |

- The first three columns are logos labelled by Claude, not checked by a person. Six
  labels that also accepted a misreading were corrected after review.
- The last three use filed names, some of which are not drawn in the picture at
  all (the Facebook f), so those scores are too low.
- The main reader gives more readings than one model, so it has more chances to be right.
- `LogoReader` got 93% and 93% on the first two columns, Tesseract 52%, EasyOCR 61% and
  one pass of PP-OCRv6 83% on the first, all with the labels before that correction.

### On the failure corpus, open part

- The 28 name alarms catch 50 of 86 logo disputes; 40 of those need a read name.
  Of the 36 still missed, one (Grand Vivanta, a tiny picture) is a clear misreading.
  Nearly all the others have a side with no words, or names that do not resemble each
  other, so they need the picture alarms.
- The strict alarms here (`alarm.py`) add no real conflict to the name alarms. They are
  kept because they also see `other` lines.
- Measured with 28 name alarms (without the three that need the embedding model), on the
  open cases and one real week:

  | Names passed on | Real conflicts, of 741 | Trips a week per client |
  |---|---:|---:|
  | `second` only beside initials, also on client logos | 629 | 21.7 |
  | `second` for every application, never for clients (**now**) | 629 | 24.8 |
  | the same, with `--if-unsure`, both spare models | 629 | 26.3 |
  | the same, with `--if-unsure`, only where the spare models agree | 629 | 25.0 |

  Two more cases trip but are not counted: 1894 meets through the word vodka, and 2207 passes
  a cut-off by 0.3%. The corpus hardly contains the case `second` is for. A reviewer's 245 new
  week logos do: second brands beside a long main name were lost 43% of the time (11
  names), and this rule recovers 32 of 51 such losses by the reviewer's count.
- On the reviewer's labels, with 1,185 client names each changed in at most one way, the 28 alarms
  and the strict ones lose this many catches because of the reading:

  | Names passed on | Main brand, of 994 | Second brand, of 182 |
  |---|---:|---:|
  | `second` only beside initials | 19 | 25 |
  | `second` for every application (**now**) | 19 | 7 |
  | the same, with `--if-unsure`, both spare models | 14 | 6 |
  | the same, with `--if-unsure`, only where the spare models agree | 17 | 6 |

  **The spare models stay off.** They bring back 5 of 19 main-brand losses for 1.6 more trips a
  week per client, and only 2 of the 5 because a spare model read the name (Rela, V2). The other 3
  are chance likenesses to a wrong reading of one Bengali logo. The labels are Claude's and
  come from the test week.
- On the 104 constructed logo cases the strict alarms catch 81 with read names and 81
  with the true names, so there the reading costs nothing.

### The two rules written from court cases

- **Lookalike letters** (WQVV passes for WOW, `logoread-glance`): 0 trips on the open
  corpus and 0 among 5,173 real applications. It costs nothing, but has caught only the case it was
  written for.
- **Size split** (OCBERG with a large OCB): fired on 7 of 1,030 corpus logos and helped
  none. It does not generalise, and is only in `LogoReader`. The main reader reads the
  filing's picture as both Ocberg and Ocb, so `logoread-same` trips against OCB. On the copy
  printed in the court order it does not see OCB.

### Not tested

- PaddleOCR-VL 1.8 and altslate/indic-ocr did not start in this vLLM version.
- Claude and other hosted models.
- The held-out part of the corpus, which is scored once, after review.

IndicOCR's licence (Bodhan AI) allows commercial use but restricts offering the model
itself to others. Check it before shipping.

## How the CPU reader works

    python -m logo_reading.get_models models/logo-reading
    python -m logo_reading.evaluate checked_logos.csv SUITES models/logo-reading out.jsonl

`LogoReader(models).read(path)` returns a status (`text`, `no_text` or `failed`)
and every plausible reading, best guess first.

- At several sizes, because one pass misses words that fill the frame.
- Badges are straightened first, so text around the edge becomes a line.
- A capital-letter line is cut where the letters change size. The OCBERG logo
  from CS(COMM) 699/2021 also gives OCB.
- Letters that pass for others are swapped as an extra reading. The WQVV logo
  from CS(COMM) 883/2023 also gives WOW.

### What the CPU reader gets wrong (20 of 283 names)

| Kind | Misses | Example |
|---|---:|---|
| A drawing stands in for a letter | 7 | Tinge, Studio Touch |
| Text curves around a badge | 4 | Bengal Assam Railway |
| Handwritten or brush lettering | 4 | Krishna |
| Unusual letter shapes | 3 | IFG |
| Word fills the frame | 1 | Inplass |
| Faint or low contrast | 1 | 100x Life |
