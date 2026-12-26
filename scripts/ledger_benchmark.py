"""Ledger-integrity benchmark: concurrent appends + invalid-entry grid.

Legacy column was measured live on unmodified 0.4.0 (2026-12-26): 10 threads
x 3 distributions -> 18/30 entries landed, InterfaceErrors, 4 duplicated
prev_hash values (forked chain), verify_ledger() False on untampered data;
unknown beneficiary / negative / zero / NaN amount / empty aid_type / bogus
review_id all appended. This script measures the current code the same way.
"""
import json
import sys
import tempfile
import threading
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from silsila.store import Store  # noqa: E402

LEGACY = {"concurrent_entries_landed": "18/30", "thread_errors": "yes",
          "duplicated_prev_hash": 4, "verify_ledger": False,
          "invalid_grid_appended": "6/6"}


def main() -> None:
    store = Store(tempfile.mktemp(suffix=".db"))
    org = store.create_org("bench")
    bid = store.add_beneficiary(org, "e1", "محمد علي حسن")
    errors: list[str] = []

    def work(n: int) -> None:
        try:
            for i in range(3):
                store.record_distribution(bid, org, "food", 100, "YER",
                                          f"2026-{n}-{i}")
        except Exception as exc:  # noqa: BLE001
            errors.append(repr(exc))

    threads = [threading.Thread(target=work, args=(n,)) for n in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    rows = store.db.execute(
        "SELECT prev_hash FROM distributions").fetchall()
    dup = sum(1 for v in Counter(r[0] for r in rows).values() if v > 1)
    invalid = [(99999, org, "food", 100, "YER", "2026-01", None),
               (bid, org, "food", -5, "YER", "2026-01", None),
               (bid, org, "food", 0, "YER", "2026-01", None),
               (bid, org, "food", float("nan"), "YER", "2026-01", None),
               (bid, org, "", 100, "YER", "2026-01", None),
               (bid, org, "food", 100, "YER", "2026-01", 99999)]
    refused = []
    for args in invalid:
        try:
            store.record_distribution(*args[:6], review_id=args[6])
            refused.append("APPENDED")
        except ValueError as exc:
            refused.append(str(exc))
    control = store.record_distribution(bid, org, "food", 100, "YER",
                                        "2026-0-0")
    result = {
        "legacy_0_4_0_measured_live": LEGACY,
        "current": {
            "concurrent_entries_landed": f"{len(rows)}/30",
            "thread_errors": errors,
            "duplicated_prev_hash": dup,
            "verify_ledger": store.verify_ledger(),
            "invalid_grid_refused_by_name": refused,
            "entries_after_invalid_grid": store.db.execute(
                "SELECT COUNT(*) FROM distributions").fetchone()[0] - 1,
            "valid_control_overlap_warnings":
                len(control["overlap_warning"]),
        },
        "headline_linkage_metrics": "unchanged (declared, not re-run)",
    }
    out = Path(__file__).resolve().parents[1] / "docs" / "ledger-integrity.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
