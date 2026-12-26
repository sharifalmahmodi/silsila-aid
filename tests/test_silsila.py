import json
import threading
import urllib.request

import pytest

from silsila.linkage import Record, build_idf, score_pair, token_similarity
from silsila.normalize import blocking_keys, fold, parse_name, skeleton
from silsila.privacy import dice, encode, from_b64, to_b64
from silsila.store import Store


def test_fold_variants():
    assert fold("أحمد") == fold("احمد")
    assert fold("فاطمة") == fold("فاطمه")
    assert fold("مُحَمَّد") == "محمد"
    assert fold("يحيى") == fold("يحيي")


def test_parse_chain_roles():
    c = parse_name("الدكتور أبو محمد أحمد بن علي الحداد")
    assert c.tokens == ("احمد", "علي", "حداد")
    assert c.kunya == ("ابو", "محمد")
    assert c.ism == "احمد" and c.nisba == "حداد"


def test_abd_compound_joined():
    assert parse_name("عبد الله محمد").tokens[0] == "عبدالله"
    assert parse_name("عبدالله محمد").tokens[0] == "عبدالله"


def test_skeleton_stable():
    assert skeleton("فاطمه") == skeleton("فاطمة".replace("ة", "ه"))
    assert skeleton("يوسف") == "يسف"


def test_blocking_keys_recall():
    a = blocking_keys(parse_name("أحمد محمد الحداد"), 1990)
    b = blocking_keys(parse_name("احمد علي الحداد"), 1990)
    assert a & b


def test_confusable_cheaper_than_arbitrary():
    assert token_similarity("سالم", "صالم") > token_similarity("سالم", "كالم")


def test_middle_omission_reviews_or_links():
    s = score_pair(Record("أحمد محمد علي الحداد", 1990),
                   Record("احمد محمد الحداد", 1990))
    assert s.band == "link" and s.probability > 0.9


def test_sibling_inhibition():
    s = score_pair(Record("أحمد محمد علي الحداد", 1990),
                   Record("خالد محمد علي الحداد", 1992))
    assert s.sibling_pattern and s.band == "distinct"
    assert s.probability <= 0.22


def test_sibling_same_birth_year_still_not_link():
    s = score_pair(Record("أحمد محمد علي الحداد", 1990),
                   Record("خالد محمد علي الحداد", 1990))
    assert s.band != "link"


def test_short_common_name_never_auto_links():
    s = score_pair(Record("محمد أحمد"), Record("محمد احمد"))
    assert s.band == "review"


def test_sex_mismatch_penalised():
    same = score_pair(Record("نور حسن علي", 1995, "F"),
                      Record("نور حسن علي", 1995, "F"))
    diff = score_pair(Record("نور حسن علي", 1995, "F"),
                      Record("نور حسن علي", 1995, "M"))
    assert diff.probability < same.probability


def test_idf_rare_worth_more():
    idf = build_idf(["محمد أحمد"] * 50 + ["محمد الزبيدي"])
    assert idf["زبيدي"] > idf["محمد"]


def test_clk_match_beats_nonmatch_and_hides_name():
    secret = b"shared-out-of-band"
    a = encode(Record("أحمد محمد الحداد", 1990), secret)
    b = encode(Record("احمد محمد حداد", 1990), secret)
    c = encode(Record("خالد سعيد العلوي", 1985), secret)
    assert dice(a, b) > dice(a, c) + 0.15
    assert "احمد".encode() not in a
    assert from_b64(to_b64(a)) == a


def test_clk_wrong_secret_does_not_match():
    a = encode(Record("أحمد محمد الحداد", 1990), b"one")
    b = encode(Record("أحمد محمد الحداد", 1990), b"two")
    assert dice(a, b) < 0.75


@pytest.fixture()
def store(tmp_path):
    return Store(tmp_path / "t.db")


def test_store_dedupe_review_and_ledger(store):
    o1, o2 = store.create_org("جمعية أ"), store.create_org("جمعية ب")
    a = store.add_beneficiary(o1, "1", "أحمد محمد علي الحداد", 1990)
    b = store.add_beneficiary(o2, "9", "احمد محمد الحداد", 1990)
    store.add_beneficiary(o2, "10", "خالد محمد علي الحداد", 1992)
    flags = store.find_candidates()
    assert any({f["left_id"], f["right_id"]} == {a, b} for f in flags)
    queue = store.review_queue()
    assert queue
    rid = [r for r in queue if {r["left_id"], r["right_id"]} == {a, b}][0]["id"]
    store.decide_review(rid, "confirmed_duplicate", "reviewer1")
    first = store.record_distribution(a, o1, "food", 50, "USD", "2026-12")
    second = store.record_distribution(b, o2, "food", 50, "USD", "2026-12")
    assert first["overlap_warning"] == []
    assert second["overlap_warning"], "same cluster+aid+period must warn"
    assert store.verify_ledger()


def test_ledger_tamper_detected(store):
    o = store.create_org("x")
    a = store.add_beneficiary(o, "1", "محمد علي حسن", 1980)
    store.record_distribution(a, o, "cash", 10, "USD", "2026-12")
    store.db.execute("UPDATE distributions SET amount=999")
    store.db.commit()
    assert not store.verify_ledger()


def test_api_keys_roles(store):
    o = store.create_org("x")
    key = store.issue_key(o, "reviewer")
    assert store.authenticate(key)["role"] == "reviewer"
    assert store.authenticate("wrong") is None
    with pytest.raises(ValueError):
        store.issue_key(o, "superuser")


def test_worker_job(store):
    o = store.create_org("x")
    store.add_beneficiary(o, "1", "محمد علي حسن", 1980)
    store.enqueue("dedupe", {})
    result = store.run_next_job()
    assert result["status"] == "done"
    assert store.run_next_job() is None


def test_http_api_end_to_end(tmp_path):
    from http.server import ThreadingHTTPServer
    from silsila.server import make_handler
    store = Store(tmp_path / "api.db")
    org = store.create_org("api-org")
    key = store.issue_key(org, "admin")
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(store))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def call(method, path, body=None, auth=True):
        req = urllib.request.Request(
            base + path, method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json",
                     **({"Authorization": f"Bearer {key}"} if auth else {})})
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.load(r)

    assert call("GET", "/health", auth=False)[1]["status"] == "ok"
    status, created = call("POST", "/beneficiaries",
                           {"external_id": "1", "name": "أحمد محمد الحداد",
                            "birth_year": 1990})
    assert status == 201 and created["id"]
    assert call("GET", "/stats")[1]["beneficiaries"] == 1
    with pytest.raises(urllib.error.HTTPError):
        call("GET", "/stats", auth=False)
    server.shutdown()


def test_cross_script_match_reviews_or_links():
    s = score_pair(Record("محمد أحمد الشريف"), Record("Mohamed Ahmed El-Sherif"))
    assert s.band in ("link", "review") and s.chain_score > 0.7
    s2 = score_pair(Record("خالد حسيني"), Record("Khaled Hosseini"))
    assert s2.band in ("link", "review")


def test_cross_script_ambiguous_ism_never_auto_links():
    # محمد/محمود share the cross-script skeleton mhmd: name-only must review.
    s = score_pair(Record("محمد أحمد الشريف"), Record("Mahmoud Ahmed El-Sherif"))
    assert s.band != "link"
    s = score_pair(Record("حسن علي الحربي"), Record("Hussein Ali Al-Harbi"))
    assert s.band != "link"


def test_cross_script_blocking_and_clk():
    a, b = parse_name("محمد أحمد الشريف"), parse_name("Mohamed Ahmed El-Sherif")
    assert blocking_keys(a) & blocking_keys(b)
    secret = b"test-secret"
    same = dice(encode(Record("محمد أحمد الشريف"), secret),
                encode(Record("Mohamed Ahmed El-Sherif"), secret))
    diff = dice(encode(Record("محمد أحمد الشريف"), secret),
                encode(Record("Fatima Zahra Benali"), secret))
    assert same > diff


def test_cluster_merge_is_transitive(store):
    orgs = [store.create_org(f"o{i}") for i in range(4)]
    ids = [store.add_beneficiary(o, f"e{i}", "محمد أحمد الشريف", 1990)
           for i, o in enumerate(orgs)]
    store.find_candidates()
    queue = {(q["left_id"], q["right_id"]): q["id"]
             for q in store.review_queue()}
    for x, y in [(1, 2), (0, 1), (2, 3)]:   # order that split pre-0.2.0
        store.decide_review(queue[tuple(sorted((ids[x], ids[y])))],
                            "confirmed_duplicate", "tester")
    assert len({r["cluster_id"] for r in store.beneficiaries()}) == 1
    warnings = sum(bool(store.record_distribution(
        bid, orgs[i], "food", 50, "USD", "2026-12")["overlap_warning"])
        for i, bid in enumerate(ids))
    assert warnings == 3


def test_equivalent_field_encodings_agree():
    n = "محمد أحمد علي الحداد"
    r = score_pair(Record(n, 1990, "M", "Sanaa"),
                   Record(n, "1990", "ذكر", " sanaa "))
    assert r.evidence["sex"] == 0.3 and r.evidence["district"] == 0.7
    assert r.evidence["birth_year"] == 2.4 and r.band == "link"


def test_true_field_mismatch_still_penalised():
    n = "محمد أحمد علي الحداد"
    r = score_pair(Record(n, 1990, "M", "Sanaa"), Record(n, 1990, "F", "Aden"))
    assert r.evidence["sex"] == -3.2 and r.evidence["district"] == -0.7


def test_unknown_fields_are_missing_not_mismatch():
    n = "محمد أحمد علي الحداد"
    r = score_pair(Record(n, "abc", "X", ""), Record(n, 1800, "?", None))
    assert "sex" not in r.evidence and "birth_year" not in r.evidence


def test_reimport_applies_phone_household_correction(tmp_path):
    store = Store(tmp_path / "t.db"); org = store.create_org("A")
    store.add_beneficiary(org, "1", "محمد أحمد علي الحداد", 1990, "M",
                          "صنعاء", "phoneOLD", "hhOLD")
    store.add_beneficiary(org, "1", "محمد أحمد علي الحداد", 1990, "M",
                          "صنعاء", "phoneNEW", "hhNEW")
    row = store.beneficiaries(org)[0]
    assert row["phone_hash"] == "phoneNEW" and row["household_id"] == "hhNEW"
    # omission on re-import preserves, never wipes
    store.add_beneficiary(org, "1", "محمد أحمد علي الحداد")
    row = store.beneficiaries(org)[0]
    assert row["phone_hash"] == "phoneNEW" and row["birth_year"] == 1990


def test_rededupe_withdraws_corrected_pair_and_skips_decided(tmp_path):
    store = Store(tmp_path / "t.db")
    a, b = store.create_org("A"), store.create_org("B")
    name = "محمد أحمد علي الحداد"
    store.add_beneficiary(a, "1", name, 1990, "M", "صنعاء")
    store.add_beneficiary(b, "1", name, 1990, "M", "صنعاء")
    assert len(store.find_candidates()) == 1
    store.add_beneficiary(b, "1", "خالد سعيد عمر النجار", 1975, "M", "عدن")
    assert store.find_candidates() == []
    assert store.review_queue() == []
    assert len(store.review_queue("withdrawn")) == 1
    # correction back revives the pair as pending
    store.add_beneficiary(b, "1", name, 1990, "M", "صنعاء")
    assert len(store.find_candidates()) == 1
    q = store.review_queue()[0]
    store.decide_review(q["id"], "confirmed_distinct", "tester")
    assert store.find_candidates() == []  # decided pairs are not new flags
    assert len(store.review_queue("confirmed_distinct")) == 1


def test_concurrent_distributions_never_fork_ledger(tmp_path):
    store = Store(tmp_path / "t.db")
    org = store.create_org("A")
    bid = store.add_beneficiary(org, "1", "محمد علي حسن")
    errors = []

    def work(n):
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
    assert errors == []
    assert store.stats()["distributions"] == 30
    assert store.verify_ledger()


def test_invalid_distributions_refused_by_name(tmp_path):
    store = Store(tmp_path / "t.db")
    org = store.create_org("A")
    bid = store.add_beneficiary(org, "1", "محمد علي حسن")
    bad = [((99999, org, "food", 100, "YER", "2026-01"), {}, "beneficiary_id"),
           ((bid, 99999, "food", 100, "YER", "2026-01"), {}, "org_id"),
           ((bid, org, "food", -5, "YER", "2026-01"), {}, "amount"),
           ((bid, org, "food", float("nan"), "YER", "2026-01"), {}, "amount"),
           ((bid, org, "", 100, "YER", "2026-01"), {}, "aid_type"),
           ((bid, org, "food", 100, "YER", " "), {}, "period"),
           ((bid, org, "food", 100, "YER", "2026-01"),
            {"review_id": 99999}, "review_id")]
    for args, kwargs, field in bad:
        with pytest.raises(ValueError, match=field):
            store.record_distribution(*args, **kwargs)
    assert store.stats()["distributions"] == 0
    ok = store.record_distribution(bid, org, "food", 100, "YER", "2026-01")
    assert ok["overlap_warning"] == [] and store.verify_ledger()
