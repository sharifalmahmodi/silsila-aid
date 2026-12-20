# Architecture

Silsila Aid is a multi-organisation platform, not a matcher script.
Every layer is real and exercised by the test suite.

```
Charity MIS / spreadsheet ── SDK / CLI / CSV import ──┐
                                                      ▼
┌──────────────────────── Silsila Aid (one process, one SQLite file) ─┐
│ HTTP API (role-checked API keys)     Arabic RTL review console      │
│ Worker job queue (dedupe batches)    Prometheus /metrics, /health   │
│ ┌─────────────┐ ┌──────────────┐ ┌───────────────┐ ┌──────────────┐ │
│ │ normalize   │ │ linkage      │ │ privacy       │ │ store        │ │
│ │ chain parse │ │ SILSILA      │ │ CLK Bloom     │ │ orgs/keys    │ │
│ │ skeletons   │ │ alignment +  │ │ role-prefixed │ │ beneficiaries│ │
│ │ blocking    │ │ sibling inh. │ │ bigrams, Dice │ │ review queue │ │
│ └─────────────┘ └──────────────┘ └───────────────┘ │ aid ledger   │ │
│                                                    │ (hash chain) │ │
│                                                    │ audit log    │ │
│                                                    └──────────────┘ │
└──────────────────────────────────────────────────────────────────────┘
        ▲ CLK bit arrays only (no raw names) ▲
   Partner charity encoding locally with the shared secret
```

## Layers
- **normalize.py** — Arabic orthographic folding, chain parsing
  (ism/nasab/nisba/kunya/titles/connectors), consonant skeletons,
  blocking keys.
- **linkage.py** — SILSILA scoring (see algorithms.md): Arabic-aware
  token distance, Needleman–Wunsch chain alignment, IDF token weights,
  sibling inhibition, Fellegi–Sunter field evidence, calibrated bands.
- **privacy.py** — CLK Bloom-filter encoding for cross-organisation
  matching without exchanging names; Dice similarity.
- **store.py** — SQLite persistence: organisations, hashed API keys with
  roles (admin/reviewer/registrar/readonly), beneficiaries, human review
  queue, append-only hash-chained distribution ledger with overlap
  warnings, job queue, audit log.
- **server.py** — stdlib HTTP API + Arabic RTL console; no framework, no
  runtime dependencies, runs on a charity-office laptop.
- **client.py / cli.py** — SDK and operator CLI (import, dedupe, review,
  ledger verification, privacy encode/match, serve).

## Deployment topologies
1. **Single charity**: one laptop/VPS, `docker compose up`, TLS proxy in
   front for LAN access. Backup = copy the SQLite file.
2. **Consortium**: each charity self-hosts; partners exchange only CLK
   bit arrays (shared secret agreed out of band) and review flags.
3. **Hosted matching**: a neutral host runs the API; charities keep raw
   registries locally and submit CLKs.

## Scaling limits (measured, see benchmarks.md)
Blocking reduces candidate pairs by orders of magnitude vs all-pairs.
SQLite + stdlib HTTP targets district/consortium scale (tens of
thousands of beneficiaries per node), not national-ID scale — that is
MOSIP/OpenG2P territory and stated as such.
