"""Two charities, one overlapping beneficiary, one brother who must NOT merge.

Run: PYTHONPATH=src python examples/two_charities.py
Names below are illustrative examples, not real beneficiaries.
"""
from silsila.store import Store

store = Store(":memory:")
a = store.create_org("Charity A (food parcels)")
b = store.create_org("Charity B (zakat cash)")
ahmad_a = store.add_beneficiary(a, "A-101", "أحمد محمد علي الحداد", 1990, "M", "صنعاء")
ahmad_b = store.add_beneficiary(b, "B-77", "احمد محمد الحداد", 1990, "M", "صنعاء")
khalid_b = store.add_beneficiary(b, "B-78", "خالد محمد علي الحداد", 1993, "M", "صنعاء")

for flag in store.find_candidates():
    print(flag)
for row in store.review_queue():
    print(f"REVIEW #{row['id']}: {row['left_name']} <-> {row['right_name']} "
          f"p={row['probability']:.3f} sibling={bool(row['sibling'])}")
    if {row["left_id"], row["right_id"]} == {ahmad_a, ahmad_b}:
        store.decide_review(row["id"], "confirmed_duplicate", "officer-1")
print(store.record_distribution(ahmad_a, a, "food", 50, "USD", "2026-12"))
print(store.record_distribution(ahmad_b, b, "food", 50, "USD", "2026-12"))
print("ledger valid:", store.verify_ledger(), store.stats())
