"""SQLite store: organisations, beneficiaries, review queue, aid ledger.

Design rules that come from the domain, not the framework:
- A match flag NEVER denies aid automatically. Overlaps and probable
  duplicates enter a human review queue with the evidence attached.
- The distribution ledger is append-only and hash-chained; corrections
  are new entries, so an auditor can replay who got what, when, and which
  review decision authorised it.
- API keys are stored hashed; roles separate registrar / reviewer / admin.
- One file, no server required: a charity office laptop is the target.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import secrets
import sqlite3
import threading
import time
from pathlib import Path

from .linkage import Record, build_idf, score_pair
from .normalize import blocking_keys

SCHEMA = """
CREATE TABLE IF NOT EXISTS orgs(id INTEGER PRIMARY KEY, name TEXT UNIQUE,
  created REAL);
CREATE TABLE IF NOT EXISTS api_keys(key_hash TEXT PRIMARY KEY, org_id INT,
  role TEXT, label TEXT, created REAL, revoked INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS beneficiaries(id INTEGER PRIMARY KEY, org_id INT,
  external_id TEXT, name TEXT, birth_year INT, sex TEXT, district TEXT,
  phone_hash TEXT, household_id TEXT, cluster_id INT, created REAL,
  UNIQUE(org_id, external_id));
CREATE TABLE IF NOT EXISTS review_queue(id INTEGER PRIMARY KEY,
  left_id INT, right_id INT, probability REAL, band TEXT, evidence TEXT,
  sibling INT, status TEXT DEFAULT 'pending', decided_by TEXT,
  decided_at REAL, created REAL, UNIQUE(left_id, right_id));
CREATE TABLE IF NOT EXISTS distributions(id INTEGER PRIMARY KEY,
  beneficiary_id INT, org_id INT, aid_type TEXT, amount REAL, currency TEXT,
  period TEXT, review_id INT, prev_hash TEXT, entry_hash TEXT, created REAL);
CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, kind TEXT,
  payload TEXT, status TEXT DEFAULT 'queued', result TEXT, created REAL,
  finished REAL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, actor TEXT,
  action TEXT, detail TEXT, created REAL);
CREATE INDEX IF NOT EXISTS idx_ben_org ON beneficiaries(org_id);
CREATE INDEX IF NOT EXISTS idx_dist_ben ON distributions(beneficiary_id);
"""


class Store:
    def __init__(self, path: str | Path = "silsila.db"):
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        # One shared connection behind a threaded server: serialise writers
        # so read-then-append sequences (ledger hash chain) cannot interleave.
        self._lock = threading.RLock()
        self.db.executescript(SCHEMA)
        self.db.commit()

    # -- orgs & keys -----------------------------------------------------
    def create_org(self, name: str) -> int:
        cur = self.db.execute("INSERT INTO orgs(name,created) VALUES(?,?)",
                              (name, time.time()))
        self.db.commit(); return int(cur.lastrowid)

    def issue_key(self, org_id: int, role: str, label: str = "") -> str:
        if role not in ("admin", "registrar", "reviewer", "readonly"):
            raise ValueError(f"unknown role {role}")
        raw = "silsila_" + secrets.token_urlsafe(32)
        self.db.execute("INSERT INTO api_keys VALUES(?,?,?,?,?,0)",
                        (hashlib.sha256(raw.encode()).hexdigest(), org_id,
                         role, label, time.time()))
        self.db.commit(); return raw

    def authenticate(self, raw: str | None) -> dict | None:
        if not raw:
            return None
        row = self.db.execute(
            "SELECT * FROM api_keys WHERE key_hash=? AND revoked=0",
            (hashlib.sha256(raw.encode()).hexdigest(),)).fetchone()
        return dict(row) if row else None

    def audit(self, actor: str, action: str, detail: str = "") -> None:
        self.db.execute("INSERT INTO audit(actor,action,detail,created)"
                        " VALUES(?,?,?,?)", (actor, action, detail, time.time()))
        self.db.commit()

    # -- beneficiaries ---------------------------------------------------
    def add_beneficiary(self, org_id: int, external_id: str, name: str,
                        birth_year: int | None = None, sex: str | None = None,
                        district: str | None = None,
                        phone_hash: str | None = None,
                        household_id: str | None = None) -> int:
        cur = self.db.execute(
            "INSERT INTO beneficiaries(org_id,external_id,name,birth_year,sex,"
            "district,phone_hash,household_id,cluster_id,created)"
            " VALUES(?,?,?,?,?,?,?,?,NULL,?)"
            " ON CONFLICT(org_id,external_id) DO UPDATE SET name=excluded.name,"
            "birth_year=COALESCE(excluded.birth_year,birth_year),"
            "sex=COALESCE(excluded.sex,sex),"
            "district=COALESCE(excluded.district,district),"
            "phone_hash=COALESCE(excluded.phone_hash,phone_hash),"
            "household_id=COALESCE(excluded.household_id,household_id)"
            " RETURNING id",
            (org_id, external_id, name, birth_year, sex, district,
             phone_hash, household_id, time.time()))
        bid = int(cur.fetchone()[0]); self.db.commit(); return bid

    def beneficiaries(self, org_id: int | None = None) -> list[dict]:
        q = "SELECT * FROM beneficiaries"
        rows = (self.db.execute(q + " WHERE org_id=?", (org_id,))
                if org_id else self.db.execute(q)).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def _record(row: dict) -> Record:
        return Record(row["name"], row["birth_year"], row["sex"],
                      row["district"], row["phone_hash"], row["household_id"])

    def find_candidates(self, org_ids: list[int] | None = None) -> list[dict]:
        """Blocking + SILSILA scoring; writes review queue, returns flags.

        Cross-organisation by default: duplication that matters is the
        same person on several lists. Same-org pairs are included too.
        """
        rows = self.beneficiaries()
        if org_ids:
            rows = [r for r in rows if r["org_id"] in org_ids]
        idf = build_idf([r["name"] for r in rows])
        blocks: dict[str, list[int]] = {}
        for idx, r in enumerate(rows):
            rec = self._record(r)
            for key in blocking_keys(rec.chain, rec.birth_year):
                blocks.setdefault(key, []).append(idx)
        seen: set[tuple[int, int]] = set()
        flagged: set[tuple[int, int]] = set()
        flags: list[dict] = []
        for members in blocks.values():
            if len(members) > 400:      # degenerate block (e.g. birth year)
                continue
            for x in range(len(members)):
                for y in range(x + 1, len(members)):
                    i, j = sorted((members[x], members[y]))
                    if (i, j) in seen:
                        continue
                    seen.add((i, j))
                    s = score_pair(self._record(rows[i]),
                                   self._record(rows[j]), idf)
                    if s.band == "distinct":
                        continue
                    left, right = sorted((rows[i]["id"], rows[j]["id"]))
                    flagged.add((left, right))
                    existing = self.db.execute(
                        "SELECT status FROM review_queue"
                        " WHERE left_id=? AND right_id=?",
                        (left, right)).fetchone()
                    if existing and existing[0] not in ("pending",
                                                        "withdrawn"):
                        continue  # human decision stands; not a new flag
                    # Refresh evidence: a corrected record must not leave a
                    # reviewer deciding on stale probability/band.
                    self.db.execute(
                        "INSERT INTO review_queue(left_id,right_id,"
                        "probability,band,evidence,sibling,created)"
                        " VALUES(?,?,?,?,?,?,?)"
                        " ON CONFLICT(left_id,right_id) DO UPDATE SET"
                        " probability=excluded.probability,"
                        " band=excluded.band,evidence=excluded.evidence,"
                        " sibling=excluded.sibling,status='pending',"
                        " created=excluded.created",
                        (left, right, s.probability, s.band,
                         json.dumps(s.evidence, ensure_ascii=False),
                         int(s.sibling_pattern), time.time()))
                    flags.append({"left_id": left, "right_id": right,
                                  "probability": round(s.probability, 4),
                                  "band": s.band,
                                  "sibling_pattern": s.sibling_pattern,
                                  "evidence": s.evidence})
        # Withdraw pending pairs this run no longer flags (e.g. a name was
        # corrected): rescore directly, since a corrected pair may share
        # no blocking key any more. Decided rows are never withdrawn.
        in_scope = {r["id"] for r in rows}
        by_id = {r["id"]: r for r in rows}
        for q in self.db.execute(
                "SELECT id,left_id,right_id FROM review_queue"
                " WHERE status='pending'").fetchall():
            pair = (q["left_id"], q["right_id"])
            if pair in flagged or not set(pair) <= in_scope:
                continue
            s = score_pair(self._record(by_id[pair[0]]),
                           self._record(by_id[pair[1]]), idf)
            if s.band == "distinct":
                self.db.execute(
                    "UPDATE review_queue SET status='withdrawn' WHERE id=?",
                    (q["id"],))
            else:  # blocking missed it this run; refresh, keep pending
                self.db.execute(
                    "UPDATE review_queue SET probability=?,band=?,"
                    "evidence=?,sibling=? WHERE id=?",
                    (s.probability, s.band,
                     json.dumps(s.evidence, ensure_ascii=False),
                     int(s.sibling_pattern), q["id"]))
        self.db.commit()
        return sorted(flags, key=lambda f: -f["probability"])

    def review_queue(self, status: str = "pending") -> list[dict]:
        rows = self.db.execute(
            "SELECT q.*, bl.name AS left_name, br.name AS right_name,"
            " bl.org_id AS left_org, br.org_id AS right_org"
            " FROM review_queue q"
            " JOIN beneficiaries bl ON bl.id=q.left_id"
            " JOIN beneficiaries br ON br.id=q.right_id"
            " WHERE q.status=? ORDER BY q.probability DESC",
            (status,)).fetchall()
        return [dict(r) for r in rows]

    def decide_review(self, review_id: int, decision: str, actor: str) -> None:
        if decision not in ("confirmed_duplicate", "confirmed_distinct",
                            "needs_visit"):
            raise ValueError(decision)
        self.db.execute("UPDATE review_queue SET status=?,decided_by=?,"
                        "decided_at=? WHERE id=?",
                        (decision, actor, time.time(), review_id))
        if decision == "confirmed_duplicate":
            row = self.db.execute("SELECT left_id,right_id FROM review_queue"
                                  " WHERE id=?", (review_id,)).fetchone()
            # Transitive merge: a person confirmed across 3+ lists must end
            # in ONE cluster whichever pair is decided first; updating only
            # the pair splits the cluster and the overlap ledger misses it.
            ids = [row["left_id"], row["right_id"]]
            olds = [r[0] for r in self.db.execute(
                "SELECT cluster_id FROM beneficiaries WHERE id IN (?,?)",
                ids).fetchall() if r[0]]
            cluster = min(ids + olds)
            marks = ",".join("?" * len(olds)) or "NULL"
            self.db.execute(
                f"UPDATE beneficiaries SET cluster_id=? WHERE id IN (?,?)"
                f" OR cluster_id IN ({marks})",
                [cluster, *ids, *olds])
        self.db.commit()
        self.audit(actor, "review_decision", f"{review_id}:{decision}")

    # -- aid ledger ------------------------------------------------------
    def record_distribution(self, beneficiary_id: int, org_id: int,
                            aid_type: str, amount: float, currency: str,
                            period: str, review_id: int | None = None) -> dict:
        """Append a hash-chained ledger entry; warn on same-period overlap
        for the same cluster+aid type (warning only — a human decides).

        The append is serialised: prev_hash read + insert must be atomic or
        concurrent registrars fork the chain and verify_ledger() fails on
        untampered data. Invalid entries are refused by field name before
        anything is written — the ledger is append-only, so garbage
        appended is garbage kept."""
        with self._lock:
            return self._record_distribution_locked(
                beneficiary_id, org_id, aid_type, amount, currency, period,
                review_id)

    def _record_distribution_locked(self, beneficiary_id, org_id, aid_type,
                                    amount, currency, period,
                                    review_id=None) -> dict:
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) \
                or not math.isfinite(amount) or amount <= 0:
            raise ValueError("amount must be a positive finite number")
        for field, value in (("aid_type", aid_type), ("currency", currency),
                             ("period", period)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field} must be a non-empty string")
        if not self.db.execute("SELECT 1 FROM orgs WHERE id=?",
                               (org_id,)).fetchone():
            raise ValueError(f"org_id {org_id} does not exist")
        ben = self.db.execute("SELECT cluster_id FROM beneficiaries WHERE id=?",
                              (beneficiary_id,)).fetchone()
        if ben is None:
            raise ValueError(
                f"beneficiary_id {beneficiary_id} does not exist")
        if review_id is not None and not self.db.execute(
                "SELECT 1 FROM review_queue WHERE id=?",
                (review_id,)).fetchone():
            raise ValueError(f"review_id {review_id} does not exist")
        cluster = (ben["cluster_id"] if ben["cluster_id"]
                   else beneficiary_id)
        overlap = self.db.execute(
            "SELECT d.id, d.org_id FROM distributions d"
            " JOIN beneficiaries b ON b.id=d.beneficiary_id"
            " WHERE COALESCE(b.cluster_id,b.id)=? AND d.aid_type=?"
            " AND d.period=?", (cluster, aid_type, period)).fetchall()
        prev = self.db.execute("SELECT entry_hash FROM distributions"
                               " ORDER BY id DESC LIMIT 1").fetchone()
        prev_hash = prev["entry_hash"] if prev else "GENESIS"
        payload = json.dumps([beneficiary_id, org_id, aid_type, float(amount),
                              currency, period, prev_hash], ensure_ascii=False)
        entry_hash = hashlib.sha256(payload.encode()).hexdigest()
        cur = self.db.execute(
            "INSERT INTO distributions(beneficiary_id,org_id,aid_type,amount,"
            "currency,period,review_id,prev_hash,entry_hash,created)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            (beneficiary_id, org_id, aid_type, amount, currency, period,
             review_id, prev_hash, entry_hash, time.time()))
        self.db.commit()
        return {"id": int(cur.lastrowid), "entry_hash": entry_hash,
                "overlap_warning": [dict(r) for r in overlap]}

    def verify_ledger(self) -> bool:
        with self._lock:
            return self._verify_ledger_locked()

    def _verify_ledger_locked(self) -> bool:
        prev = "GENESIS"
        for r in self.db.execute("SELECT * FROM distributions ORDER BY id"):
            payload = json.dumps([r["beneficiary_id"], r["org_id"],
                                  r["aid_type"], float(r["amount"]), r["currency"],
                                  r["period"], prev], ensure_ascii=False)
            if hashlib.sha256(payload.encode()).hexdigest() != r["entry_hash"]:
                return False
            if r["prev_hash"] != prev:
                return False
            prev = r["entry_hash"]
        return True

    # -- jobs (worker queue) ---------------------------------------------
    def enqueue(self, kind: str, payload: dict) -> int:
        cur = self.db.execute("INSERT INTO jobs(kind,payload,created)"
                              " VALUES(?,?,?)",
                              (kind, json.dumps(payload), time.time()))
        self.db.commit(); return int(cur.lastrowid)

    def run_next_job(self) -> dict | None:
        row = self.db.execute("SELECT * FROM jobs WHERE status='queued'"
                              " ORDER BY id LIMIT 1").fetchone()
        if not row:
            return None
        self.db.execute("UPDATE jobs SET status='running' WHERE id=?",
                        (row["id"],)); self.db.commit()
        try:
            if row["kind"] == "dedupe":
                result = {"flags": len(self.find_candidates())}
            else:
                raise ValueError(f"unknown job {row['kind']}")
            status = "done"
        except Exception as exc:  # worker must not die on one bad job
            result, status = {"error": str(exc)}, "failed"
        self.db.execute("UPDATE jobs SET status=?,result=?,finished=?"
                        " WHERE id=?", (status, json.dumps(result),
                                        time.time(), row["id"]))
        self.db.commit()
        return {"id": row["id"], "kind": row["kind"], "status": status,
                "result": result}

    def stats(self) -> dict:
        def count(q: str) -> int:
            return int(self.db.execute(q).fetchone()[0])
        return {
            "orgs": count("SELECT COUNT(*) FROM orgs"),
            "beneficiaries": count("SELECT COUNT(*) FROM beneficiaries"),
            "pending_reviews": count("SELECT COUNT(*) FROM review_queue"
                                     " WHERE status='pending'"),
            "distributions": count("SELECT COUNT(*) FROM distributions"),
            "ledger_valid": self.verify_ledger(),
        }
