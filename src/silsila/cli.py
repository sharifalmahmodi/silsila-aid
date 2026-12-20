"""CLI: init, import CSV, dedupe, review, ledger, privacy encode, serve."""
from __future__ import annotations

import argparse
import csv
import json
import sys

from .linkage import Record, score_pair
from .privacy import dice, encode, from_b64, to_b64
from .store import Store


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="silsila",
                                description="Silsila Aid — beneficiary "
                                            "deduplication without sharing names")
    p.add_argument("--db", default="silsila.db")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init-org"); s.add_argument("name")
    s = sub.add_parser("issue-key"); s.add_argument("org_id", type=int)
    s.add_argument("role"); s.add_argument("--label", default="")
    s = sub.add_parser("import"); s.add_argument("org_id", type=int)
    s.add_argument("csv_path")
    sub.add_parser("dedupe"); sub.add_parser("review")
    sub.add_parser("stats"); sub.add_parser("verify-ledger")
    sub.add_parser("worker")
    s = sub.add_parser("match"); s.add_argument("left"); s.add_argument("right")
    s.add_argument("--left-year", type=int); s.add_argument("--right-year", type=int)
    s = sub.add_parser("encode"); s.add_argument("name")
    s.add_argument("--year", type=int); s.add_argument("--secret", required=True)
    s = sub.add_parser("clk-match"); s.add_argument("left"); s.add_argument("right")
    s = sub.add_parser("serve"); s.add_argument("--port", type=int, default=8765)
    s.add_argument("--host", default="127.0.0.1")
    args = p.parse_args(argv)
    store = Store(args.db)

    if args.cmd == "init-org":
        print(json.dumps({"org_id": store.create_org(args.name)}))
    elif args.cmd == "issue-key":
        print(store.issue_key(args.org_id, args.role, args.label))
    elif args.cmd == "import":
        n = 0
        with open(args.csv_path, encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                store.add_beneficiary(
                    args.org_id, row["external_id"], row["name"],
                    int(row["birth_year"]) if row.get("birth_year") else None,
                    row.get("sex") or None, row.get("district") or None)
                n += 1
        print(json.dumps({"imported": n}))
    elif args.cmd == "dedupe":
        flags = store.find_candidates()
        print(json.dumps({"flags": len(flags), "top": flags[:10]},
                         ensure_ascii=False, indent=1))
    elif args.cmd == "review":
        for r in store.review_queue():
            print(f"#{r['id']} {r['probability']:.3f} {r['band']} "
                  f"{r['left_name']} <-> {r['right_name']}"
                  f"{' [SIBLING PATTERN]' if r['sibling'] else ''}")
    elif args.cmd == "stats":
        print(json.dumps(store.stats(), indent=1))
    elif args.cmd == "verify-ledger":
        ok = store.verify_ledger(); print(json.dumps({"valid": ok}))
        return 0 if ok else 1
    elif args.cmd == "worker":
        print(json.dumps(store.run_next_job()))
    elif args.cmd == "match":
        s = score_pair(Record(args.left, args.left_year),
                       Record(args.right, args.right_year))
        print(json.dumps({"probability": round(s.probability, 4),
                          "band": s.band, "chain_score": round(s.chain_score, 4),
                          "sibling_pattern": s.sibling_pattern,
                          "evidence": {k: round(v, 3)
                                       for k, v in s.evidence.items()}},
                         ensure_ascii=False, indent=1))
    elif args.cmd == "encode":
        print(to_b64(encode(Record(args.name, args.year),
                            args.secret.encode())))
    elif args.cmd == "clk-match":
        print(json.dumps({"dice": round(dice(from_b64(args.left),
                                             from_b64(args.right)), 4)}))
    elif args.cmd == "serve":
        from .server import serve
        serve(args.db, args.host, args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
