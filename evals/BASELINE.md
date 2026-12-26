# Baseline results

Written by `python -m evals.run`. See README.md for what each number means.

## cmad

12,769 known conflicts between 11,610 client marks and 6,984 applications (test split).

Share of known conflicts in each client mark's top k applications:

| Matcher | top 1 | top 5 | top 10 | top 20 | top 50 | top 100 | top 200 | top 500 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| exact name | 4.2% | 5.0% | 5.3% | 5.4% | 5.8% | 6.5% | 7.9% | 11.9% |
| edit distance | 23.8% | 39.7% | 46.0% | 52.5% | 61.1% | 67.8% | 74.3% | 82.3% |
| jaro-winkler | 29.4% | 49.0% | 53.8% | 57.8% | 63.7% | 68.6% | 73.6% | 80.2% |
| best substring | 15.4% | 44.4% | 53.7% | 61.9% | 71.6% | 78.2% | 84.8% | 91.6% |
| shared words | 33.3% | 54.4% | 61.6% | 67.6% | 74.9% | 80.0% | 84.2% | 89.2% |
| trigram tf-idf | 39.4% | 66.6% | 76.9% | 84.2% | 91.8% | 94.8% | 96.1% | 96.8% |
| sounds alike | 14.5% | 25.6% | 31.0% | 36.4% | 45.7% | 53.3% | 61.1% | 73.2% |
| any name method | 33.5% | 61.4% | 71.4% | 79.7% | 89.7% | 94.0% | 96.4% | 98.3% |
| perceptual hash | 0.0% | 0.1% | 0.1% | 0.3% | 0.6% | 1.0% | 2.0% | 4.6% |
| CLIP ViT-B/32 | 4.7% | 7.0% | 7.5% | 7.8% | 8.4% | 8.6% | 8.9% | 9.1% |
| any name method or CLIP | 33.6% | 61.7% | 71.8% | 80.3% | 90.1% | 94.2% | 96.5% | 98.4% |

The same, counting only conflicts the matcher can score (both marks have a usable logo). The pool is smaller here too, so do not compare with the table above:

| Matcher | conflicts | pool | top 1 | top 5 | top 10 | top 20 | top 50 | top 100 | top 200 | top 500 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| perceptual hash | 1,188 | 1,083 | 0.3% | 1.0% | 1.6% | 2.8% | 5.9% | 10.3% | 21.2% | 49.0% |
| CLIP ViT-B/32 | 1,188 | 1,083 | 50.2% | 75.1% | 80.5% | 84.2% | 89.8% | 92.6% | 95.6% | 97.9% |

Threshold set on the dev split to find 90%, 95% or 99% of conflicts. Each cell is recall on test / share of all pairs left to read:

| Matcher | aim 90% | aim 95% | aim 99% |
|---|---:|---:|---:|
| exact name | 100.0% / 100.00% | 100.0% / 100.00% | 100.0% / 100.00% |
| edit distance | 90.3% / 24.21% | 95.0% / 45.29% | 99.2% / 79.63% |
| jaro-winkler | 89.6% / 26.05% | 95.1% / 54.57% | 99.1% / 90.12% |
| best substring | 91.4% / 9.23% | 95.4% / 22.58% | 99.2% / 54.76% |
| shared words | 90.9% / 12.33% | 95.4% / 30.02% | 99.0% / 69.24% |
| trigram tf-idf | 92.2% / 0.62% | 96.0% / 2.45% | 100.0% / 100.00% |
| sounds alike | 91.7% / 35.69% | 95.4% / 49.57% | 99.4% / 81.25% |
| any name method | 90.6% / 0.90% | 96.2% / 2.78% | 99.3% / 19.14% |
| perceptual hash | not reachable | not reachable | not reachable |
| CLIP ViT-B/32 | not reachable | not reachable | not reachable |
| any name method or CLIP | 90.4% / 0.87% | 96.2% / 2.70% | 99.4% / 19.19% |

The app's current name scorer at its cut-off of 40: 68.3% / 0.37%.

Recall in the top 100, by kind of conflict:

| Matcher | logo vs logo (7,342) | logo vs word (1,772) | word vs logo (2,620) | word vs word (1,035) | class unknown (792) | different class (1,871) | same class (10,106) |
|---|---:|---:|---:|---:|---:|---:|---:|
| exact name | 5.6% | 7.3% | 7.1% | 9.8% | 8.8% | 10.3% | 5.6% |
| edit distance | 63.9% | 71.2% | 71.3% | 81.1% | 70.7% | 75.1% | 66.3% |
| jaro-winkler | 65.2% | 70.7% | 72.6% | 78.8% | 72.8% | 78.3% | 66.5% |
| best substring | 74.2% | 82.1% | 82.6% | 88.8% | 83.7% | 86.9% | 76.1% |
| shared words | 77.4% | 82.5% | 81.7% | 89.7% | 84.5% | 85.2% | 78.7% |
| trigram tf-idf | 94.5% | 94.6% | 95.5% | 95.2% | 95.6% | 95.1% | 94.7% |
| sounds alike | 49.5% | 59.1% | 53.4% | 70.3% | 55.0% | 63.5% | 51.3% |
| any name method | 93.1% | 94.6% | 95.0% | 97.0% | 96.1% | 95.2% | 93.6% |
| perceptual hash | 1.7% | 0.0% | 0.0% | 0.0% | 0.8% | 0.5% | 1.1% |
| CLIP ViT-B/32 | 15.0% | 0.0% | 0.0% | 0.0% | 5.1% | 6.3% | 9.3% |
| any name method or CLIP | 93.5% | 94.5% | 95.0% | 97.0% | 96.1% | 95.2% | 93.9% |

## ttab

3,393 known conflicts between 3,989 client marks and 3,989 applications (test split).

Share of known conflicts in each client mark's top k applications:

| Matcher | top 1 | top 5 | top 10 | top 20 | top 50 | top 100 | top 200 | top 500 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| exact name | 17.0% | 18.0% | 18.1% | 18.3% | 18.9% | 19.9% | 22.0% | 28.2% |
| edit distance | 51.2% | 67.9% | 72.5% | 76.9% | 81.8% | 84.5% | 87.0% | 90.4% |
| jaro-winkler | 52.1% | 68.3% | 72.3% | 75.6% | 79.1% | 81.3% | 83.3% | 86.5% |
| best substring | 19.2% | 63.5% | 75.6% | 82.1% | 87.8% | 90.7% | 92.5% | 94.0% |
| shared words | 52.1% | 75.3% | 80.2% | 83.4% | 86.6% | 88.6% | 90.2% | 92.3% |
| trigram tf-idf | 64.4% | 85.9% | 89.5% | 91.4% | 92.4% | 92.9% | 93.1% | 93.8% |
| sounds alike | 36.7% | 51.5% | 56.9% | 62.2% | 70.3% | 75.7% | 80.5% | 86.3% |
| any name method | 60.3% | 84.4% | 89.5% | 91.7% | 93.3% | 93.9% | 94.4% | 94.9% |

Threshold set on the dev split to find 90%, 95% or 99% of conflicts. Each cell is recall on test / share of all pairs left to read:

| Matcher | aim 90% | aim 95% | aim 99% |
|---|---:|---:|---:|
| exact name | 100.0% / 100.00% | 100.0% / 100.00% | 100.0% / 100.00% |
| edit distance | 87.6% / 7.58% | 93.1% / 35.13% | 98.4% / 82.20% |
| jaro-winkler | 88.9% / 21.88% | 94.6% / 58.40% | 100.0% / 100.00% |
| best substring | 89.6% / 2.91% | 92.9% / 7.03% | 98.8% / 86.99% |
| shared words | 88.7% / 3.06% | 92.8% / 19.17% | 98.3% / 81.82% |
| trigram tf-idf | 88.5% / 0.19% | 93.2% / 5.39% | 100.0% / 100.00% |
| sounds alike | 87.0% / 17.94% | 93.8% / 44.34% | 99.5% / 99.50% |
| any name method | 88.9% / 0.28% | 93.0% / 1.08% | 98.5% / 77.94% |

The app's current name scorer at its cut-off of 40: 77.0% / 0.63%.

Recall in the top 100, by kind of conflict:

| Matcher | appeal (2,607) | cancellation (131) | opposition (655) | class unknown (2,724) | different class (164) | same class (505) |
|---|---:|---:|---:|---:|---:|---:|
| exact name | 19.9% | 30.0% | 18.0% | 20.1% | 33.4% | 14.7% |
| edit distance | 84.7% | 88.7% | 82.9% | 84.8% | 86.6% | 82.6% |
| jaro-winkler | 81.8% | 84.0% | 78.7% | 81.7% | 84.8% | 77.8% |
| best substring | 91.1% | 90.6% | 88.9% | 91.0% | 90.6% | 88.7% |
| shared words | 88.9% | 89.3% | 87.3% | 89.0% | 87.8% | 87.0% |
| trigram tf-idf | 92.8% | 93.1% | 92.9% | 93.0% | 91.5% | 92.7% |
| sounds alike | 76.2% | 81.8% | 72.3% | 75.9% | 78.3% | 73.4% |
| any name method | 93.7% | 93.9% | 94.7% | 94.2% | 92.3% | 93.0% |

Telling 3,393 conflicts from 596 disputed pairs found not to conflict (AUC 0.5 is guessing), and at the aim-95% threshold:

| Matcher | AUC | recall | non-conflicts flagged | precision |
|---|---:|---:|---:|---:|
| exact name | 0.506 | 100.0% | 100.0% | 85.1% |
| edit distance | 0.536 | 93.1% | 92.4% | 85.1% |
| jaro-winkler | 0.538 | 94.6% | 95.1% | 85.0% |
| best substring | 0.537 | 92.9% | 92.3% | 85.1% |
| shared words | 0.537 | 92.8% | 92.4% | 85.1% |
| trigram tf-idf | 0.548 | 93.2% | 92.6% | 85.1% |
| sounds alike | 0.526 | 93.8% | 93.6% | 85.1% |
| any name method | 0.548 | 93.0% | 91.1% | 85.3% |

## synthetic (made-up pairs)

Recall in the top 10, by kind of change. For finding blind spots, not for overall accuracy.

| Kind | pairs | exact name | edit distance | jaro-winkler | best substring | shared words | trigram tf-idf | sounds alike | any name method | perceptual hash | CLIP ViT-B/32 | any name method or CLIP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| cross/same-name-in-logo | 150 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% |
| cross/similar-name-in-logo | 150 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% |
| logo/combined | 150 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 2% | 92% | 92% |
| logo/crop | 150 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 3% | 91% | 91% |
| logo/frame | 150 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 12% | 99% | 98% |
| logo/large-rotation | 150 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 57% | 57% |
| logo/mirror | 150 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 74% | 74% |
| logo/one-colour | 150 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 100% | 100% | 100% |
| logo/other-name | 150 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 3% | 89% | 89% |
| logo/outline | 150 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 49% | 99% | 99% |
| logo/poor-scan | 150 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 100% | 88% | 88% |
| logo/recolour | 150 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 100% | 100% | 100% |
| logo/reversed-out | 150 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 100% | 100% |
| logo/small-rotation | 150 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 15% | 100% | 100% |
| logo/stretch | 150 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 100% | 99% | 99% |
| logo/warp | 150 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 95% | 100% | 100% |
| name/combined | 150 | 0% | 89% | 87% | 96% | 76% | 95% | 86% | 96% | 0% | 0% | 96% |
| name/extra-word | 150 | 0% | 97% | 93% | 100% | 100% | 100% | 79% | 100% | 0% | 0% | 100% |
| name/indic-spelling | 101 | 0% | 99% | 99% | 97% | 99% | 95% | 95% | 99% | 0% | 0% | 99% |
| name/meaning | 48 | 0% | 38% | 29% | 37% | 42% | 56% | 30% | 44% | 0% | 0% | 44% |
| name/misspelling | 150 | 0% | 100% | 100% | 98% | 100% | 99% | 99% | 100% | 0% | 0% | 100% |
| name/near-sound | 150 | 0% | 100% | 100% | 99% | 100% | 100% | 88% | 100% | 0% | 0% | 100% |
| name/new-beginning | 150 | 0% | 100% | 100% | 100% | 100% | 100% | 79% | 100% | 0% | 0% | 100% |
| name/new-ending | 150 | 0% | 100% | 100% | 100% | 100% | 100% | 91% | 100% | 0% | 0% | 100% |
| name/same-shape | 150 | 0% | 90% | 89% | 78% | 91% | 84% | 89% | 92% | 0% | 0% | 92% |
| name/same-sound | 150 | 0% | 100% | 100% | 97% | 100% | 99% | 100% | 100% | 0% | 0% | 100% |
| name/script | 63 | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% | 0% |
| name/shared-core | 94 | 0% | 79% | 77% | 75% | 94% | 96% | 51% | 96% | 0% | 0% | 96% |
| name/spacing | 150 | 100% | 100% | 100% | 100% | 81% | 97% | 98% | 100% | 0% | 0% | 100% |
| name/symbols | 150 | 1% | 100% | 99% | 96% | 93% | 96% | 97% | 100% | 0% | 0% | 100% |
| name/word-order | 150 | 0% | 68% | 40% | 69% | 100% | 100% | 33% | 100% | 0% | 0% | 100% |

## Review load in a real week (india-2291 marks against india-2292)

Average applications flagged per client mark, out of 5,173, at the cmad thresholds. Unlabelled, so recall here is unknown.

| Matcher | applications it can read | aim 90% | aim 95% | aim 99% |
|---|---:|---:|---:|---:|
| exact name | 36% | 1862.0 | 1862.0 | 1862.0 |
| edit distance | 36% | 348.8 | 660.1 | 1335.1 |
| jaro-winkler | 36% | 345.9 | 829.7 | 1614.1 |
| best substring | 36% | 122.4 | 294.0 | 776.4 |
| shared words | 36% | 161.9 | 381.2 | 1107.3 |
| trigram tf-idf | 36% | 8.6 | 39.2 | 1862.0 |
| sounds alike | 36% | 618.6 | 837.5 | 1504.6 |
| any name method | 36% | 13.3 | 41.6 | 274.1 |
| perceptual hash | 64% | n/a | n/a | n/a |
| CLIP ViT-B/32 | 64% | n/a | n/a | n/a |
| any name method or CLIP | 100% | 30.4 | 55.5 | 218.9 |
