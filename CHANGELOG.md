# Changelog
## 0.5.0 — 2026-12-26
- Ledger integrity: distribution appends are serialised, so concurrent
  registrars can no longer fork the hash chain (legacy measured live on
  0.4.0: 10 threads x 3 -> 18/30 entries, duplicated prev_hash, 
  verify_ledger False on untampered data). Invalid entries (unknown
  beneficiary/org/review, non-positive or non-finite amount, empty
  aid_type/currency/period) are refused by field name before writing;
  API returns named 400s instead of dropping the connection
  (docs/ledger-integrity.json, scripts/ledger_benchmark.py). Headline
  linkage metrics unchanged.
## 0.4.0 — 2026-12-25
- Reimport contract: re-importing a beneficiary now applies corrected
  phone_hash/household_id (silently dropped before 0.4.0); omitted optional
  fields preserve stored values instead of wiping them. Re-running dedupe
  refreshes pending-pair probability/band/evidence, withdraws pending pairs
  a correction made distinct (status='withdrawn', kept for audit; decided
  rows never withdrawn), revives withdrawn pairs that flag again, and no
  longer returns already-decided pairs as new flags. Legacy measured live
  on 0.3.0: correction dropped, decided pair re-flagged, corrected pair
  still pending at 0.9863 (docs/reimport-contract.json,
  scripts/reimport_benchmark.py). Headline linkage metrics unchanged.
## 0.3.0 — 2026-12-24
- Field canonicalisation at the Record boundary: sex (M/male/ذكر,
  F/female/أنثى), district (case/article/مدينة-محافظة prefixes) and
  birth_year (int/float/string, plausibility window) encodings from
  different registries now agree; unknown/implausible values are missing,
  never mismatch or crash. Measured on 2,000 same-person pairs (real
  names, disclosed equivalent variants): link 7 -> 1,999, crashes
  667 -> 0; true mismatches still -3.2/-0.7
  (docs/field-canonicalisation.json, scripts/field_benchmark.py).
## 0.2.0 — 2026-12-23
- Cross-script Arabic<->Latin matching: script-independent consonant
  skeleton in scoring (capped 0.89; ambiguous isms review, never auto-link
  on names alone), blocking keys, and CLK privacy features. Latin chain
  parsing (al-/el-/ben-/abdul/kunya/titles, Maghreb ch/ben- forms,
  surname-first and omission handling). Measured on 2,881 real ar/en
  pairs: link+review 0% -> 90.1%, AUC 0.500 -> 0.975, sibling false-link
  0.59% (docs/cross-script.json, scripts/cross_script_benchmark.py).
- Transitive cluster merge in decide_review: a person confirmed across
  3+ organisations ends in one cluster in any decision order; overlap
  ledger warnings now fire for every later distribution.
- Arabic-Arabic benchmark rerun: AUC 0.9934 (was 0.9943), positive caught
  96.8%, sibling false-link 0.50% (was 0.23%) — printed, not buried.
## 0.1.0 — 2026-12-20
- SILSILA linkage: Arabic chain alignment, IDF weights, sibling inhibition,
  Fellegi–Sunter field evidence, link/review/distinct bands.
- CLK privacy-preserving cross-organisation matching.
- Multi-org store: hashed role API keys, human review queue, hash-chained
  distribution ledger with overlap warnings, job queue, audit log.
- HTTP API + Arabic RTL console, SDK, CLI, Docker/compose, CI.
- Benchmark on real Arabic person names with sibling hard negatives.
