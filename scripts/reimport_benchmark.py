"""Reimport-contract benchmark (0.4.0).

Legacy column: measured live on 0.3.0 before the fix (2026-12-25).
Fixed column: rerun here against the current code on temp DBs.
Scenario: same person on two org lists, then registry corrections.
"""
import json, os, sys, tempfile
sys.path.insert(0, "src")
from silsila.store import Store

def fresh():
    fd, p = tempfile.mkstemp(suffix=".db"); os.close(fd); return Store(p)

NAME = "محمد أحمد علي الحداد"
out = {"legacy_0.3.0_measured_live": {
    "phone_household_correction_applied": False,
    "decided_pair_reflagged": True,
    "corrected_to_distinct_still_pending_probability": 0.9863}}

s = fresh(); a, b = s.create_org("A"), s.create_org("B")
s.add_beneficiary(a, "1", NAME, 1990, "M", "صنعاء", "phoneOLD", "hhOLD")
s.add_beneficiary(b, "1", NAME, 1990, "M", "صنعاء", "phoneOLD", "hhOLD")
first = s.find_candidates()
s.add_beneficiary(a, "1", NAME, 1990, "M", "صنعاء", "phoneNEW", "hhNEW")
stored = s.beneficiaries(a)[0]
q = s.review_queue()[0]
s.decide_review(q["id"], "confirmed_distinct", "org1")
out["fixed"] = {
    "first_flags": len(first),
    "phone_household_correction_applied":
        stored["phone_hash"] == "phoneNEW" and stored["household_id"] == "hhNEW",
    "decided_pair_reflagged": len(s.find_candidates()) > 0}

s2 = fresh(); a, b = s2.create_org("A"), s2.create_org("B")
s2.add_beneficiary(a, "1", NAME, 1990, "M", "صنعاء")
s2.add_beneficiary(b, "1", NAME, 1990, "M", "صنعاء")
s2.find_candidates()
s2.add_beneficiary(b, "1", "خالد سعيد عمر النجار", 1975, "M", "عدن")
flags = s2.find_candidates()
out["fixed"]["corrected_to_distinct_flags"] = len(flags)
out["fixed"]["pending_after_correction"] = len(s2.review_queue())
out["fixed"]["withdrawn_rows_kept"] = len(s2.review_queue("withdrawn"))
print(json.dumps(out, ensure_ascii=False, indent=1))
