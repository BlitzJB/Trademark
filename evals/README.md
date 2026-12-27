# Matching evaluation harness

Measures how many known trademark conflicts a matcher finds, and how much it
leaves a person to read. Any matcher can be plugged in. The baselines here are
deliberately simple; they are the numbers to beat.

    pip install -r evals/requirements.txt        # bsdtar is also needed, from libarchive-tools
    python -m evals.build_suites cmad  data/cmad data/suites     # downloads 263 MB
    python -m evals.build_suites ttab  data/ttab data/suites
    python -m evals.build_suites india CORPUS/2291 data/suites   # a folder of journal PDFs
    python -m evals.build_suites india CORPUS/2292 data/suites
    python -m evals.run data/suites out --week india-2291 india-2292 --existing
    python -m pytest tests/test_evals.py

`--no-images` skips the logo baselines, which embed every image once (about ten
minutes on four cores) and cache the result.

## What it measures

- **Recall in the top k**: each client mark is searched against every
  application, and a known conflict counts if it is in that mark's first k.
- **Recall and load at a threshold**: the threshold is picked on the dev split to
  reach 90, 95 or 99% recall, then applied to the test split. Load is the share
  of all client-application pairs still to be read.
- **Real-week load**: the same thresholds applied to two real India journal issues.

Ties share their places at random, a pair a matcher cannot score counts as
missed, and marks linked by a conflict or by a shared name never straddle the
dev and test splits.

## The test sets

| Suite | What a label means | Watch out for |
|---|---|---|
| `cmad` | Brazil's trademark office refused the application and cited the registered mark (Aug-Oct 2023). Names and logos. CC BY 4.0. | Portuguese and Brazilian practice. Four in five published logos are cut off and left out, so only 1,708 conflicts have both logos. Only conflicts an examiner cited are known, so unlisted pairs are not proven safe. |
| `ttab` | The US appeal board did (1) or did not (0) find a likelihood of confusion. Names only. CC0. | Only disputed cases, so the 0s are unusually hard. The result also turns on goods and evidence, not only the names. |
| `india-*` | No labels. Real journal issues. | Shows load, never recall. |
| `synthetic` | Made-up changes to India journal marks, from the pair generator. Read per category with `--probe`. | Shows blind spots, not accuracy. |

Not covered yet: logos that conflict on artwork alone (the CMAD conflicts are mostly about words) and Indian
dispute decisions.

## Adding a matcher

Give it a `name` and `scores(clients, applications)`, which takes two lists of
`Mark` (`text`, `image_path`, `classes`, `goods`) and returns a clients x
applications array: higher is more alike, NaN where it cannot tell. Wrap an index
with `fit` and `search` in `SearchAdapter`. Then add it to the list in `run.main`.

A new test set is a folder with `marks.jsonl`, `pairs.jsonl` and images; see
`suite.py`.

## More name matchers

`name_matchers.py` holds one matcher per idea (spelling, sound, meaning, lettering, shared
words), and `learned_matcher.py` two that are trained on known conflicts. They follow the
interface above but are not in `run.main` yet. `embed_names.py` makes the vectors that the
meaning matchers read. The matcher for Indian languages needs `indic_matching` on the path.

## Name alarms

`alarms.py` holds separate alarms, one per kind of resemblance: spelling, sound, lookalike letters,
main word, initials and numbers, Indian scripts and meaning. `run_alarms.py` runs them, with the two
trained matchers as a safety net, on the failure corpus and on a real journal week. Each alarm has
its own cut-off, set by a budget of false trips on past journal names, and one trip is enough to
send a pair on. Its header explains the cut-offs and the files it needs.
A run also writes which marks it could not judge, and ends with an error if a picture was never read.
The cut-offs that ship, and the past journal names they were set on, are in `alarm_data/`.
`indian_words.txt` is a hand-made list that no speaker of the languages has checked.
