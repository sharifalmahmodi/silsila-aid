# Operations and safety

## The rule that overrides everything
**A match flag never denies aid.** Probable duplicates and distribution
overlaps enter a human review queue with evidence attached. A reviewer
confirms duplicate / distinct / needs-visit; the decision, actor and
time are audit-logged. Auto-link band only pre-clusters records for
review convenience — distributions still warn, a person still decides.

## Threat model (privacy encoding)
CLK Bloom filters are defence-in-depth, not anonymity. Known attacks:
frequency analysis on common names, dictionary attacks if the shared
secret leaks, and linkage via auxiliary data. Mitigations shipped:
keyed HMAC hashing, role-prefixed bigrams, balanced padding bits,
1024-bit filters. Operational requirements: agree the secret out of
band, rotate it per matching round, transmit CLKs over TLS, restrict
who can request matches, and treat CLK files as sensitive personal data
under your jurisdiction's law. If your threat model includes a malicious
partner with large auxiliary name lists, use a vetted PPRL protocol
(e.g. anonlink with its hardening guidance) and legal review first.

## Data protection
- Beneficiary names are sensitive. Store the SQLite file encrypted at
  rest (full-disk or SQLCipher fork), restrict file permissions, back
  up encrypted, and define retention/deletion per programme policy.
- API keys are stored SHA-256 hashed and shown once at issue.
- Phone numbers: store only a keyed hash (`phone_hash`), never raw —
  shared household phones are common, so phone agreement is evidence,
  never proof.
- No biometrics are collected. Exclusion risk from biometric failure
  is a design reason, not an oversight.

## Runbook
- **Backup**: copy the `.db` file (WAL checkpoint first) on a schedule;
  test restore quarterly. **Rollback**: restore the copy; ledger hash
  chain verification (`silsila verify-ledger`) proves integrity.
- **Migration**: schema is additive; `Store` creates missing tables on
  open. Export beneficiaries/review decisions to CSV before upgrades.
- **Incident**: revoke keys (`revoked=1`), rotate the CLK shared secret,
  review the audit table, notify partners whose CLKs were exposed.
- **Review backlog**: sort by probability; sibling-pattern flags first
  (highest harm if merged wrongly). Track reviewer agreement rate.

## Limits
Name-only matching cannot resolve true homonyms (same chain, same birth
year, different people) — that is what field visits are for. Dialect
nicknames and Latin-script transliterations are roadmap items, not
v0.1 claims. Legal/Sharia governance of zakat eligibility stays with
the organisation; Silsila only prevents double-counting people.
