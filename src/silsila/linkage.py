"""SILSILA — Skeleton-Indexed Linkage with Sibling Inhibition and Ledger Audit.

Original algorithm by Sharif Ahmed Mohammed Musaed AL-MAHMODI (AI-assisted;
see docs/algorithms.md for provenance, prior art and the defence summary).

Why ready-made matchers fail on Arabic beneficiary registries:
1. A name is a patronymic *chain*; middle tokens are routinely omitted,
   so token-set and full-string distances both misjudge.
2. Siblings share the whole chain except the ism — the highest-similarity
   non-matches in the registry are brothers, and merging them denies aid
   to a real person. Generic matchers have no concept of this.
3. Common tokens (محمد، عبد الله) agree by chance constantly; rare nisba
   agreement is worth far more. Weights must come from registry frequency.

SILSILA = Arabic-aware token distance (dot/dialect confusables priced
below arbitrary substitutions) + chain alignment (Needleman–Wunsch over
tokens, cheap middle gaps, expensive ism/nisba gaps) + IDF token weights
+ sibling inhibition + Fellegi–Sunter log-odds field evidence, calibrated
to a probability with three bands: link / human review / distinct.
It never auto-denies aid; overlap flags go to a person (see store.py).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .normalize import (COMMON_CROSS, COMMON_TOKENS, NameChain, canon_birth_year,
                        canon_district, canon_sex, cross_skeleton,
                        is_arabic, parse_name, skeleton)

# Letters confused in handwriting/typing (dot groups) and across dialects.
_CONFUSABLE = [set("بتثني"), set("جحخ"), set("دذ"), set("رز"), set("سش"),
               set("صض"), set("طظ"), set("عغ"), set("فق"), set("سص"),
               set("تط"), set("دض"), set("ذزظ"), set("حه"), set("قك"),
               set("جق"), set("ثس"), set("ذد")]


def _sub_cost(a: str, b: str) -> float:
    if a == b:
        return 0.0
    for group in _CONFUSABLE:
        if a in group and b in group:
            return 0.35
    return 1.0


def token_distance(a: str, b: str) -> float:
    """Damerau–Levenshtein with Arabic confusable substitution costs."""
    la, lb = len(a), len(b)
    if not la or not lb:
        return float(max(la, lb))
    prev2: list[float] | None = None
    prev = [float(j) for j in range(lb + 1)]
    for i in range(1, la + 1):
        cur = [float(i)] + [0.0] * lb
        for j in range(1, lb + 1):
            cur[j] = min(prev[j] + 1.0, cur[j - 1] + 1.0,
                         prev[j - 1] + _sub_cost(a[i - 1], b[j - 1]))
            if (i > 1 and j > 1 and a[i - 1] == b[j - 2]
                    and a[i - 2] == b[j - 1]):
                cur[j] = min(cur[j], prev2[j - 2] + 0.6)  # transposition
        prev2, prev = prev, cur
    return prev[lb]


# Latin-spelling confusables on cross-script skeletons (ج g/j, ق q/k/g,
# خ kh/h, ش sh/s, ث th/s/t, ذ dh/z/d, ف f/v, ب b/p).
_CROSS_CONFUSABLE = [set("jg"), set("qkg"), set("xh"), set("cs"), set("sz"),
                     set("fv"), set("bp"), set("td"), set("dz")]


def _cross_distance(a: str, b: str) -> float:
    la, lb = len(a), len(b)
    cheap = lambda ch: 0.4 if ch in "yhwl" else 0.6 if ch == "q" else 1.0
    prev = [0.0]
    for ch in b:
        prev.append(prev[-1] + cheap(ch))
    for i in range(1, la + 1):
        cur = [prev[0] + cheap(a[i - 1])] + [0.0] * lb
        for j in range(1, lb + 1):
            x, y = a[i - 1], b[j - 1]
            cost = 0.0 if x == y else 0.35 if any(
                x in g and y in g for g in _CROSS_CONFUSABLE) else 1.0
            # ي/ح/و surface as y/i, h or nothing across scripts: cheap indel.
            indel_y, indel_x = cheap(y), cheap(x)
            cur[j] = min(prev[j] + indel_x, cur[j - 1] + indel_y,
                         prev[j - 1] + cost)
        prev = cur
    return prev[lb]


# Cross-script skeletons collide on real distinct isms (محمد/محمود both
# mhmd, حسن/حسين both hsn), so skeleton agreement is strong but never
# decisive: cap below the review-guard threshold so a name-only
# cross-script pair lands in human review; birth year/phone can lift it.
CROSS_SCRIPT_CAP = 0.89


def token_similarity(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if is_arabic(a) != is_arabic(b) or not is_arabic(a):
        sa, sb = cross_skeleton(a), cross_skeleton(b)
        if sa and sb:
            sim = 1.0 - _cross_distance(sa, sb) / max(len(sa), len(sb))
            if is_arabic(a) != is_arabic(b):
                return max(0.0, min(CROSS_SCRIPT_CAP, sim))
            # Latin-Latin respelling (Mohammed/Muhammad): skeleton boost,
            # same cap — Mahmoud/Mohammed must not auto-link either.
            raw = max(0.0, 1.0 - token_distance(a, b) / max(len(a), len(b)))
            return max(raw, min(CROSS_SCRIPT_CAP, sim))
    if skeleton(a) == skeleton(b):
        return max(0.92, 1.0 - token_distance(a, b) / max(len(a), len(b)))
    return max(0.0, 1.0 - token_distance(a, b) / max(len(a), len(b)))


def plain_levenshtein_similarity(a: str, b: str) -> float:
    """Unadapted baseline (unit costs, no folding) for before/after tables."""
    la, lb = len(a), len(b)
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        for j in range(1, lb + 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1,
                         prev[j - 1] + (a[i - 1] != b[j - 1]))
        prev = cur
    return 1.0 - prev[lb] / max(la, lb, 1)


@dataclass
class Record:
    name: str
    birth_year: int | None = None
    sex: str | None = None
    district: str | None = None
    phone_hash: str | None = None
    household_id: str | None = None
    chain: NameChain = field(init=False)

    def __post_init__(self) -> None:
        self.chain = parse_name(self.name)
        # Equivalent field encodings from different registries must agree;
        # unknown/implausible values become missing, never mismatch/crash.
        self.birth_year = canon_birth_year(self.birth_year)
        self.sex = canon_sex(self.sex)
        self.district = canon_district(self.district)


@dataclass
class LinkScore:
    probability: float
    band: str                 # "link" | "review" | "distinct"
    chain_score: float        # 0..1 aligned-chain similarity
    ism_similarity: float
    sibling_pattern: bool
    evidence: dict[str, float]


def _idf_weight(token: str, idf: dict[str, float] | None) -> float:
    if idf and token in idf:
        return max(0.35, min(2.2, idf[token]))
    if token in COMMON_TOKENS or cross_skeleton(token) in COMMON_CROSS:
        return 0.45
    return 1.0


def align_chains(a: NameChain, b: NameChain,
                 idf: dict[str, float] | None = None) -> tuple[float, float, float]:
    """Needleman–Wunsch over chain tokens. Returns (score, ism_sim, weight).

    Gap cost depends on position: omitting a middle nasab token is routine
    in registries (cheap); losing the ism or nisba is not (expensive).
    """
    A, B = a.tokens, b.tokens
    if not A or not B:
        return 0.0, 0.0, 0.0

    def gap(seq_len: int, idx: int) -> float:
        return 0.25 if 0 < idx < seq_len - 1 else 0.85

    wa = [_idf_weight(t, idf) for t in A]
    wb = [_idf_weight(t, idf) for t in B]
    sim = [[token_similarity(x, y) for y in B] for x in A]
    # DP maximising weighted similarity minus gap costs.
    NEG = -1e9
    dp = [[NEG] * (len(B) + 1) for _ in range(len(A) + 1)]
    dp[0][0] = 0.0
    for i in range(1, len(A) + 1):
        dp[i][0] = dp[i - 1][0] - gap(len(A), i - 1) * wa[i - 1]
    for j in range(1, len(B) + 1):
        dp[0][j] = dp[0][j - 1] - gap(len(B), j - 1) * wb[j - 1]
    for i in range(1, len(A) + 1):
        for j in range(1, len(B) + 1):
            w = (wa[i - 1] + wb[j - 1]) / 2
            # Reward similarity, penalise forcing unlike tokens together.
            match = dp[i - 1][j - 1] + w * (sim[i - 1][j - 1]
                                            - 0.45 * (1 - sim[i - 1][j - 1]))
            dp[i][j] = max(match,
                           dp[i - 1][j] - gap(len(A), i - 1) * wa[i - 1],
                           dp[i][j - 1] - gap(len(B), j - 1) * wb[j - 1])
    denom = (sum(wa) + sum(wb)) / 2
    score = max(0.0, min(1.0, dp[len(A)][len(B)] / denom))
    ism_sim = sim[0][0]
    # Ism may align to a later token when a kunya/title shifted the chain;
    # credit the best ism pairing but keep raw ism_sim for sibling logic.
    return score, ism_sim, denom


# Platt calibration fitted on the benchmark train split (scripts/benchmark.py
# refits and prints; values below are the shipped fit, see evaluation.json).
_CAL_A, _CAL_B = 1.0, -2.2
LINK_THRESHOLD = 0.97
REVIEW_THRESHOLD = 0.30


def score_pair(a: Record, b: Record,
               idf: dict[str, float] | None = None) -> LinkScore:
    chain_score, ism_sim, chain_weight = align_chains(a.chain, b.chain, idf)
    ev: dict[str, float] = {}
    # Fellegi–Sunter-style log-odds evidence.
    # Specificity: agreeing on a short common chain (محمد أحمد) is weak
    # evidence no matter how perfect the string match; scale by weight.
    specificity = max(0.4, min(1.0, chain_weight / 3.0))
    ev["chain"] = (chain_score - 0.45) * 12.0 * specificity
    # Sibling inhibition: chains agree everywhere except the ism.
    tail_a, tail_b = a.chain.tokens[1:], b.chain.tokens[1:]
    tail_sim = 0.0
    if tail_a and tail_b:
        tail_sim, _, _ = align_chains(
            NameChain("", tail_a, (), ()), NameChain("", tail_b, (), ()), idf)
    # Cross-script calibration (fitted on the 2,881 real ar/en pairs in
    # docs/cross-script.json): the 0.89 token cap compresses chain_score,
    # so whole-chain skeleton agreement is stronger evidence than the
    # Arabic-fitted chain term credits. Sibling guard below still caps
    # name-only cross-script pairs at review.
    if (a.chain.ism and b.chain.ism
            and is_arabic(a.chain.ism) != is_arabic(b.chain.ism)
            and cross_skeleton(a.chain.ism) == cross_skeleton(b.chain.ism)
            and chain_score >= 0.55):
        ev["cross_script_ism"] = 2.2
    sibling = ism_sim < 0.72 and tail_sim > 0.78 and len(tail_a) >= 1
    # Omission is not siblinghood: if the shorter chain is a subsequence
    # of the longer (ism or nasab dropped on one list), the tail agreement
    # is identity evidence, not a brother pattern.
    short, long_ = sorted((a.chain.tokens, b.chain.tokens), key=len)
    if len(long_) > len(short) >= 2:
        it = iter(long_)
        if all(any(token_similarity(x, y) >= 0.8 for y in it)
               for x in short):
            sibling = False
            ev["chain_subsequence"] = 3.0
    # Surname-first lists (Amin Abdel Rahman): reversed chain agreement.
    if len(a.chain.tokens) >= 2 and len(b.chain.tokens) >= 2 and all(
            token_similarity(x, y) >= 0.8 for x, y in zip(
                a.chain.tokens, reversed(b.chain.tokens))):
        sibling = False
        ev["chain_reversed"] = 2.0
    if sibling:
        ev["sibling_inhibition"] = -6.5
    if a.chain.kunya and b.chain.kunya:
        same = (cross_skeleton(a.chain.kunya[-1])
                == cross_skeleton(b.chain.kunya[-1]))
        ev["kunya"] = 1.2 if same else -0.4
    if a.birth_year and b.birth_year:
        d = abs(a.birth_year - b.birth_year)
        ev["birth_year"] = (2.4 if d == 0 else 0.9 if d == 1
                            else -0.6 if d == 2 else -2.8)
    if a.sex and b.sex:
        ev["sex"] = 0.3 if a.sex == b.sex else -3.2
    if a.district and b.district:
        ev["district"] = 0.7 if a.district == b.district else -0.7
    if a.phone_hash and b.phone_hash:
        # Shared household phones are common: strong, never decisive alone.
        ev["phone"] = 3.0 if a.phone_hash == b.phone_hash else -0.3
    if a.household_id and b.household_id and a.household_id == b.household_id:
        ev["same_household"] = -1.5 if sibling else 0.8
    log_odds = sum(ev.values())
    prob = 1.0 / (1.0 + math.exp(-(_CAL_A * log_odds + _CAL_B)))
    if sibling:
        prob = min(prob, 0.22)
    if (tail_sim > 0.85 and ism_sim < 0.90
            and a.chain.ism != b.chain.ism and "birth_year" not in ev):
        # Similar-but-different ism over an identical tail (محمد/محمود):
        # brother or typo is undecidable from names alone -> human review.
        prob = min(prob, 0.96)
    if chain_weight < 1.2 and "birth_year" not in ev and "phone" not in ev:
        prob = min(prob, 0.90)  # short common name alone never auto-links
    band = ("link" if prob >= LINK_THRESHOLD
            else "review" if prob >= REVIEW_THRESHOLD else "distinct")
    return LinkScore(prob, band, chain_score, ism_sim, sibling, ev)


def build_idf(names: list[str]) -> dict[str, float]:
    """Registry-frequency token weights: rare-token agreement counts more."""
    from collections import Counter
    df: Counter[str] = Counter()
    for n in names:
        for t in set(parse_name(n).tokens):
            df[t] += 1
    total = max(len(names), 1)
    raw = {t: math.log((total + 1) / (c + 1)) for t, c in df.items()}
    if not raw:
        return {}
    peak = max(raw.values()) or 1.0
    return {t: 0.35 + 1.85 * (v / peak) for t, v in raw.items()}
