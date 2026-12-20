# CLI reference
```
silsila --db silsila.db init-org "Charity A"
silsila --db silsila.db issue-key 1 admin --label office
silsila --db silsila.db import 1 beneficiaries.csv   # external_id,name,birth_year,sex,district
silsila --db silsila.db dedupe
silsila --db silsila.db review
silsila --db silsila.db stats
silsila --db silsila.db verify-ledger
silsila --db silsila.db worker
silsila match "أحمد محمد علي الحداد" "احمد محمد الحداد" --left-year 1990 --right-year 1990
silsila encode "أحمد محمد الحداد" --year 1990 --secret "$SHARED_SECRET"
silsila clk-match <clk-b64> <clk-b64>
silsila --db silsila.db serve --port 8765   # console at /console
```
API: `GET /health /stats /beneficiaries /review /ledger/verify /metrics`,
`POST /beneficiaries /dedupe /review/{id} /distributions
/privacy/encode /privacy/match`. Bearer API key; roles
admin > reviewer > registrar > readonly.
