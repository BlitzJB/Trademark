# Tricky pairs

Generates lookalike names and logos from real India journal marks and hides them
among a week of real applications, to show which kinds of conflict a matcher misses.

    pip install pillow numpy
    python -m tricky_pairs.build CLIENTS_DIR POOL_DIR OUT_DIR

`CLIENTS_DIR` and `POOL_DIR` each hold a `marks.jsonl` and `images/` in the format
below. The same inputs, seed and Pillow version give the same set.

## Output

`marks.jsonl`, one mark per line: `id`, `text`, `image`, `classes`, `goods`, `source`
(`india-journal` or `synthetic`) and `source_ref` (application number, or the seed's id).

`pairs.jsonl`, one pair per line: `client_id`, `application_id`, `label` (1 conflict,
0 not), `category`, `difficulty` (1 easy to 3 hard), `synthetic` and `transform`.

Marks named as `client_id` are the clients. Every other mark is an application to search.

## Categories

- `name/*`: rule-based changes to a word mark. `name/script` and `name/meaning` are
  written by hand in `data/handwritten_names.tsv`, because rules do them badly. They
  cover Indian scripts and translations such as RED ARMY and LAL SENA.
- `cross/*`: the client has a word mark, and the application is a picture of the name
  with no text. Most journal applications have no text.
- `logo/*`: changes to a client's logo.
- `negative/*`: pairs that share only a generic word or a colour.

## What the numbers mean

Read recall per category, never as one total, and apart from real dispute data. The
mix of categories is chosen, not measured, so a total says nothing about real use.

The labels are assumptions: no examiner or court ruled on these pairs. Applications
that are not in a pair are unlabelled, and some may really conflict with a client.
Classes and goods are copied from the client, so they do not test goods matching.
The handwritten translations have not been checked by a native speaker of each language.
