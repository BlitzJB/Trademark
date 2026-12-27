# Visual alarms

Separate strict alarms for marks that look alike: logo against logo, typed name against logo, and typed names
that look alike. Any alarm that trips makes the pair a candidate for an agent to look into. Built to run next
to the name and logo-reading alarms, not alone. Status: review rounds 1 to 3 worked in. The
held-out part was scored once, by the review thread, on the round 2 version; nothing here was changed because of it.

## Results, open part of the failure corpus

**The fair test of the pictures:** 220 of the 741 real conflicts have a picture, and all other alarms together miss 34 of
those. The visual alarms catch **33 of the 34**. The one left is Sony against Barão das Capas, where the picture we hold
shows no link. Most of the other catches below are typed names, which other alarms catch too.

The tables by strictness, by alarm and on unseen cases below are from round 2. "All alarms" adds the name, logo-reading and filing alarms, with their files of 27 December, 14:25 UTC. Those files keep changing.

| Nothing exempted | Visual alarms alone | All alarms |
|---|---|---|
| Real conflicts caught, first records | 647 of 741 (87.3%) | 727 of 741 (98.1%) |
| ... on unseen cases, see below | 631 to 638 | **721 to 723** |
| Real conflicts caught, corrected records | 661 | 738 (737 without 0449) |
| Constructed conflicts caught | 365 of 381 | |
| Harmless near misses that trip | 51 of 253 | |
| Trips per client in a real week (journal 2292) | 8.4 | 41.5 |
| ... the 33 clients with a logo | 17.9 | **64.4** |
| ... the 67 clients with only names | 3.7 | 30.1 |

Plan the agent step on the two client groups, not on the average. The other alarms alone catch 692 at 36.5 trips.

| Alarm | Real caught | Trips per client a week | Real conflicts caught by no other alarm of any kind |
|---|---|---|---|
| same picture | 180 | 1.3 | none |
| shared piece of a picture | 167 | 3.0 | 1057 |
| picture idea in words | 50 | 1.0 | 0631 |
| typed name against logo | 54 | 2.6 | none |
| typed names, drawn | 380 | 0.8 | none |
| typed names, not drawn | 438 | 1.4 | 0080, 2272 |

Fragile: 0267 (only a shield shape matches), 0080 (one check, by a small margin), 0708 (the finder missed
the small word Vivanta, so it was compared as if it were a drawing), 0702 and 1269 (margins of 0.5 and below).

As the cut-offs tighten (strictness, see below). "All" includes the other alarms at their own settings:

| Strictness | Real caught | Of the 34 | All: real caught | Trips per client | 100 clients | 1,000 clients | All: trips per client | With a logo | Names only |
|---|---|---|---|---|---|---|---|---|---|
| 0.05 | 551 | 26 | 718 | 1.4 | 137 | 1,370 | 37.0 | 52.8 | 29.2 |
| 0.1 | 586 | 27 | 720 | 2.3 | 228 | 2,280 | 37.6 | 54.4 | 29.3 |
| 0.25 | 623 | 33 | 726 | 4.6 | 461 | 4,610 | 38.9 | 58.1 | 29.5 |
| **0.5** | **647** | **33** | **727** | **8.5** | **847** | **8,470** | **41.6** | **64.8** | **30.1** |
| 1 | 666 | 33 | 727 | 15.2 | 1,518 | 15,180 | 46.6 | 76.6 | 31.8 |
| 2 | 682 | 33 | 727 | 28.1 | 2,814 | 28,140 | 57.4 | 101.9 | 35.5 |

### On unseen cases

The checks were chosen on the open part, which flatters it. `crossval.py` picks from 117 candidate checks with one mechanical
rule on four fifths of the cases and scores the rest, six times over: **721 to 723** with all other alarms, where the same rule
choosing on every case gets 727 and our list gets 727. Alone: 631 to 638 against 651. This covers only the choice of visual
checks; the other alarms were tuned on these cases too. The checks for figures were designed after seeing 0631 and 0702,
so those two catches are not evidence for new cases.

### Changes in round 3: changed copies

The reviewer printed 59 new devices on 59 real packs, exactly or changed, 885 packs in all. The cut-offs were set on issue 2291
only, and these packs were scored afterwards. The figures are for the detail matching alone:

| Copy, on bare artwork | Before, of 59 | Now, of 59 |
|---|---|---|
| exact, on its own paper / as ink only | 38 / 25 | 38 / 27 |
| mirrored | 10 | 28 |
| one flat colour | 12 | 23 |
| redrawn / redrawn, recoloured and turned | 8 / 4 | 14 / 11 |
| line drawing | 0 | 0 |
| all 15 kinds, of 885 | 251 | 332 |

- Details are also matched mirrored and with light and dark swapped, and logos that have a drawing get a cut-off of their own,
  because the letters of wordmarks turn up on every pack.
- 17 text-heavy packs were never searched, because the vision model's answer was cut off. They are now.
- Two logos that show the same thing on the same goods trip, however differently it is drawn. The rarer the thing, the higher the
  score, so the cut-off itself leaves out things on more than about 1% of logos: lions, cows and peacocks count, lotuses and crowns do not.
- Pictures with too few details are now unknown instead of 0.

Recall is unchanged (647 alone; all alarms unchanged). Load: visual 8.5 to 9.0 trips per client a week, all alarms +0.4; the
higher bar on picture names then took the visual load to 8.4 and all alarms down by 0.5.

### Changes in round 2: a client's device on someone else's pack

The corpus has hardly any such case, so recall on it cannot show this. The test is 140 devices cut from real logos of
issue 2292 and printed at a random place, 18% to 42% of its size, on a real pack from the same issue: on its own paper, as ink
only, or in one flat colour. The client is the full logo. The same packs without the device never trip.

| Added, in this order | Caught, of 140 | Real caught, first records (alone / all) | Trips per client (visual / all) |
|---|---|---|---|
| Round 1 list, symbols no longer painted out as letters | 65 | 647 / 727 | 7.6 / 40.8 |
| Every one-colour shape alone, and drawings inside a filled shape | 71 | 647 / 727 | 7.8 / 40.9 |
| Overlapping squares of the pack, three sizes | 90 | 647 / 727 | 8.4 / 41.5 |
| Small details that keep their arrangement (SIFT points, no model) | about 105 | 647 / 727 | 8.5 / 41.6 |
| Figures that show the same thing, compared by eye | 106 | 647 / 727 | 8.5 / 41.6 |

On paper 46 of 47, as ink only 40 of 47, in one flat colour only 20 of 46. These devices are exact copies; one drawn again by hand will be harder. The method was
settled on this same test, so the rate for new devices may be a little lower. No real conflict was gained or lost.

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
   Packs and other busy pictures are also cut into overlapping squares, and searched for the other mark's small details.
   That model also names each figure, and the names are compared. With many cut-outs a side, the best raw match is
   nearly always two ordinary letters, so in the "own" checks each cut-out is measured against its own neutral
   likenesses first. PUMA against SOL is caught by the names
   of the figures ("leaping cat", "silhouette of a leaping animal"), not by the cut-outs, which need strictness 1 or more.
5. The two checks on what a drawing is called need 1 more than their cut-off. Of the 142 weekly trips of that alarm, 81 were
   weaker than that, and no conflict rested on those alone: not on the open part, in 30 Indian court disputes or in 62 pack disputes.
   This bar was chosen on the open part. "Same thing, same goods" is an alarm of its own, without the higher bar, because no case tests it.
6. **Strictness** is otherwise one number for all checks: how often a neutral client mark may trip the check in a neutral
   week. The cut-offs follow from it and from journal issue 2291 alone. The cases never set a cut-off.

## One more alarm: same pack look

`packs.py` compares a client's pack with a new mark's picture, under any name. To the alarms above, any two packs look alike,
because they are measured against logos in general. This one measures both against the 30 most similar packs among the 106 in journal
issue 2291. It speaks when either picture is a pack and the goods classes overlap or are unknown. It uses the PE-Core
vectors and the `symbol` layer already saved, so there is no new model. It has its own results folder and changes no other alarm.

| | Same pack look | The alarms above |
|---|---|---|
| Court disputes over packs, not used to build it: claims caught, client records marked as packs | 61 of 61 | 61 of 61 |
| ... when the vision model alone decides that the client's picture is a pack | 55 | |
| ... with the other side's picture relit, black and white, cropped, recoloured or slanted | 59 or 60 | not run |
| Unrelated packs in the same class that trip, between court photographs | 13% | 43%, slightly less since |
| ... between journal pictures, the normal use | 2.7% | not run |
| Trips per client with a pack, a real week, same class | 0.6 (most 6) | |
| Open part, all alarms together, first records | 726 of 741 | 726 of 741 |
| Flags per client a week, all alarms, before / after the flag filter | 48.3 / 29.6 | 48.3 / 29.6 |

It adds no catch and no flag on the open part: each of its 6 weekly flags there was flagged already. Its use is as a second,
more telling opinion on packs, and as a safety net for copies the others may miss.

**Why the cut-off is not from the journal.** Photographs in court papers resemble each other about five times more often than journal
packs do, so a cut-off from the journal alone makes any check look nearly perfect. This one, 3.0, lets through 5% of the mismatched pairs among 25
open pack disputes. The 61 claims were not used for it, but they were seen before two simplifications (no colour, one
reference issue instead of twelve), so they are not a blind test of those.

**The older alarms were not made stricter on packs.** Asking pack pairs to reach a floor on this score as well loses no known conflict, but
it saves at most 0.6 flags a client a week after the filter. It would silence a client's emblem on a differently designed pack: of 140 built
pairs of packs that share only an emblem, the mildest floor silences 32 and the strictest 129. The mildest saves 0.05 flags.

**Mark client packs at intake** with `"pack": true` in the client's record. The vision model calls 6 of the 61 clients' packs "symbol and
words", and the alarm first stayed silent on those. One recognised pack, on either side, is now enough, which adds no flag for the 100 usual clients.
Without any such rule it would also compare logos with logos, and add 1.8 flags a client a week after the filter.

**It finds packs pictured like the original, not every copied look.** A reviewer altered only the applicant's pictures in the 61 claims. With
the middle of the front, the pack cut out on white, or grey it still catches 59 to 61. Redrawn in seven flat colours it catches 47, as a line drawing 41,
and flat, cropped and with stronger colours 29. These stand-ins are harsher than a designer's artwork, so they show a direction, not a rate.
A low score therefore says nothing, and must never be used to drop another alarm's flag.
The older alarms cover most of that gap: seven of their picture checks, the others were not run, catch 55 of the 61 flat copies
and 56 of the line drawings. With this alarm that makes 57 each, and 4 are missed.

**A client needs every pack design on file.** Across court orders, one order's picture of the client's pack still trips against another order's
picture of the copy for five of six brands. For the sixth it does not, because the client's two pack designs differ.

The 106 packs are few: with random sets of 60 the rate of unrelated trips went from 13% to 26%, while the catch stayed the same.

Tried and left out: colour and layout signatures (no gain, and worse on black and white or recoloured copies), a layer trained
on owners with several packs (it learns the house brand), a pack finder for the new mark. Not covered: a copied pack filed as
flat artwork has no confirmed case in any test, and a copy that is never filed cannot be found in a journal.

    python -m evals.visual_alarms.packs --out results/pack-look      # 10 seconds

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
| Tile-by-tile comparison (DINOv3, PE-Core) | finds a few more small shared symbols, none unique in the suite; overlapping squares and detail matching do this job on packs |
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
- **The same thing drawn differently is covered only in part:** for uncommon things, on goods in the same class. No open case tests
  it. The figure-name check mostly finds the same unusual wording, and rests on one word ("leaping") for PUMA against SOL.
- A client's device that was redrawn, recoloured or put in one flat colour on a busy pack is missed more often than not.
- The corpus backs a visual claim for only a few kinds of conflict: wordless pictures (19 real cases), same picture
  with unlike names (11), and packs (25, of which 21 are also caught by names). There are at most 2 real cases of the
  same object drawn differently, a client symbol in a busier logo, or another brand's logo in the artwork, and none
  of mirrored logos, 3D shapes, faces, deities, or copied emblems, layouts or lettering styles.
- The word finder reads nothing in 3% of logos, and about half of those do have words (1.5% of the week). It also reads
  letters in about half of the wordless symbols; its boxes are now ignored where the vision model reads no text.
- Neutral marks come from issue 2291, which also supplied many constructed and near-miss marks: 119 of 186 clients
  in those picture pairs have a near copy there. The reviewer removed the copies and no result changed.
- Famous brands may be known to the models from training.
- Side and category labels in the corpus were not checked by a lawyer.

## Run it again

    pip install -r evals/visual_alarms/requirements.txt
    export VISUAL_WORK=work FAILURE_CORPUS=.../failure-corpus EVAL_SUITES=.../suites
    python -m evals.visual_alarms.alarms --strictness 0.5 --out results/visual-logos     # 17 minutes and 4 GB the first time
    python -m evals.visual_alarms.curve  OTHER_THREADS_RESULTS...
    python -m evals.visual_alarms.control
    python -m evals.visual_alarms.crossval OTHER_THREADS_RESULTS...      # about 15 minutes the first time
    python -m pytest tests/test_visual_alarms.py

The vectors are saved in the project files, so no GPU is needed. Copy `eval/visual-work/work/` to `VISUAL_WORK`;
the pictures (only needed to make new vectors) are split: `cat store/img.tar.part-* | tar x -C store`.
From nothing: `prepare`, then on a GPU `describe write`, `describe embed`, `figures find`, `figures embed`,
`embed MODEL`, `embed MODEL --plain`, `embed pel --figures`, `embed pel --windows`; `details` runs on a CPU. All of these add only what is missing, so new marks are cheap;
about three hours on an A5000, about a dollar. Saved scores carry a hash of the marks, weeks, vectors and code,
so another week never gets old scores, and a mark without a vector stops the run. DINOv3 gives NaNs in float16; use float32.

`alarms` writes `pairs.csv` and `week.csv` in the corpus's shared format, and the cut-offs to `settings/cutoffs.txt`.
A pair of a kind an alarm judges, but where nothing could be compared, is written as `na` with the reason. On the open part
that is 239 logo pairs for "picture idea in words". `week.csv` also holds the 24 client marks from corrected records;
every load figure here leaves them out.
