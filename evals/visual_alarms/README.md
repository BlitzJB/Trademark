# Visual alarms

Separate strict alarms for marks that look alike: logo against logo, typed name against logo, and typed names
that look alike. Any alarm that trips makes the pair a candidate for an agent to look into. Built to run next
to the name and logo-reading alarms, not alone. Status: review round 1 worked in; the
held-out part of the corpus has not been scored.

## Results, open part of the failure corpus

**The fair test of the pictures:** 220 of the 741 real conflicts have a picture, and names and logo reading together
miss 36 of those. The visual alarms catch **35 of the 36**. The one left is Sony against Barão das Capas, where the
picture we hold shows no link. Most of the other catches below are typed names, which other alarms catch too.

| Nothing exempted | Visual alarms alone | With the name and logo-reading alarms |
|---|---|---|
| Real conflicts caught, first records | 647 of 741 (87.3%) | 711 of 741 (96.0%) |
| Real conflicts caught, corrected records | 661 | 723 (97.6%) |
| Constructed conflicts caught | 365 of 381 | 381 of 381 |
| Harmless near misses that trip | 51 of 253 | |
| Trips per client in a real week (journal 2292) | 7.6 | 30.0 |
| ... the 33 clients with a logo | 15.5 | **47.7** |
| ... the 67 clients with only names | 3.7 | 21.3 |

The right-hand column depends on the other threads' files, which keep changing. With their files of 27 December,
11:35 UTC, all alarms together catch 724 at 37.2 trips per client (56.7 with a logo, 27.6 with only names). The visual
column has not moved.

Plan the agent step on the two client groups, not on the average. The other alarms alone catch 667 at 25.6 trips.

| Alarm | Real caught | Trips per client a week | Real conflicts caught by no other alarm of any thread |
|---|---|---|---|
| same picture | 180 | 1.3 | 0267, 0706, 1145 |
| shared piece of a picture | 159 | 2.0 | 0708, 1057, 1269 |
| picture idea in words | 32 | 1.0 | 0631 |
| typed name against logo | 54 | 2.6 | none |
| typed names, drawn | 380 | 0.8 | 0235 |
| typed names, not drawn | 438 | 1.4 | 0080, 0223, 0342, 0675, 1928, 1930, 2272 |

Fragile among these: 0267 (only a shield shape matches), 0080 (one check, by a small margin), 0708 (the finder missed
the small word Vivanta, so it was compared as if it were a drawing), 0702 and 1269 (margins of 0.5 and below).

As the cut-offs tighten (strictness, see below). "All" includes the other two threads' alarms at their own settings:

| Strictness | Real caught | Of the 36 | All: real caught | Trips per client | 100 clients | 1,000 clients | All: trips per client | With a logo | Names only |
|---|---|---|---|---|---|---|---|---|---|
| 0.05 | 549 | 28 | 699 | 1.3 | 128 | 1,280 | 26.0 | 37.8 | 20.2 |
| 0.1 | 586 | 29 | 701 | 2.1 | 214 | 2,140 | 26.5 | 39.3 | 20.3 |
| 0.25 | 621 | 34 | 707 | 4.2 | 423 | 4,230 | 27.7 | 42.3 | 20.6 |
| **0.5** | **647** | **35** | **711** | **7.6** | **758** | **7,580** | **30.0** | **47.7** | **21.3** |
| 1 | 666 | 35 | 712 | 13.6 | 1,359 | 13,590 | 34.5 | 57.8 | 23.0 |
| 2 | 682 | 35 | 712 | 25.0 | 2,502 | 25,020 | 44.1 | 78.8 | 27.0 |

### On unseen cases

The checks were chosen on the open part, which flatters it. `crossval.py` picks from 112 candidate checks with one
mechanical rule on four fifths of the cases and scores the rest, six times over: **703 to 706** with the other alarms,
where the same rule choosing on every case gets 712 and our list gets 711. Alone: 631 to 639 against 650. The checks
for figures were also designed after seeing 0631 and 0702, so those two catches are not evidence for new cases.

### Changes in round 1

| Step | Alone | With the others | Trips per client, visual | All |
|---|---|---|---|---|
| Before, first records | 645 | 710 | 6.6 | 29.1 |
| Logos whose words the finder missed are no longer "wordless" | 645 | 710 | 6.6 | 29.1 |
| Old checks on the corrected records | 659 | 722 | 6.6 | 29.1 |
| Figures cut out and named, DINOv3 on parts; corrected records | 661 | 723 | 7.6 | 30.0 |
| The same, first records | 647 | 711 | 7.6 | 30.0 |

On the 19 corrected cases the old checks and cut-offs already caught 16: those misses were missing pictures, not weak
alarms. Still missed: 1871, 2331 and 2373. Do not count 0449 (Sicoob against 3AInter) as proven: both archive pictures
are cut to their left third, and what matches is largely the cut triangle.

## How a check decides

1. Every logo is looked at in several ways: whole, words painted out, each symbol, each lettering block, crops,
   and redrawn in one plain dark-on-white style. Typed names are drawn in two fonts, or fed to the model as text.
2. Frozen models turn each look into a vector: PE-Core L/14-336, SigLIP 2 SO400M/16-384, and two
   universal text-and-image models, Qwen3-VL-Embedding-8B and EmbeddingGemma 2.
   Two small layers trained in seconds sit on the first two (`train.py`): `safety` on 881 real Brazilian refusals
   that share no name or rare word with the corpus, `symbol` on logos with and without their own words.
3. A likeness is expressed in standard deviations above the 200 most similar neutral marks, averaged over the
   client's side and the application's side. A plain mark that resembles everything therefore needs more.
4. Figures are also cut out alone, because one that touches the lettering is lost in a crop: blobs of one ink colour,
   drawings inside a filled shape (from the filings thread), and boxes from a vision model asked to list every figure.
   That model also names each figure, and the names are compared. With many cut-outs a side, the best raw match is
   nearly always two ordinary letters, so in the "own" checks each cut-out is measured against its own neutral
   likenesses first. PUMA against SOL is caught by the names
   of the figures ("leaping cat", "silhouette of a leaping animal"), not by the cut-outs, which need strictness 1 or more.
5. **Strictness** is one number for all checks: how often a neutral client mark may trip the check in a neutral
   week. The cut-offs follow from it and from journal issue 2291 alone. The cases never set a cut-off.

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
| DINOv3 L, whole | nothing the others missed; on parts it is now used, because it alone sees 0702 (a C in a square, with and without words) |
| Tile-by-tile comparison (DINOv3, PE-Core) | finds a few more small shared symbols, none unique in the suite |
| Colour and layout of packs | 4 to 6 real conflicts, none unique |
| Turned, mirrored and recoloured copies | little beyond the plain-style looks, but the corpus has no real case of any of them, so barely tested |
| Client name against what a logo pictures ("a logo with a picture of NAME") | no new conflict; lives in PR 9 |
| SigLIP 2 reading bare names; SigLIP 2 on lettering | trip on 3% to 8% of unrelated Portuguese names, so they react to the language |
| PE-Core bigG/14-448 | slower, and adds no conflict over the smaller PE-Core L |
| Qwen3-VL-Embedding-2B | replaced by the 8B model |
| Gemini Embedding 2 | not tested, no key |

## Known limits

- **Source style.** Mismatched pairs from one source trip more than the design rate: up to 0.8% for whole
  pictures, and 1% to 3% for Portuguese names with some text checks, against 50% to 90% for true pairs.
  `control.py` prints this for every check. Recall is not explained by it, but load outside India would be higher.
- The corpus backs a visual claim for only a few kinds of conflict: wordless pictures (19 real cases), same picture
  with unlike names (11), and packs (25, of which 21 are also caught by names). There are at most 2 real cases of the
  same object drawn differently, a client symbol in a busier logo, or another brand's logo in the artwork, and none
  of mirrored logos, 3D shapes, faces, deities, or copied emblems, layouts or lettering styles.
- The word finder reads nothing in 3% of logos, and about half of those do have words (1.5% of the week).
- Neutral marks come from issue 2291, which also supplied many constructed and near-miss marks: 119 of 186 clients
  in those picture pairs have a near copy there. The reviewer removed the copies and no result changed.
- Famous brands may be known to the models from training.
- Side and category labels in the corpus were not checked by a lawyer.

## Run it again

    pip install -r evals/visual_alarms/requirements.txt
    export VISUAL_WORK=work FAILURE_CORPUS=.../failure-corpus EVAL_SUITES=.../suites
    python -m evals.visual_alarms.alarms --strictness 0.5 --out results/visual-logos     # about a minute
    python -m evals.visual_alarms.curve  OTHER_THREADS_RESULTS...
    python -m evals.visual_alarms.control
    python -m evals.visual_alarms.crossval OTHER_THREADS_RESULTS...      # about 15 minutes the first time
    python -m pytest tests/test_visual_alarms.py

The vectors are saved in the project files, so no GPU is needed. Copy `eval/visual-work/work/` to `VISUAL_WORK`;
the pictures (only needed to make new vectors) are split: `cat store/img.tar.part-* | tar x -C store`.
From nothing: `prepare`, then on a GPU `describe write`, `describe embed`, `figures find`, `figures embed`,
`embed MODEL`, `embed MODEL --plain`, `embed pel --figures`. All of these add only what is missing, so new marks are cheap;
about three hours on an A5000, about a dollar. Saved scores carry a hash of the marks, weeks, vectors and code,
so another week never gets old scores, and a mark without a vector stops the run. DINOv3 gives NaNs in float16; use float32.

`alarms` writes `pairs.csv` and `week.csv` in the corpus's shared format, and the cut-offs to `settings/cutoffs.txt`.
A pair of a kind an alarm judges, but where nothing could be compared, is written as `na` with the reason. On the open part
that is 239 logo pairs for "picture idea in words". `week.csv` also holds the 24 client marks from corrected records;
every load figure here leaves them out.
