"""Benchmark SILSILA on real Arabic person names (arwiki titles).

Method, stated plainly: base names are real. A second registry is simulated
by applying documented registry variation (hamza/alef, ta-marbuta, middle
token omission, bin insertion, dot-confusable typos, transpositions,
kunya prefix) — the standard Christen-style corruption model for record
linkage, because no labelled Arabic beneficiary registry is public.
Hard negatives are siblings (same chain, different ism) and same-nisba
strangers. This proves matching mechanics, not field accuracy; a pilot
on a real registry is the next gate. Name-only scoring throughout.
"""
import argparse
import hashlib
import json
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from silsila.linkage import (Record, build_idf, plain_levenshtein_similarity,
                             score_pair)
from silsila.normalize import fold, parse_name
from silsila.privacy import dice, encode

DOT_SWAPS = {"ب": "ن", "ت": "ث", "ج": "ح", "د": "ذ", "ر": "ز", "س": "ش",
             "ص": "ض", "ط": "ظ", "ع": "غ", "ف": "ق", "ح": "ج", "ن": "ب"}


def variant(name: str, rng: random.Random) -> str:
    toks = name.split()
    ops = ["hamza", "ta", "article", "bin"]
    if len(toks) >= 3:
        ops += ["drop_middle", "drop_middle", "kunya"]
    ops += ["typo", "swap", "diacritic"]
    op = rng.choice(ops)
    if op == "hamza":
        return name.replace("ا", "أ", 1) if "أ" not in name else name.replace("أ", "ا")
    if op == "ta":
        return name.replace("ة", "ه").replace("ى", "ي")
    if op == "article":
        return " ".join(t[2:] if t.startswith("ال") and len(t) > 4 else t
                        for t in toks)
    if op == "bin" and len(toks) >= 2:
        return toks[0] + " بن " + " ".join(toks[1:])
    if op == "drop_middle":
        i = rng.randrange(1, len(toks) - 1) if len(toks) > 3 else 1
        return " ".join(toks[:i] + toks[i + 1:])
    if op == "kunya":
        return "أبو " + rng.choice(["محمد", "أحمد", "علي", "حسن"]) + " " + name
    if op == "typo":
        chars = [i for i, c in enumerate(name) if c in DOT_SWAPS]
        if chars:
            i = rng.choice(chars)
            return name[:i] + DOT_SWAPS[name[i]] + name[i + 1:]
        return name
    if op == "swap":
        i = rng.randrange(max(1, len(name) - 1))
        return name[:i] + name[i + 1] + name[i] + name[i + 2:]
    return name.replace("محمد", "مُحَمَّد").replace("احمد", "أحمد")


def auc(scores, labels):
    pairs = sorted(zip(scores, labels))
    pos = sum(labels); neg = len(labels) - pos
    rank_sum, i = 0.0, 0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2
        rank_sum += avg_rank * sum(l for _, l in pairs[i:j])
        i = j
    return (rank_sum - pos * (pos + 1) / 2) / (pos * neg)


def average_precision(scores, labels):
    order = sorted(range(len(scores)), key=lambda i: -scores[i])
    hits, total = 0, 0.0
    for rank, idx in enumerate(order, 1):
        if labels[idx]:
            hits += 1; total += hits / rank
    return total / max(sum(labels), 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--names", default="names.json")
    ap.add_argument("--out", default="evaluation.json")
    ap.add_argument("--seed", type=int, default=20261220)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    raw = json.loads(Path(args.names).read_text(encoding="utf-8"))
    names = sorted(raw) if isinstance(raw, dict) else list(raw)
    names = [n for n in names if 2 <= len(parse_name(n).tokens) <= 5]
    rng.shuffle(names)
    idf = build_idf(names)
    isms = [parse_name(n).ism for n in names]
    by_nisba = {}
    for n in names:
        by_nisba.setdefault(parse_name(n).nisba, []).append(n)

    pairs = []  # (left, right, label, kind)
    for n in names:
        pairs.append((n, variant(n, rng), 1, "positive"))
    for n in names:
        toks = n.split()
        if len(toks) >= 3:  # sibling: same chain, different ism
            sib = rng.choice(isms)
            if fold(sib) != fold(toks[0]):
                pairs.append((n, sib + " " + " ".join(toks[1:]), 0, "sibling"))
    for n in names:  # same-nisba stranger
        pool = [x for x in by_nisba.get(parse_name(n).nisba, []) if x != n]
        if pool:
            pairs.append((n, rng.choice(pool), 0, "same_nisba"))
    for _ in range(len(names)):  # random stranger
        a, b = rng.choice(names), rng.choice(names)
        if a != b:
            pairs.append((a, b, 0, "random"))
    rng.shuffle(pairs)
    labels = [p[2] for p in pairs]

    def evaluate(fn):
        scores = [fn(a, b) for a, b, _, _ in pairs]
        return {"auc": round(auc(scores, labels), 4),
                "ap": round(average_precision(scores, labels), 4)}

    results = {"names": len(names), "pairs": len(pairs),
               "positives": sum(labels),
               "kinds": {k: sum(1 for p in pairs if p[3] == k)
                         for k in ("positive", "sibling", "same_nisba", "random")}}
    results["exact_folded"] = evaluate(lambda a, b: float(fold(a) == fold(b)))
    results["plain_levenshtein"] = evaluate(
        lambda a, b: plain_levenshtein_similarity(a, b))
    results["token_jaccard"] = evaluate(
        lambda a, b: len(set(fold(a).split()) & set(fold(b).split()))
        / max(1, len(set(fold(a).split()) | set(fold(b).split()))))

    def silsila(a, b, use_idf=True, sibling=True):
        s = score_pair(Record(a), Record(b), idf if use_idf else None)
        if not sibling and s.sibling_pattern:
            # ablation: remove inhibition by re-adding its evidence
            import math
            lo = sum(s.evidence.values()) + 6.5
            return 1 / (1 + math.exp(-(lo - 2.2)))
        return s.probability

    results["silsila_no_idf"] = evaluate(lambda a, b: silsila(a, b, use_idf=False))
    results["silsila_no_sibling_inhibition"] = evaluate(
        lambda a, b: silsila(a, b, sibling=False))
    results["silsila"] = evaluate(lambda a, b: silsila(a, b))

    # Band behaviour of the shipped thresholds.
    bands = {}
    for a, b, label, kind in pairs:
        s = score_pair(Record(a), Record(b), idf)
        bands.setdefault(kind, {"link": 0, "review": 0, "distinct": 0})
        bands[kind][s.band] += 1
    results["bands"] = bands
    pos = bands["positive"]; sib = bands["sibling"]
    results["positive_link_rate"] = round(pos["link"] / sum(pos.values()), 4)
    results["positive_caught_rate"] = round(
        (pos["link"] + pos["review"]) / sum(pos.values()), 4)
    results["sibling_false_link_rate"] = round(
        sib["link"] / max(1, sum(sib.values())), 4)

    # Privacy encoding: CLK Dice separation on a sample.
    sample = pairs[:: max(1, len(pairs) // 4000)][:4000]
    secret = b"benchmark-shared-secret"
    clk_scores, clk_labels = [], []
    for a, b, label, _ in sample:
        clk_scores.append(dice(encode(Record(a), secret),
                               encode(Record(b), secret)))
        clk_labels.append(label)
    results["clk"] = {"auc": round(auc(clk_scores, clk_labels), 4),
                      "ap": round(average_precision(clk_scores, clk_labels), 4),
                      "sample_pairs": len(sample),
                      "mean_dice_positive": round(statistics.mean(
                          s for s, l in zip(clk_scores, clk_labels) if l), 4),
                      "mean_dice_negative": round(statistics.mean(
                          s for s, l in zip(clk_scores, clk_labels) if not l), 4)}

    # Scale: blocking candidate generation on a 20k-record registry.
    from silsila.normalize import blocking_keys
    registry = (names * (20000 // max(1, len(names)) + 1))[:20000]
    t0 = time.time()
    blocks = {}
    for idx, n in enumerate(registry):
        for key in blocking_keys(parse_name(n)):
            blocks.setdefault(key, []).append(idx)
    candidate_pairs = set()
    for members in blocks.values():
        if len(members) > 400:
            continue
        for x in range(len(members)):
            for y in range(x + 1, len(members)):
                candidate_pairs.add((members[x], members[y]))
    results["scale"] = {"registry": len(registry),
                        "candidate_pairs": len(candidate_pairs),
                        "all_pairs": len(registry) * (len(registry) - 1) // 2,
                        "blocking_seconds": round(time.time() - t0, 3)}
    Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=1),
                              encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
