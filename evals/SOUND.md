# A finer sound score: what it adds

An experiment. No alarm, cut-off or filter uses it.

The idea: turn each name into phonemes, with Indian pronunciation, score the distance, weigh the opening syllable more, let the present
sound alarms nominate and let the finer score decide. `phonemes.py` does this. A name is read by Indian spelling rules, by an English voice (espeak) and from
the CMU dictionary; Indian scripts by their own rules. The closest two readings count. `confirmed(trip)` is the second look.

**Result: it is safe only when gentle, and then it saves about 0.4 of 32 flags a client a week. We would not add it for that.**

## There is little for it to win

After the flag filter (c04f045), journal 2292, 100 clients: 3,195 flags. Take all nine sound alarms away and 2,986 remain. So a perfect sound judge could save
at most 2.1 flags a client a week, 6.5%. The sound alarms are also the only thing that catches 6 of the 741 open real conflicts (4 disputes: GUARANÁ JESUS / GZUS,
SEMEQ / CELMEC, SKAVA / ESCAVA, CAS / KAHZ) and 2 of the 2,864 outside ones, so they have to stay.

## The second look, by score and strictness

Cut-offs come from the tuning part of `cmad` and `ttab`, without any name of the open corpus: "2%" is where 2% of the conflicts the sound alarms catch there fall
away. Names of three letters or fewer are left alone. Lost = no alarm is left. "Sound-only" conflicts trip a sound alarm and no other name alarm; the alarms
that need saved vectors, the filing alarms and the logo alarms did not run there, so a few of them may be caught elsewhere.

| Score | Cut | Flags saved, of 3,195 | Open real lost, of 726 caught | Outside lost, of 2,864 | Sound-only lost: tuning, of 24 | Fresh, of 23 |
|---|---|---|---|---|---|---|
| Phonemes | 1% | 33 | 0 | 0 | 1 | 0 |
| **Phonemes** | **2%** | **41** | **0** | **0** | **1** | **0** |
| Phonemes | 5% | 64 | 0 | 0 | 1 | 2 |
| Phonemes, opening syllable x2 | 1% | 28 | 0 | 0 | 1 | 0 |
| Phonemes, opening syllable x2 | 2% | 40 | 0 | 0 | 1 | 1 |
| Phonemes, opening syllable x2 | 5% | 62 | 0 | 0 | 2 | 1 |
| Drug-name recipe (phonemes, BI-SIM, prefix, edit distance) | 1% | 52 | 3 | 0 | 2 | 1 |
| Drug-name recipe | 2% | 66 | 4 | 0 | 4 | 6 |
| Phonemes, BI-SIM and letters | 2% | 71 | 3 | 0 | 4 | 4 |
| Letters only | 2% | 74 | 3 | 0 | 6 | 5 |

- "Fresh" is 3,000 conflicts from the other part of the same suites, never used for tuning. The two lost at 5% are USPAY / YUZPAY and MOLECADUO / MOLEKITA.
- `CUT` holds the 2% row, rounded.
- These savings leave Indian-script names alone. A second look at those adds 0 to 3 flags at the cuts shown (42 in all for `confirmed`).
- At the 5% cut with Indian scripts included, 68 flags go. 54 of them had been read before; none was judged a claim.
- The 2,864 outside conflicts hardly test this: only 2 depend on sound. The evidence on lost conflicts rests on 6 open, 24 tuning and 23 fresh cases.

## Opening syllables

No gain. At equal strictness, weighing the first syllable 2 times saved as many flags or slightly fewer. On 918 sound flags whose likeness had been judged one by one, it was no
better at telling real likeness from none (mean AUC 0.79, against 0.80 without; 3 times: 0.78).

## Why the drug-name recipe looks better and is not

On the judged flags, mixing sound with letters does best (mean AUC 0.89, against 0.80 for phonemes and 0.85 for letters). But conflicts that share letters are caught by the spelling
alarms anyway. What only the sound alarms catch are names spelt differently, like JESUS / GZUS, and those are what a letter score throws out.

## Deciding by the finer score instead

Nominating with much looser cut-offs and letting a score decide, at the load the sound alarms have today: the phoneme, BI-SIM and letters mix catches 2,491 of the 3,000 fresh
conflicts, against 2,476 for today's sound alarms. That counts sound alarms alone; most of the 15 may be caught by other alarms already. Phonemes alone cannot get down to
today's load, because common words that sound identical all score 1.

It also finds none of the 15 open real conflicts that everything misses: they do not sound alike (EXIDE / AMARA RAJA, GOOD DAY / MOM'S MAGIC).

## Limits

The judged labels are Claude's, not a lawyer's. The tuning and fresh conflicts are Brazilian and American, so Indian pronunciation is tested only on the open corpus and on Indian-script
pairs. The pronunciation rules and swap costs were written by hand and not fitted. Scripts are in the project files under `name-matching/sound-experiment`.
