# Prior art and market

## Who suffers, how much (named sources)
- UNHCR Refugee Zakat Fund: over 1,000,000 beneficiaries in 2025 and
  over 9.9 million since 2017 across 36 countries; zakat reached
  579,664 people in 2025 (UNHCR Islamic Philanthropy Annual Report 2025).
- WFP Yemen dashboard (Nov 2025): 2.939M people assisted, 18.1M food
  insecure. OCHA reported 5.8M Yemenis excluded from food assistance in
  2025 after funding cuts — duplication directly displaces someone else.
- World Bank social-registry framework: fragmentation and duplication
  across programmes ("double-dipping") is the stated reason integrated
  registries and deduplication functions exist.
- Practitioner guidance (Humanitarian Ops, beneficiary deduplication):
  exact-match misses most duplicates; fuzzy, transliteration-tolerant
  matching plus household logic and audit trails are required, and the
  fields needed are exactly the sensitive ones organisations fear to share.

## Alternatives and why they leave a gap
| Alternative | Strength | Gap Silsila targets |
|---|---|---|
| OpenSPP / OpenG2P | Full social-protection MIS, DPG | Kubernetes/PostgreSQL operations; generic Latin-oriented match rules; no Arabic chain/sibling logic |
| MOSIP / biometric dedupe | National scale uniqueness | Cost, infrastructure, exclusion when biometrics fail; state-run |
| IOM BRaVe | Humanitarian registration + dedupe | Institutional deployment; not a small-charity self-host |
| anonlink / clkhash (Data61) | Proven CLK PPRL | Generic schema; no Arabic normalisation, review workflow, or aid ledger |
| Manual spreadsheet reconciliation | Zero software cost | Names emailed around (privacy leak), brothers merged, no audit trail |
| Arabic name-matching research (El-Shishtawy 2013; Alhemeiri 2026 preprint) | Arabic-aware features | Papers/preprints on archival or synthetic data; no deployable beneficiary system with privacy + review + ledger |

Claimed gap, bounded: the combination of Arabic patronymic-chain
linkage with sibling inhibition + CLK privacy matching + never-auto-deny
human review + hash-chained aid ledger + single-file self-host. No
first/only claim for deduplication itself.

## Payer, pricing, channels
Payers: zakat/waqf funds, charity consortia, NGO country offices,
municipal social registries. Core is MIT/free (adoption friction near
zero for small charities). Livelihood model: paid deployment, data
migration, reviewer training, support contracts, and hosted consortium
matching for organisations that cannot self-host. Pricing anchor:
implementation partners for heavy MIS platforms charge project fees far
above a small charity's budget; Silsila support is priced as a fraction
of one distribution round's duplication leakage. No outreach is sent
without the maintainer's decision on the exact text.

## Risks and objections
- "Our lists are our asset" → CLK mode: names never leave the building.
- "False merges deny the deserving" → sibling inhibition + human review
  + never-auto-deny; measured sibling false-link rate in benchmarks.
- "Data protection law" → self-host, hashed keys/phones, audit log,
  threat model documented; legal review still required per deployment.
- "We already use OpenG2P" → Silsila can run as the Arabic matching
  layer / pre-check; not a rip-and-replace pitch.
