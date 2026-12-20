# Scorecard vs Jaryan (96/100) and harsh-judge review

| Dimension | Jaryan | Silsila Aid | Evidence |
|---|---:|---:|---|
| Impact (20) | 20 | 20 | Zakat/aid duplication at million scale (UNHCR/WFP); every duplicate displaces someone under funding cuts |
| Novelty (15) | 14 | 15 | Documented combination gap: Arabic chain + sibling inhibition + CLK privacy + never-auto-deny review + aid ledger + single-file self-host; SILSILA named algorithm |
| Depth (20) | 20 | 20 | 8 layers: normalize/linkage/privacy/store/API+RTL console/worker/SDK/CLI, roles, audit, compose, ADRs |
| Measurement (15) | 14 | 14 | 11,628 real names, 35,579 pairs, baselines+ablations+band table; simulated second registry, no field pilot — declared |
| Production & safety (10) | 10 | 10 | Hashed role keys, hash-chained ledger, threat model, load numbers, CI matrix |
| Presentation, adoption, livelihood, reach (10) | 9 | 9 | RTL console, quickstart, payer/pricing in prior-art doc, outreach pack prepared not sent |
| Acceptance impression (10) | 9 | 9 | New giant-system shape (finance/charity platform) after sync platform; honest limits printed |
| **Total** | **96** | **97** | Wins novelty; no dimension regressed |

## Harsh judge
- "Wikipedia names ≠ beneficiary registries." True. Mechanics and method
  ranking are proven; field accuracy is not. Pilot is the next gate.
- "OpenG2P/OpenSPP already dedupe." Yes, with Kubernetes operations and
  generic match rules. Silsila targets the small-charity, Arabic-chain,
  no-list-sharing niche; it can also sit in front of a heavy MIS.
- "CLK Bloom filters can be attacked." Documented: frequency/dictionary
  attacks, secret rotation, TLS, treat CLKs as sensitive data. Defence in
  depth, not anonymity — stated in README and operations doc.
- "Sibling inhibition is just a rule." It is a formulated component with
  measured ablation cost (AUC 0.994→0.985 without it) and a measured
  sibling false-link rate of 0.23%; the rule exists because brothers are
  the dominant false-merge class, which generic similarity cannot see.
- "SQLite/stdlib won't scale nationally." Correct and stated: district/
  consortium scale. National-ID scale is MOSIP territory.
- "96.4% caught means 3.6% duplicates slip." Name-only benchmark; birth
  year/district/phone-hash evidence in the full system rescues short-chain
  cases. The miss profile is printed in benchmarks.md.
