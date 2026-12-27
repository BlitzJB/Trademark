# Visual alarms

Separate strict alarms for marks that look alike: logo against logo, typed name against logo, and typed names
that look alike. Any alarm that trips makes the pair a candidate for an agent to look into. Built to run next
to the name and logo-reading alarms, not alone. Status: first draft, before the independent reviews; the
held-out part of the corpus has not been scored.

## Results, open part of the failure corpus

| | Visual alarms alone | With the name and logo-reading alarms |
|---|---|---|
| Real conflicts caught, nothing exempted | 645 of 741 (87.0%) | 707 of 741 (95.4%) |
| Constructed conflicts caught | 365 of 381 | 381 of 381 |
| Harmless near misses that trip | 51 of 253 | 106 of 253 |
| Trips per client in a real week (journal 2292) | 6.6 (middle client 4, worst 29) | 28.7 (middle 24, worst 217) |

The other alarms alone catch 662 at 25.0 trips, so the pictures add 45 real conflicts for 3.7 trips.

| Alarm | Real caught | Trips per client a week | Caught by no other alarm of any thread |
|---|---|---|---|
| same picture | 180 | 1.3 | 3 |
| shared piece of a picture | 149 | 1.1 | 3 |
| typed name against logo | 54 | 2.6 | 1 |
| typed names, drawn | 380 | 0.8 | 1 |
| typed names, not drawn | 438 | 1.4 | 8 |
| picture idea in words | 28 | 0.7 | 0 |

As the cut-offs tighten (strictness, see below). "All" includes the other two threads' alarms at their own settings:

| Strictness | Real caught | All: real caught | Trips per client | Trips, 100 clients | Trips, 1,000 clients | All: trips per client |
|---|---|---|---|---|---|---|
| 0.05 | 548 | 695 | 1.2 | 117 | 1,170 | 25.4 |
| 0.1 | 586 | 698 | 1.9 | 188 | 1,880 | 25.8 |
| 0.25 | 620 | 703 | 3.7 | 373 | 3,730 | 26.8 |
| **0.5** | **645** | **707** | **6.6** | **661** | **6,610** | **28.7** |
| 1 | 665 | 708 | 11.8 | 1,176 | 11,760 | 32.4 |
| 2 | 681 | 710 | 22.0 | 2,197 | 21,970 | 40.9 |

## How a check decides

1. Every logo is looked at in several ways: whole, words painted out, each symbol, each lettering block, crops,
   and redrawn in one plain dark-on-white style. Typed names are drawn in two fonts, or fed to the model as text.
2. Frozen models turn each look into a vector: PE-Core L/14-336, SigLIP 2 SO400M/16-384, and two
   universal text-and-image models, Qwen3-VL-Embedding-8B and EmbeddingGemma 2.
   Two small layers trained in seconds sit on the first two (`train.py`): `safety` on 881 real Brazilian refusals
   that share no name or rare word with the corpus, `symbol` on logos with and without their own words.
3. A likeness is expressed in standard deviations above the 200 most similar neutral marks, averaged over the
   client's side and the application's side. A plain mark that resembles everything therefore needs more.
4. **Strictness** is one number for all checks: how often a neutral client mark may trip the check in a neutral
   week. The cut-offs follow from it and from journal issue 2291 alone. The cases never set a cut-off.

The list of checks was chosen on the open part, so its recall is slightly flattering: choosing on four fifths and
scoring on the rest gave 618 where choosing on everything gave 626 (an earlier version of the list).

## Universal models: is drawing the name first still needed?

One check each, at strictness 1, real conflicts caught (trips per client a week). "Fed" means the typed name goes
straight into the model.

| Model | Logo against logo | Typed name fed, against logo | Typed names fed, against each other |
|---|---|---|---|
| Qwen3-VL-Embedding-2B | 153 (0.6) | 41 (1.3) | 375 (0.8) |
| Qwen3-VL-Embedding-8B | 148 (0.8) | 46 (1.3) | 390 (0.8) |
| EmbeddingGemma 2 | 156 (0.7) | 47 (1.4) | 397 (0.8) |
| PE-Core bigG/14-448 | 172 (1.4) | 43 (1.1) | 312 (0.8), prompted as a logo |

No drawing step is needed, and both routes are kept because they catch different pairs. On the 38 letter-trick
cases (such as OCB against 0C8), at strictness 0.5, drawing the names catches 32 to 33. EmbeddingGemma 2 matches that
with no drawing (33) when the name is worded as "a logo with the word ...", but only 19 with the bare name; the other
models reach 4 to 26. WOW against WQVV and VVOVV trips at 0.5 only when drawn (SigLIP 2), or, for WQVV, with PE-Core's
logo wording. Replacing Qwen 2B with the 8B model and EmbeddingGemma 2 adds two real conflicts
across all threads, one of them GLOBE against its Tamil spelling.

## What we tried and left out

| Tried | Outcome |
|---|---|
| DINOv3 L, whole and in parts | caught nothing the others missed |
| Tile-by-tile comparison (DINOv3, PE-Core) | finds a few more small shared symbols, none unique in the suite |
| Colour and layout of packs | 4 to 6 real conflicts, none unique |
| Turned, mirrored and recoloured copies | little beyond the plain-style looks |
| SigLIP 2 reading bare names; SigLIP 2 on lettering | trip on 3% to 8% of unrelated Portuguese names, so they react to the language |
| PE-Core bigG/14-448 | slower, and adds no conflict over the smaller PE-Core L |
| Qwen3-VL-Embedding-2B | replaced by the 8B model |
| Gemini Embedding 2 | not tested, no key |

## Known limits

- **Source style.** Mismatched pairs from one source trip more than the design rate: up to 0.8% for whole
  pictures, and 1% to 3% for Portuguese names with some text checks, against 50% to 90% for true pairs.
  `control.py` prints this for every check. Recall is not explained by it, but load outside India would be higher.
- 34 real conflicts are missed by every alarm. Three have pictures: Red Bull against Pinkcow, Sony against Barão
  das Capas (no visible link in the picture we hold), and Puma against SOL (a tiny cat inside the lettering).
  About eleven turn on a logo or pack picture we do not have. The rest are meaning or spelling. None is exempted.
- Case 0642 has a broken-image icon as the client's picture.
- Famous brands may be known to the models from training.
- Side and category labels in the corpus were not checked by a lawyer.

## Run it again

    pip install -r evals/visual_alarms/requirements.txt
    export VISUAL_WORK=work FAILURE_CORPUS=.../failure-corpus EVAL_SUITES=.../suites
    python -m evals.visual_alarms.alarms --strictness 0.5 --out results/visual-logos     # about a minute
    python -m evals.visual_alarms.curve  OTHER_THREADS_RESULTS...
    python -m evals.visual_alarms.control
    python -m pytest tests/test_visual_alarms.py

The vectors are saved in the project files, so no GPU is needed. Copy `eval/visual-work/work/` to `VISUAL_WORK`;
the pictures (only needed to make new vectors) are split: `cat store/img.tar.part-* | tar x -C store`.
From nothing: `prepare`, then on a GPU `embed MODEL`, `embed MODEL --plain`, `describe write`, `describe embed`;
about two hours on an A5000, well under a dollar. DINOv3 gives NaNs in float16; use float32.

`alarms` writes `pairs.csv` and `week.csv` in the corpus's shared format, and the cut-offs to `settings/cutoffs.txt`.
