# What the filings behind the missed conflicts say

34 of the 741 real conflicts in the open corpus tripped no alarm. We read the filing or decision behind each one, wrote down the
reason it gives, and worked back to the alarm that should have tripped. The full list, with quotes and links, is
`missed-conflicts-by-filing.xlsx` in the project files (`eval/filing-reasons/`).

## Reasons, and the alarm each one points to

| What the filing says | Cases | Why no alarm tripped | Change |
|---|---|---|---|
| The pack, bottle or logo was copied; the names differ | 0751 1036 1448 1794 1894 1969 1995 2105 2252 | our record had names only, or the wrong client mark | put the disputed picture or mark in the record; no alarm changed |
| The application matches another mark the client owns (KIND, a Chinese name) or was typed wrongly | 1815 2151 2211 2373 | wrong mark in our record | correct the record; `sound: Chinese` for REMY MARTIN |
| One name translates the other | 0767 0815 1299 1571* 1855 2199 2346* 2416* | no dictionary | `meaning: dictionary` |
| The same pattern of ideas ("a color followed by a term for a bovine") | 0165 | meaning alarms look for the same idea | `meaning: same pattern` |
| A short code joined to a word | 1400* | codes were only looked for standing alone | `short code: joined` |
| One letter or sound apart, on the same goods | 0145* 0595* 0999* 1836 2114* | one cut-off whatever the goods | looser cut-off for the same class only (`same_goods.py`) |
| The logos share a drawing | 0449* 0631* 1871* | no picture, or a drawing inside a shape | the picture; look inside shapes; the office's picture codes |
| The label shows what the client's name names (Hanuman) | 0612 | no such alarm | `logo: name, pictured`; the picture is still missing |
| Other companies' logos appear in the application's picture | 0349* 2331* | too small or cut off in the archive | still open |

`*` The office gives the legal ground and the marks it cites, but no explanation (1571: the decision is not online). The link in the
table is then our reading, not the office's.

No case was found to be without merit, so nothing is exempted.

## Running it

    python -m evals.build_dictionary foreign-words.tsv              # once; a ready copy is in eval/filing-reasons/
    python -m evals.filing_alarms --dictionary foreign-words.tsv --models DIR --calibrate --budgets 1,0.2 1,0.5 1,20
    python -m evals.filing_alarms --dictionary foreign-words.tsv --models DIR --corpus DIR --week SUITE --out OUT --budgets 1,0.2 1,0.5 1,20
    python -m evals.run_alarms ... --calibrate --budgets 20,8       # then the same without --calibrate: the loose run
    python -m evals.same_goods LOOSE_RUN OUT --corpus DIR --week SUITE --classes evals/watch_brand_classes.json --known evals/known_same_goods.json
    python -m evals.filing_picture_alarms --out OUT                 # needs the vectors of evals.visual_alarms

Settings used: dictionary at 0.2 false trips a week everywhere and 20 on the same goods; the other new name alarms at 0.5; the
shared-word alarms at 8 on the same goods; the pictured name at strictness 0.5. Use a DIR of its own for the filing alarms.

## Results on the open cases

| Step | Caught, first records | Caught, corrected records | Trips per client a week |
|---|---|---|---|
| First full run, before the filings were read | 707 (95.4%) | 720 (97.2%) | 28.7 |
| With the name thread's round 1 fixes | 710 (95.8%) | 722 (97.4%) | 29.1 |
| + translation dictionary | 715 (96.5%) | 727 (98.1%) | 29.8 |
| + same pattern of ideas | 715 (96.5%) | 727 (98.1%) | 29.8 |
| + short code joined to a word | 716 (96.6%) | 728 (98.2%) | 29.9 |
| + Chinese names read aloud | 716 (96.6%) | 729 (98.4%) | 29.9 |
| + client name pictured in the logo | 716 (96.6%) | 729 (98.4%) | 30.9 |
| + looser translation cut-off, same goods only | 719 (97.0%) | 733 (98.9%) | 34.6 |
| + looser shared-word cut-offs, same goods only | 723 (97.6%) | 737 (99.5%) | 36.3 |

All out of 741. Constructed conflicts stay at 381 of 381. Harmless near misses that trip go from 106 to 108 of 253.

Four are left. 0349, 0612 and 2331 need a picture we could not get, and stay misses. 0631 (PUMA) works with the inside-a-shape look,
which is not in the joint run. 1871 is caught only just (1.005), and through VENUS and BEAUTY, not the lips both logos show.

Outside check, 219 name pairs written by the review thread: the dictionary alone catches 28 of 52 translations at its normal cut-off
and 42 at the same-goods one (23 and 35 before Indian scripts, nasal vowels and C for CH were handled, which was after seeing the misses).

Limits:

- These cases chose the alarms and cut-offs, so the figures flatter them. The held-out cases were not used.
- Corrected records can only help the misses. As a check, 30 caught cases picked at random were traced the same way: 2 had a wrong
  mark and are still caught, 1 could not be read, 27 needed nothing (in one of them the injunction was later set aside).
- The watched brands have no recorded goods. `watch_brand_classes.json` holds Nice classes assigned from general knowledge.
- Three translations and most Brazilian links rest on our reading, as marked above.
- Pictures cut from one report can resemble each other. Across different cases, 10 of 217 such pairs tripped, all by a small
  margin. COLGATE / ANCHOR (1794) tripped by little more than that, so treat it as the weakest catch.
- 0449 and 1871 use pictures the public archive cut to their left third. Indian journals print no picture codes, so the code
  check needs codes given to pictures by a model before it can run there.
- `inside a shape` was tested on one logo: the cut-out cat is closer to the Puma drawing than any of the 3,311 logos in the week.
  Its weekly load is not measured; that needs a GPU run. It is fragile: the logo thread found that the same logo scaled from 220 to 256
  pixels loses the cat.
- Corrected pictures were run through one of the four picture models (PE-Core L).
- Wiktionary text is CC BY-SA 4.0: credit it wherever foreign-words.tsv ships.
