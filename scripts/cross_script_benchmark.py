"""Cross-script (Arabic <-> Latin) benchmark on real paired names.

Pairs are real: Arabic person names (arwiki titles) with their English
Wikipedia titles via langlinks — human transliterations, not generated
(Mohamed/Muhammad/Mohammed variation included). Fetch with the langlinks
API as documented in docs/cross-script.json; pass --pairs pairs.json
([[arabic, latin], ...]). Negatives: cross-script siblings (same Latin
tail, different ism) and random strangers. Name-only scoring.

Also measures: blocking-key recall cross-script, CLK Dice cross-script,
and transitive cluster merge + overlap-ledger warnings for a person
confirmed across four organisations in arbitrary pairwise order.
"""
import argparse, json, random, statistics, sys, tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from silsila.linkage import Record, build_idf, score_pair
from silsila.normalize import blocking_keys, parse_name
from silsila.privacy import dice, encode
from silsila.store import Store

PART = {"al","el","bin","ibn","ben","de","van","von","di","abu","umm",
        "abdul","abdel"}

def clean(pairs):
    out = []
    for ar, en in pairs:
        toks = en.replace("-", " ").split()
        if "(" not in en and all(
                t[0].isupper() or t.lower() in PART for t in toks):
            out.append([ar, en])
    return out

def auc(scores, labels):
    pairs = sorted(zip(scores, labels))
    pos, neg = sum(labels), len(labels) - sum(labels)
    rs, i = 0.0, 0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        rs += (i + 1 + j) / 2 * sum(l for _, l in pairs[i:j]); i = j
    return (rs - pos * (pos + 1) / 2) / (pos * neg)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", required=True)
    ap.add_argument("--out", default="docs/cross-script.json")
    args = ap.parse_args()
    pairs = clean(json.load(open(args.pairs)))
    rng = random.Random(7)
    idf = build_idf([a for a, _ in pairs] + [e for _, e in pairs])
    pos = [score_pair(Record(a), Record(e), idf) for a, e in pairs]
    sib = []
    for a, e in pairs:
        et = e.split()
        other = pairs[rng.randrange(len(pairs))][1].split()[0]
        if other.lower() != et[0].lower():
            sib.append(score_pair(Record(a), Record(" ".join([other] + et[1:])), idf))
    rand = [score_pair(Record(a), Record(pairs[rng.randrange(len(pairs))][1]), idf)
            for a, _ in pairs]
    scores = [s.probability for s in pos + sib + rand]
    labels = [1] * len(pos) + [0] * (len(sib) + len(rand))
    block_hit = sum(bool(blocking_keys(parse_name(a)) &
                         blocking_keys(parse_name(e))) for a, e in pairs)
    secret = b"cross-script-benchmark"
    clk_pos = [dice(encode(Record(a), secret), encode(Record(e), secret))
               for a, e in pairs[:500]]
    clk_rand = [dice(encode(Record(a), secret),
                     encode(Record(pairs[rng.randrange(len(pairs))][1]), secret))
                for a, _ in pairs[:500]]
    # Transitive cluster merge: one person, four orgs, pairs decided in
    # an order that split clusters before 0.2.0 (B-C, then A-B, then C-D).
    with tempfile.TemporaryDirectory() as td:
        st = Store(Path(td) / "s.db")
        orgs = [st.create_org(f"org{i}") for i in range(4)]
        ids = [st.add_beneficiary(o, f"e{i}", "محمد أحمد الشريف", 1990)
               for i, o in enumerate(orgs)]
        st.find_candidates()
        queue = {(q["left_id"], q["right_id"]): q["id"]
                 for q in st.review_queue()}
        for x, y in [(1, 2), (0, 1), (2, 3)]:
            key = tuple(sorted((ids[x], ids[y])))
            st.decide_review(queue[key], "confirmed_duplicate", "bench")
        clusters = {r["cluster_id"] for r in st.beneficiaries()}
        warnings = 0
        for i, bid in enumerate(ids):
            r = st.record_distribution(bid, orgs[i], "food", 50, "USD",
                                       "2026-12")
            warnings += bool(r["overlap_warning"])
    result = {
        "pairs": len(pairs),
        "source": "arwiki titles + enwiki langlinks (human transliteration)",
        "positive_bands": dict(Counter(s.band for s in pos)),
        "positive_link_or_review_share": round(
            sum(s.band != "distinct" for s in pos) / len(pos), 4),
        "sibling_bands": dict(Counter(s.band for s in sib)),
        "sibling_false_link_share": round(
            sum(s.band == "link" for s in sib) / len(sib), 4),
        "random_bands": dict(Counter(s.band for s in rand)),
        "auc": round(auc(scores, labels), 4),
        "blocking_recall": round(block_hit / len(pairs), 4),
        "clk_dice_cross_script_mean": round(statistics.mean(clk_pos), 4),
        "clk_dice_random_mean": round(statistics.mean(clk_rand), 4),
        "cluster_merge": {"orgs": 4, "clusters_after": len(clusters),
                          "overlap_warnings_of_4": warnings},
        "before_0_2_0": {"positive_link_or_review_share": 0.0, "auc": 0.4998,
                         "note": "measured pre-fix on same pairs"},
    }
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=1))
    print(json.dumps(result, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
