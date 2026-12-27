# What the filings behind the missed conflicts say

34 of the 741 real conflicts in the open corpus tripped no alarm. We read the filing or decision behind each one, wrote down the
reason it gives, and worked back to the alarm that should have tripped. The full list, with quotes and links, is
`missed-conflicts-by-filing.xlsx` in the project files (`eval/filing-reasons/`).

## Reasons, and the alarm each one points to

| What the filing says | Cases | Why no alarm tripped | Change |
|---|---|---|---|
| The pack, bottle or logo was copied; the names differ | 0751 1036 1448 1794† 1894† 1969 1995† 2105 2252 | our record had names only, or the wrong client mark | put the disputed picture or mark in the record; no alarm changed |
| The application matches another mark the client owns (KIND, a Chinese name) or was typed wrongly | 1815 2151 2211 2373 | wrong mark in our record | correct the record; `sound: Chinese` for REMY MARTIN |
| One name translates the other | 0767 0815 1299 1571* 1855 2199 2346* 2416* | no dictionary | `meaning: dictionary` |
| The same pattern of ideas ("a color followed by a term for a bovine") | 0165 | meaning alarms look for the same idea | `meaning: same pattern` |
| A short code joined to a word | 1400* | codes were only looked for standing alone | `short code: joined` |
| One letter or sound apart, on the same goods | 0145* 0595* 0999* 1836 2114* | one cut-off whatever the goods | looser cut-off for the same class only, or when a class is unknown (`same_goods.py`) |
| The logos share a drawing | 0449* 0631* 1871* | no picture, or a drawing inside a shape | the picture; name every figure in the logo; the office's picture codes |
| The label shows what the client's name names (Hanuman) | 0612 | no such alarm | `logo: name, pictured`; the picture is still missing |
| Other companies' logos appear in the application's picture | 0349* 2331* | too small or cut off in the archive | still open |

`*` The office gives the legal ground and the marks it cites, but no explanation (1571: the decision is not online). The link in the
table is then our reading, not the office's.

`†` The pictures are later product photos from a 2015 JETRO report, not from the filing. They illustrate the dispute, so these cases
are not counted as caught on corrected records.

No case was found to be without merit, so nothing is exempted.

## Running it

Needs `nltk`, `pypinyin` and the WordNet data (`python -m nltk.downloader wordnet`).

    python -m evals.build_dictionary foreign-words.tsv              # once; a ready copy is in eval/filing-reasons/
    python -m evals.filing_alarms --dictionary foreign-words.tsv --models DIR --calibrate --budgets 1,0.2 1,0.5 1,12
    python -m evals.filing_alarms --dictionary foreign-words.tsv --models DIR --corpus DIR --week SUITE --out OUT --budgets 1,0.2 1,0.5 1,12
    python -m evals.run_alarms ... --calibrate --budgets 8,8 --weak-signs 100       # then the same without --calibrate: the loose run
    python -m evals.same_goods LOOSE_RUN OUT --corpus DIR --week SUITE --classes FILE...
    python -m evals.filing_picture_alarms --out OUT                 # needs the vectors of evals.visual_alarms

Settings used: dictionary at 0.2 false trips a week everywhere and 12 on the same goods; the other new name alarms at 0.5; the
other same-goods alarms at 8, and `weak signs together` at 100; the pictured name at strictness 0.5. Use a DIR of its own for the filing alarms.

`meaning: dictionary` has a quieter replacement, not switched on: see [TRANSLATIONS.md](TRANSLATIONS.md).

## Results on the open cases

| Step | Caught, first records | Caught, corrected records | Trips per famous brand a week |
|---|---|---|---|
| First full run, before the filings were read | 707 (95.4%) | 720 (97.2%), counted more loosely | 28.7 |
| With the name and logo alarms' review fixes | 711 (96.0%) | 719 (97.0%) | 35.4 |
| + client name pictured in the logo | 711 (96.0%) | 719 (97.0%) | 36.9 |
| + translation dictionary | 715 (96.5%) | 723 (97.6%) | 37.6 |
| + same pattern of ideas, short code joined to a word, Chinese names read aloud | 716 (96.6%) | 725 (97.8%) | 37.7 |
| + looser translation cut-off, same or unknown goods only | 720 (97.2%) | 729 (98.4%) | 39.7 |
| + looser shared-word cut-offs, same or unknown goods only | 724 (97.7%) | 733 (98.9%) | 41.3 |
| + looser small-letter lookalikes, same or unknown goods only | 725 (97.8%) | 733 (98.9%) | 42.1 |
| + looser trained name model, same or unknown goods only | 726 (98.0%) | 733 (98.9%) | 43.2 |
| + `weak signs together`, same or unknown goods only | 726 (98.0%) | 733 (98.9%) | 48.4 |

All out of 741. Constructed conflicts stay at 381 of 381. Harmless near misses that trip go from 110 to 146 of 253.

`weak signs together` is a name alarm (evals/run_alarms.py --weak-signs) that adds up what the others saw below their cut-offs. It catches
no case here. It is in because both usable misses among 1,400 fresh foreign conflicts tripped it, and a borderline claim must not be
missed. It costs 5.3 trips a week, so it is the first alarm to drop if the load is too high.

**Corrected records** leave out catches we can't stand behind: 1794 and 1894 (photos from a later report), 0449 (a cut picture edge) and
2331 (IFOOD tripped on an unrelated name). Counting them gives 737. An earlier version of this page
reported 738 while counting such catches and using a hand-written list of same-goods pairs; both are gone.

**Missed or not proven, 8 cases:** 0349 SONY, 0612 HANUMAN, 1871 BEAUTY CRUSH, 0449 SICOOB, 2331 IFOOD, 1794 COLGATE / ANCHOR,
1995 COLGATE / AJANTA and 1894 GORBATSCHOW. All need a real picture from the filing.

**Load** depends on the client's goods being recorded. Before ten of the 100 brands had classes, those ten averaged 229 trips a week,
because an unknown class counts as the same goods; with classes they average 59 now, and all 100 average 48 (median 43). Record classes
when a client joins. Typical clients trip less: 300 applicants picked at random from an earlier journal, with their own classes,
average 30 trips (median 27, one in ten above 50) on typed names alone.
With the 24 client marks from the corrected records added, the 100 brands average 49.3. The 16 clients those marks belong to get 70 each
for them alone.

Claims cleared by a court (not counted above):

- 0395 GARNIER / PALETTE and 1339 KUBER / CHAKOR are claims about pack colours. The names have nothing in common, the source prints no
  pack from the filing, and both courts found the packs different. Only pictures of both packs could show whether an alarm trips.
  0395 now trips `weak signs together` on the names, which says nothing about the packs.
- 2460 AROKYA / PATANJALI AAROGYA is the same word respelt, on dairy and on biscuits. It tripped nothing until the name alarms gave
  `Indian scripts` 0.5 false trips a week instead of 0.2, which costs 0.7 trips a client. It trips now.

`logo: name, pictured` closes no open miss, because the label in HANUMAN (0612) is not available, but it is the alarm for that claim. It
also compares the name with what a vision model called each figure in the logo. That trips 14 more real conflicts, all caught by other
alarms too, and no harmless pair, for 0.6 more trips a week. In the logo thread's test on journal logos that check found 120 of 166
that show the thing named.

Outside check, translation pairs written by the review thread and used only for measuring: at the same-goods cut-off the dictionary now
finds 17 of 18 pairs between two Indian languages (13 at first), 50 of 63 from an Indian or other word in Latin letters to English (49),
14 of 19 from an Indian script to English (11) and 11 of 12 the other way (7). Giving full weight to two Indian words with one meaning
cost 20 more trips and found nothing more, so the 20% cut stays.

The dictionary is stricter since review round 3. A match on one piece of a longer word (the GATE in COLGATE) keeps 60% of its score, and
each further meaning in a word's entry loses 6%. So only close matches need the looser cut-off, which went from 25 to 12. That took 3.7 trips a
week off and lost one catch, 1995 COLGATE / AJANTA, which was an accident: the dispute is about the pack. Both rates were chosen on
these cases and on the outside pairs above, so those figures are no longer an untouched check.

Limits:

- These cases chose the alarms and cut-offs, so the figures flatter them. The review thread expects about 96% on unseen cases. The
  held-out cases were not used.
- The dictionary's same-goods cut-off (12) was chosen to keep 0767, 2346 and 2416, with margins of 7% to 11%.
- Corrected records can only help the misses. As a check, 30 caught cases picked at random were traced the same way: 2 had a wrong
  mark and are still caught, 1 could not be read, 27 needed nothing (in one of them the injunction was later set aside).
- Most corrections change only what the filing shows. 1794, 1894 and 1995 do not, as marked above.
- Three translations and most Brazilian links rest on our reading, as marked above.
- Goods classes come from `classes/` in the corpus, filled in without sight of the results.
- 0449 and 1871 use pictures the public archive cut to their left third. Indian journals print no picture codes, so the code
  check needs codes given to pictures by a model before it can run there.
- Wiktionary text is CC BY-SA 4.0: credit it wherever foreign-words.tsv ships.
