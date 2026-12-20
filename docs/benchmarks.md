# Benchmarks

## Data and method (read before quoting numbers)
- **Base names are real**: 12,036 Arabic person-name titles fetched from
  Arabic Wikipedia category pages (CC BY-SA 4.0) on 2026-12-20 via
  `scripts/fetch_data.py`; 11,628 with 2–5 chain tokens enter the benchmark.
  Raw names are not bundled in this repo.
- **Second registry is simulated**: one documented corruption per positive
  (hamza/alef respelling, ta-marbuta/alef-maqsura, article drop, bin
  insertion, middle-token omission ×2 weight, kunya prefix, dot-confusable
  typo, adjacent transposition, diacritics) — the standard Christen-style
  record-linkage corruption model, used because no labelled Arabic
  beneficiary registry is public.
- **Hard negatives**: siblings (same chain, different ism; 4,761),
  same-nisba strangers (7,562), random strangers (11,628).
  Total 35,579 pairs, 11,628 positives. **Name-only scoring** (no birth
  year), so field-evidence gains are not in these numbers.
- This proves matching mechanics and relative method ranking. It is not
  field accuracy on a real registry; that pilot is the next gate.

## Results (evaluation.json, seed 20261220)
| Method | AUC | AP |
|---|---:|---:|
| Exact folded match | 0.719 | 0.701 |
| Plain Levenshtein (unadapted baseline) | 0.957 | 0.921 |
| Token Jaccard | 0.915 | 0.876 |
| SILSILA without IDF weights | 0.993 | 0.983 |
| SILSILA without sibling inhibition | 0.985 | 0.978 |
| **SILSILA (shipped)** | **0.994** | **0.990** |

Adapted-vs-original (before/after): plain Levenshtein AUC 0.957 → SILSILA
0.994 on identical pairs; token Jaccard 0.915 → 0.994. Ablations: removing
sibling inhibition costs 0.010 AUC / 0.012 AP and is the component that
protects brothers; removing IDF costs 0.002 AUC / 0.007 AP.

## Band behaviour (shipped thresholds: link ≥0.97, review ≥0.30)
| Pair kind | Link | Review | Distinct |
|---|---:|---:|---:|
| True duplicate | 9,363 | 1,845 | 420 |
| Sibling | 11 | 150 | 4,600 |
| Same-nisba stranger | 48 | 145 | 7,369 |
| Random stranger | 1 | 3 | 11,624 |

True duplicates caught (link+review): **96.4%**. Sibling false-link rate:
**0.23%** (11/4,761; similar-ism brothers such as محمد/محمود are routed to
review by the similar-ism caution rule). Review queue load: ~1,845 true +
~298 false flags per 11,628 duplicates checked — the human cost is printed,
not hidden.

## Privacy mode
CLK Dice on 4,000 sampled pairs: AUC **0.938**, AP 0.910; mean Dice 0.859
(same person) vs 0.533 (different). Privacy costs accuracy vs raw-name
SILSILA (0.994) — that trade-off is the point of the mode, and flags still
go to human review.

## Scale and load
- Blocking: 20,000-record registry → 789,184 candidate pairs vs
  199,990,000 all-pairs (253× reduction), 0.77s on the build VM.
  Candidate volume is dominated by common-ism blocks; degenerate blocks
  (>400) are skipped with other keys carrying recall.
- API load (build VM, stdlib HTTP + SQLite): 300 POST /beneficiaries in
  0.34s (~870/s); 300 GET /stats in 0.26s (~1,170/s).
- Tests: 19 unit/integration tests incl. HTTP end-to-end, ledger tamper
  detection, sibling inhibition, CLK separation.

## Error analysis
- Missed duplicates (420 distinct): mostly two-token names with a typo or
  omission, where specificity scaling correctly refuses confidence from a
  short common chain; birth year/district evidence rescues many in the
  full system (not in this name-only benchmark).
- False links: same-nisba strangers with near-identical chains (48) —
  homonym territory; review-band caution and field evidence are the
  mitigations, field visits the resolution.
- Sibling review flags (150) are workload, not harm: a reviewer confirms
  distinct once and the decision is audit-logged.
