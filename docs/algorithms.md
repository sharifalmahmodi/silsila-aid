# Algorithms: provenance, formulation, defence

## Source table (what is whose)
| Component | Origin | What changed here |
|---|---|---|
| Levenshtein / Damerau distance | Ready-made (1965/1964) | **Adapted**: Arabic dot-group and dialect confusable substitutions cost 0.35 instead of 1; transposition 0.6; skeleton equality floor. Before/after in benchmarks.md |
| Needleman–Wunsch alignment | Ready-made (1970) | **Adapted**: aligns chain *tokens* not characters; gap cost by position (middle nasab omission cheap, ism/nisba expensive); IDF-weighted rewards |
| Fellegi–Sunter evidence | Ready-made (1969) | **Adapted**: log-odds contributions for birth year/sex/district/phone-hash with household-phone caution; calibrated bands |
| CLK Bloom encoding | Ready-made (Schnell et al. 2009) | **Adapted**: Arabic-normalised, role-prefixed skeleton bigrams; balanced padding bits |
| IDF token weights | Ready-made (IR) | Applied to chain tokens from registry frequencies |
| **SILSILA** | **From scratch by Sharif Ahmed Mohammed Musaed AL-MAHMODI** (AI-assisted) | Skeleton-indexed blocking + chain alignment + specificity scaling + **sibling inhibition** + review-band policy + ledger-audit integration, formulated for the constraint combination below |

No claim that deduplication, Bloom filters, or Arabic name matching are
new. The claimed contribution is the SILSILA formulation for a constraint
combination the searched sources do not jointly solve: Arabic patronymic
chains where siblings are the dominant false-merge risk, organisations
that will not share raw lists, low-resource self-hosting, and a
never-auto-deny aid workflow. Name collision check (20 Dec 2026): web
search found no SILSILA record-linkage algorithm; GitHub `silsila-aid`
had 0 repositories.

## The unsolved sub-problem
Generic matchers treat a name as a string or token set. In Arabic
registries the highest-similarity non-matches are siblings: identical
nasab+nisba, different ism. A matcher optimising string similarity
merges brothers and denies one of them aid. Simultaneously, agreeing on
محمد أحمد is nearly meaningless (common tokens), while agreeing on a rare
nisba is strong evidence, and middle-chain omission is routine. No
searched open system encodes all three facts plus privacy-preserving
cross-organisation comparison.

## Formulation
For chains A, B with token IDF weights w:
1. **Token similarity** sim(a,b) from adapted Damerau distance with
   Arabic confusable costs; skeleton equality floors sim at 0.92.
2. **Chain alignment**: DP maximising Σ w·(sim − 0.45(1−sim)) − gap
   costs, gap = 0.25·w for middle tokens, 0.85·w for ism/nisba.
   chain_score = DP / mean chain weight.
3. **Specificity scaling**: evidence is multiplied by
   clamp(chain_weight/3, 0.4, 1) so short common chains cannot
   auto-link on string perfection alone.
4. **Sibling inhibition**: if ism similarity < 0.62 while tail
   (nasab+nisba) alignment > 0.78, subtract 6.5 log-odds and cap
   probability at 0.22 — brothers go to distinct/review, never link.
5. **Field evidence** (Fellegi–Sunter log-odds): birth year, sex,
   district, phone hash, household; probability = σ(log-odds − 2.2).
6. **Bands**: link ≥ 0.97, review ≥ 0.30, else distinct. Bands cluster
   and warn; they never deny aid (ADR 0001).
7. **Blocking**: skeleton keys (ism, nisba, ism|nisba, nasab, birth-year
   composites) generate candidates; degenerate blocks > 400 are skipped
   and other keys carry recall.
8. **Privacy mode**: CLK Bloom filters over role-prefixed bigrams of
   normalised tokens + skeletons + birth year, HMAC-keyed, balanced
   padding; Dice similarity flags pairs for the same human review.

Complexity: token distance O(|a|·|b|) characters; alignment O(m·n)
tokens (m,n ≤ ~6); blocking makes registry dedupe near-linear in
practice (measured candidate reduction in benchmarks.md); CLK encode
O(features·hashes), compare O(bits/word).

Correctness conditions and failure modes: homonyms with identical chain
and birth year are indistinguishable from name data alone (review/visit);
dialect nicknames (e.g. حمود for محمد) and Latin transliterations are not
handled in v0.1; a wrong birth year can demote a true match to review
(by design — review, not denial); sibling inhibition can demote a true
match whose ism was recorded under a nickname (again: review band and
field evidence can rescue; measured in the ablation).

## Defence summary (for Sharif to present)
"Brothers are the hardest case in Arabic beneficiary lists: same father,
same family name, different first name. Every generic matcher merges
them. SILSILA is built around that fact — it aligns the patronymic
chain, weights rare name parts more than محمد, refuses to auto-link
short common names, and explicitly inhibits the sibling pattern. And
because charities will not hand each other their lists, it can compare
organisations through privacy-preserving Bloom filters so names never
leave the building. Every flag goes to a human; the system can warn,
it can never deny someone aid."
