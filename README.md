# Silsila Aid سلسلة — deduplicate beneficiaries without sharing names

**Two charities, one beneficiary list each, and neither will hand the other
its names. Who is double-counted?** Silsila Aid is a self-hosted platform
for zakat funds, charities and NGO consortia that finds probable duplicate
beneficiaries across organisations — in Arabic, where a name is a
patronymic chain and the hardest false match is a brother — without raw
names ever crossing the boundary, and without ever auto-denying aid.

![CI](https://github.com/sharifalmahmodi/silsila-aid/actions/workflows/ci.yml/badge.svg)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![Zero dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen)

![Review queue: probable duplicate flagged, brother not merged](docs/screenshots/01-review-queue.png)

## Measured on real Arabic names (11,628 names, 35,579 pairs)

Base names are real Arabic Wikipedia person titles; the second registry is
simulated with a documented corruption model (hamza/alef, ta-marbuta,
middle-token omission, bin insertion, dot-confusable typos, kunya prefix),
with sibling and same-nisba hard negatives. Name-only scoring. Full method,
ablations and limits in [docs/benchmarks.md](docs/benchmarks.md); rerun with
`scripts/fetch_data.py` + `scripts/benchmark.py`.

| Method | AUC | AP |
|---|---:|---:|
| Exact folded match | 0.719 | 0.701 |
| Plain Levenshtein (unadapted) | 0.957 | 0.921 |
| Token Jaccard | 0.915 | 0.876 |
| SILSILA without sibling inhibition | 0.985 | 0.978 |
| **SILSILA** | **0.994** | **0.990** |

- 96.4% of true duplicates caught (link + human-review bands);
  **sibling false-link rate 0.23%** — brothers are not merged.
- Privacy mode (CLK Bloom filters, no raw names): Dice AUC **0.938**,
  mean Dice 0.859 same person vs 0.533 different.
- Blocking: 20,000-record registry → 789,184 candidate pairs instead of
  199,990,000 all-pairs (0.77s). API load: ~870 POST/s, ~1,170 GET/s
  on the build VM (stdlib HTTP, SQLite).

### Cross-script lists (0.2.0): Arabic list vs Latin list
Agency/UN intake is often Latin-script while local lists are Arabic; before
0.2.0 the same person across scripts scored ~0. A script-independent
consonant skeleton (محمد/Mohammed/Muhammad → `mhmd`, خالد/Khaled → `xld`)
now feeds scoring, blocking and CLK privacy encoding, capped so ambiguous
isms (محمد/محمود, حسن/حسين — identical skeletons) never auto-link on names
alone. Measured on **2,881 real Arabic↔Latin name pairs** (arwiki titles +
enwiki langlinks, human transliteration): **90.1%** of true pairs in
link+review bands (was 0%), AUC **0.975**, sibling false-link **0.59%**,
blocking recall 93.1%. Rerun: `scripts/cross_script_benchmark.py`;
results in [docs/cross-script.json](docs/cross-script.json). 0.2.0 also
fixes transitive cluster merging (a person confirmed across 3+ lists now
ends in one cluster, so overlap warnings fire).

### Field encodings (0.3.0): same person, different registry conventions
Organisations encode the same fields differently — sex `M`/`male`/`ذكر`,
district case/article variants, `birth_year` as int vs JSON/CSV string.
Before 0.3.0 these compared raw: equivalent encodings scored as mismatches
(sex −3.2 log-odds) and a string year crashed scoring. Fields are now
canonicalised once at the `Record` boundary; unknown/implausible values
become missing (no evidence), never disagreement. Measured on **2,000
same-person pairs** (real Arabic names, disclosed equivalent field
variants): link band **7 → 1,999**, crashes **667 → 0** — identical to the
same-encoding control; true sex/district mismatches still penalised
(−3.2/−0.7). Rerun: `scripts/field_benchmark.py`; results in
[docs/field-canonicalisation.json](docs/field-canonicalisation.json).

![Field canonicalisation benchmark](docs/screenshots/05-field-canonicalisation.png)

### Registry corrections (0.4.0): re-import and re-dedupe stay honest
Registries correct records. Before 0.4.0 a corrected `phone_hash` or
`household_id` on re-import was silently dropped, re-running dedupe left
stale probability/evidence in the review queue, a pair corrected to a
different person stayed pending at 0.9863, and already-decided pairs came
back as new flags. Now corrections apply (omitted fields preserve, never
wipe), pending evidence refreshes, no-longer-flagged pending pairs are
withdrawn (kept for audit, never decided rows), and decided pairs are not
re-flagged. Measured in
[docs/reimport-contract.json](docs/reimport-contract.json), rerun with
`scripts/reimport_benchmark.py`.

![Reimport contract benchmark](docs/screenshots/06-reimport-contract.png)


![Cross-script benchmark](docs/screenshots/04-cross-script.png)
![Benchmark table](docs/screenshots/02-benchmark.png)
![Privacy mode and scale](docs/screenshots/03-privacy-scale.png)

### Ledger integrity (0.5.0): concurrent registrars cannot fork the chain
The aid ledger is hash-chained and append-only — but before 0.5.0 the
`prev_hash` read and the insert were not atomic on the shared connection
behind the threaded server. Measured live on 0.4.0: 10 threads × 3
distributions landed **18/30** entries with thread errors, duplicated
`prev_hash` values, and `verify_ledger()` **False on untampered data**;
unknown beneficiaries, negative/zero/NaN amounts, empty aid types and
bogus review ids were appended permanently. Appends are now serialised
and invalid entries refused by field name before writing (API: named
400s): same workload lands **30/30**, chain verifies, invalid grid
refused 6/6. Rerun: `scripts/ledger_benchmark.py`; results in
[docs/ledger-integrity.json](docs/ledger-integrity.json).

![Ledger integrity benchmark](docs/screenshots/07-ledger-integrity.png)

## Why this exists
UNHCR's Refugee Zakat Fund alone reached over 1,000,000 beneficiaries in
2025; WFP assisted 2.939M people in Yemen while 5.8M were excluded by
funding cuts. Every duplicated parcel displaces someone else — yet
charities cannot simply merge lists: names are sensitive, brothers look
identical to generic matchers, and heavy social-protection platforms
(OpenSPP/OpenG2P/MOSIP) assume Kubernetes teams or national biometrics.
Silsila runs on a charity-office laptop, in Arabic, with a human deciding
every flag. Prior art and market: [docs/prior-art-and-market.md](docs/prior-art-and-market.md).

## The SILSILA algorithm
**SILSILA** (Skeleton-Indexed Linkage with Sibling Inhibition and Ledger
Audit), by Sharif Ahmed Mohammed Musaed AL-MAHMODI (AI-assisted):
Arabic chain parsing (ism/nasab/nisba/kunya), confusable-aware token
distance, Needleman–Wunsch chain alignment with position-priced gaps,
registry-frequency (IDF) token weights, specificity scaling so محمد أحمد
never auto-links, sibling inhibition, Fellegi–Sunter field evidence, and
link/review/distinct bands. Adapted known methods are credited with
before/after numbers in [docs/algorithms.md](docs/algorithms.md).

## The giant system (not a matcher script)
- **API + Arabic RTL console** — role-checked keys (admin/reviewer/
  registrar/readonly), review queue with evidence and sibling warnings
- **Worker job queue** — dedupe batches; **Prometheus `/metrics`**, `/health`
- **Multi-organisation store** — one SQLite file; hashed API keys;
  audit log of every review decision
- **Hash-chained aid ledger** — append-only distributions, overlap
  warnings for same cluster + aid type + period, tamper-evident verify
- **Privacy mode** — CLK Bloom-filter encoding locally; only bit arrays
  are compared across organisations (threat model documented)
- **SDK + CLI** — CSV import, dedupe, review, ledger verify, encode/match
- **Self-host** — Docker/compose, zero runtime dependencies, backup =
  copy one file; rollback = restore it

## Quickstart
```bash
pip install .
silsila --db silsila.db init-org "Charity A"
silsila --db silsila.db issue-key 1 admin
silsila --db silsila.db import 1 beneficiaries.csv
silsila --db silsila.db dedupe
silsila --db silsila.db review
silsila --db silsila.db serve --port 8765   # Arabic console at /console
# or: docker compose up
PYTHONPATH=src python examples/two_charities.py
```

## Safety rules
A match flag **never denies aid**: overlaps warn, humans decide, decisions
are audit-logged. CLK filters are defence-in-depth, not anonymity — read
[docs/operations-and-safety.md](docs/operations-and-safety.md) before
exchanging them. Eligibility/Sharia governance stays with your organisation.

## Limits (printed, not buried)
Benchmark proves matching mechanics on real names with a simulated second
registry — not field accuracy; a real-registry pilot is the next gate.
Homonyms with identical chain + birth year need field visits. Dialect
nicknames are roadmap; Latin transliterations shipped in 0.2.0 (above) but dialect spellings beyond the skeleton rules still miss. District/
consortium scale, not national-ID scale.

## Docs
[Algorithms & provenance](docs/algorithms.md) ·
[Benchmarks](docs/benchmarks.md) · [Architecture](docs/architecture.md) ·
[Prior art & market](docs/prior-art-and-market.md) ·
[Operations & safety](docs/operations-and-safety.md) ·
[CLI reference](docs/cli-reference.md) · [FAQ](docs/faq.md) ·
[Scorecard & harsh judge](docs/scorecard-and-harsh-judge.md) ·
[ADRs](docs/adr/)

MIT. Built with AI assistance; algorithm design, evaluation choices and
safety rules are the maintainer's and documented for defence.
