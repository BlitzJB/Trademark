# Reading names out of logos

About 60% of recent India journal applications are pictures with no typed name.
This reads the name from the picture so the name matchers can use it. It runs
on a CPU and sends nothing outside.

    pip install -r logo_reading/requirements.txt
    python -m logo_reading.get_models models/logo-reading
    python -m logo_reading.evaluate checked_logos.csv SUITES models/logo-reading out.jsonl

`LogoReader(models).read(path)` returns a status (`text`, `no_text` or `failed`)
and every plausible reading, best guess first. A matcher should score each
reading and keep the highest. A `failed` logo has not been read: never treat it
as one without a name.

## How it reads

- At several sizes, because one pass misses words that fill the frame.
- Badges are straightened first, so text around the edge becomes a line.
- A capital-letter line is cut where the letters change size. The OCBERG logo
  from CS(COMM) 699/2021 also gives OCB.
- Letters that pass for others are swapped as an extra reading. The WQVV logo
  from CS(COMM) 883/2023 also gives WOW. Both rules were written with these two
  logos in view, so they show the idea works, not how often it does.

## Results

336 logos from journals 2291 and 2292, labelled by Claude from the pictures and
not yet checked by a person. "Exact" means a reading contains the whole name,
ignoring case, spaces and punctuation.

English-letter names, on the 188 of 200 random logos that have one:

| Reader | Exact |
|---|---:|
| Tesseract | 52% |
| EasyOCR | 61% |
| PP-OCRv6, one pass | 83% |
| This reader | 93% |

On 100 further logos, not used while building it: 93% of 95 names.

Indian-script names, on 43 logos: IndicOCR 74%, EasyOCR 28%, Tesseract 9%.
This reader does not read Indian scripts yet. IndicOCR (Bodhan AI, tested as a
community conversion) is the candidate; its licence allows commercial use but
restricts offering the model itself to others, so check it before shipping.

General vision models have not been scored.

## What it still gets wrong (20 of 283 names)

| Kind | Misses | Example |
|---|---:|---|
| A drawing stands in for a letter | 7 | Tinge, Studio Touch |
| Text curves around a badge | 4 | Bengal Assam Railway |
| Handwritten or brush lettering | 4 | Krishna |
| Unusual letter shapes | 3 | IFG |
| Word fills the frame | 1 | Inplass |
| Faint or low contrast | 1 | 100x Life |
