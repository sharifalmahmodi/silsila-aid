"""Arabic personal-name normalisation, token roles and consonant skeletons.

Arabic names are chains (ism, nasab, nisba, kunya), not given+family pairs.
Orthographic variation that carries no identity signal in registries —
hamza carriers, alef forms, ta marbuta/ha, alef maqsura/ya, diacritics,
tatweel, the definite article, bin/ibn spelling — is folded here, once,
so every downstream layer (blocking, scoring, privacy encoding) agrees.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_DIACRITICS = re.compile(r"[\u064b-\u065f\u0670\u0640]")
_FOLD = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
    "ؤ": "و", "ئ": "ي", "ء": "",
    "ة": "ه", "ى": "ي",
    "ﷲ": "الله",
})
# Tokens that structure a chain but rarely discriminate identity.
_CONNECTORS = {"بن", "ابن", "بنت", "ابنة", "ابنه", "آل", "ال",
               "bin", "ibn", "ben", "bint", "bani", "banu", "ait", "al",
               "el", "az", "as", "ad",
               "ar", "at", "an", "ash", "adh", "ath"}
_KUNYA_HEADS = {"ابو", "أبو", "ام", "أم", "ابا", "ابي", "abu", "abou", "abo", "umm", "um"}
_LATIN_ABD = {"abd", "abdul", "abdel", "abdal", "abdul-", "abdel-"}
_TITLES = {"الدكتور", "دكتور", "الاستاذ", "استاذ", "الشيخ", "شيخ", "الحاج", "حاج",
           "المهندس", "مهندس", "السيد", "سيده", "السيدة", "الامير",
           "الملك", "ملك", "السلطان", "سلطان", "الاستاذه", "الدكتوره",
           "باشا", "بك", "بيك", "sheikh", "hajj", "haji", "haj", "ustadh", "dr",
           "doctor", "mr", "mrs", "pasha", "basha", "bey", "bek", "effendi",
           "prince", "princess", "king", "sultan", "pacha"}
# Very common chain tokens: agreeing on them is weak evidence (IDF handles
# this quantitatively when a registry is available; this is the prior).
COMMON_TOKENS = {"محمد", "احمد", "علي", "عبد", "الله", "حسن", "حسين", "خالد",
                 "سعيد", "عمر", "يوسف", "ابراهيم", "سالم", "ناصر", "فاطمه",
                 "مريم", "خديجه", "عائشه", "نور", "الدين", "عبدالله", "عبدالرحمن"}


def fold(text: str) -> str:
    """Fold orthographic variants; keep letters that distinguish names."""
    text = unicodedata.normalize("NFKC", text or "")
    text = "".join(ch for ch in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(ch))
    text = _DIACRITICS.sub("", text)
    text = text.translate(_FOLD)
    text = text.replace("'", "").replace("\u2019", "")
    text = re.sub(r"[^\u0600-\u06FFa-zA-Z0-9\s\-]", " ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def _strip_article(token: str) -> str:
    if token.startswith("ال") and len(token) > 4:
        return token[2:]
    return token


@dataclass(frozen=True)
class NameChain:
    raw: str
    tokens: tuple[str, ...]          # identity-bearing tokens, order kept
    kunya: tuple[str, ...]           # e.g. (ابو, محمد) when present
    dropped: tuple[str, ...]         # titles/connectors removed

    @property
    def ism(self) -> str:
        return self.tokens[0] if self.tokens else ""

    @property
    def nisba(self) -> str:
        return self.tokens[-1] if len(self.tokens) > 1 else ""

    @property
    def nasab(self) -> tuple[str, ...]:
        return self.tokens[1:-1] if len(self.tokens) > 2 else ()


def parse_name(raw: str) -> NameChain:
    folded = fold(raw)
    parts = [p for p in re.split(r"[\s\-]+", folded) if p]
    tokens: list[str] = []
    kunya: list[str] = []
    dropped: list[str] = []
    i = 0
    while i < len(parts):
        tok = parts[i]
        if tok in _TITLES or (len(tok) == 1 and tok.isalpha()):
            dropped.append(tok); i += 1; continue   # title / initial
        if tok in _KUNYA_HEADS and i + 1 < len(parts):
            kunya = [fold(tok), _strip_article(parts[i + 1])]
            dropped.extend(parts[i:i + 2]); i += 2; continue
        if tok in _CONNECTORS:
            dropped.append(tok); i += 1; continue
        # Abdul Rahman / Abdel Rahman written split vs joined
        if tok in _LATIN_ABD and i + 1 < len(parts):
            nxt = parts[i + 1]
            if nxt in ("al", "el") and i + 2 < len(parts):
                nxt = parts[i + 2]; i += 1
            # seam vowel stops abd+hafiz forming a false dh digraph
            tokens.append("abd" + ("a" if nxt.startswith("h") else "") + nxt)
            i += 2; continue
        # عبد الله / عبد الرحمن written split vs joined
        if tok == "عبد" and i + 1 < len(parts):
            tokens.append("عبد" + _strip_article(parts[i + 1])); i += 2; continue
        if tok.startswith(("abou", "abu")) and len(tok) >= 7 and not kunya:
            rest = tok[4:] if tok.startswith("abou") else tok[3:]
            kunya = ["abu", rest[2:] if rest[:2] in ("el", "al") else rest]
            dropped.append(tok); i += 1; continue
        if tok.startswith("ابو") and len(tok) > 4 and not kunya:
            kunya = ["ابو", tok[3:]]; dropped.append(tok); i += 1; continue
        if (tok.startswith(("ben", "bin")) and len(tok) >= 7
                and not tok.startswith(("benia", "benja", "benit"))
                and (tok[3] not in "aeiou" or len(tok) >= 9)):
            dropped.append(tok[:3]); tokens.append(tok[3:]); i += 1; continue
        if tok in ("ba", "bou", "بو") and i + 1 < len(parts):
            tokens.append(tok + parts[i + 1]); i += 2; continue
        if tok.endswith("الله") and len(tok) > 5 and tok != "عبدالله":
            tokens.extend([tok[:-4], "الله"]); i += 1; continue
        for suf in ("eddine", "uddin", "eddin", "addin", "edine"):
            if tok.endswith(suf) and len(tok) > len(suf) + 2:
                tokens.extend([tok[:-len(suf)], "deen"]); i += 1
                break
        else:
            if tok.endswith("allah") and len(tok) > 6:
                tokens.extend([tok[:-5], "allah"]); i += 1; continue
            tokens.append(_strip_article(tok)); i += 1
            continue
        continue
    return NameChain(raw=raw, tokens=tuple(tokens),
                     kunya=tuple(kunya), dropped=tuple(dropped))


_VOWELISH = set("اوي")


def skeleton(token: str) -> str:
    """Consonant skeleton: drop long-vowel carriers except word-initial.

    محمد -> محمد, احمد -> حمد (initial alef kept as ا? no: dropped carriers
    are medial/final, initial ا is kept to separate احمد from حمد).
    فاطمه -> فطمه, يوسف -> يسف. Stable under most registry respellings.
    """
    if len(token) <= 2:
        return token
    out = [token[0]]
    for ch in token[1:]:
        if ch not in _VOWELISH:
            out.append(ch)
    return "".join(out) if len(out) > 1 else token


def chain_skeleton(chain: NameChain) -> tuple[str, ...]:
    return tuple(skeleton(t) for t in chain.tokens)


def blocking_keys(chain: NameChain, birth_year: int | None = None) -> set[str]:
    """Cheap candidate-generation keys; recall-oriented, precision is
    the scorer's job. Multiple keys because any single field may be wrong."""
    keys: set[str] = set()
    sk = chain_skeleton(chain)
    if sk:
        keys.add("ism:" + sk[0])
        keys.add("nisba:" + sk[-1])
        if len(sk) > 1:
            keys.add("pair:" + sk[0] + "|" + sk[-1])
            keys.add("nasab:" + "|".join(sk[1:]))
    xsk = tuple(cross_skeleton(t) for t in chain.tokens)
    if xsk and xsk[0]:
        keys.add("xism:" + xsk[0])
        keys.add("xnisba:" + xsk[-1])
        if len(xsk) > 1:
            keys.add("xpair:" + xsk[0] + "|" + xsk[-1])
    if birth_year:
        keys.add(f"by:{birth_year}")
        if sk:
            keys.add(f"by-ism:{birth_year}|{sk[0]}")
    return keys


# --- cross-script (Arabic <-> Latin) consonant skeleton -------------------
# Beneficiary lists arrive in both scripts: agency/UN intake in Latin,
# local lists in Arabic. A token from either script reduces to the same
# consonant skeleton (محمد/Mohammed/Muhammad -> mhmd, خالد/Khaled -> xld,
# حسين/Hussein -> hsn). Vowels and script-specific spellings are dropped;
# the skeleton is deliberately lossy — محمد and محمود collide (mhmd) —
# so cross-script similarity is capped in linkage.py and name-only
# cross-script pairs land in human review, never auto-link.
_AR2LAT = {"ب": "b", "ت": "t", "ث": "s", "ج": "j", "ح": "h", "خ": "x",
           "د": "d", "ذ": "z", "ر": "r", "ز": "z", "س": "s", "ش": "c",
           "ص": "s", "ض": "d", "ط": "t", "ظ": "z", "ع": "", "غ": "g",
           "ف": "f", "ق": "q", "ك": "k", "ل": "l", "م": "m", "ن": "n",
           "ه": "h", "و": "w", "ي": "y", "ا": "", "پ": "p", "چ": "c",
           "ڤ": "v", "گ": "g"}
_LAT_DIGRAPHS = [("kh", "X"), ("sh", "C"), ("th", "S"), ("dh", "Z"),
                 ("gh", "G"), ("ph", "F"), ("ch", "C"), ("dj", "J"),
                 ("ou", "u"), ("oo", "u"), ("ee", "i"), ("ei", "i"),
                 ("ay", "y"), ("ey", "y"), ("aw", "w")]


def is_arabic(token: str) -> bool:
    return any("\u0600" <= ch <= "\u06ff" for ch in token)


def _canon_skeleton(s: str) -> str:
    s = re.sub(r"(.)\1+", r"\1", s)          # doubled letters
    if len(s) > 1:
        s = s[0] + s[1:].replace("w", "")     # medial و ~ ou/oo vowel
    if len(s) > 1:
        s = s[0] + s[1:].replace("y", "")     # medial/final ي ~ i/ee
    if s.endswith("h") and len(s) > 2:
        s = s[:-1]                            # ة/ah ending
    return re.sub(r"(.)\1+", r"\1", s)


def cross_skeleton(token: str) -> str:
    """Script-independent consonant skeleton of one name token."""
    tok = fold(token).split("-")[-1]
    if is_arabic(tok):
        tok = _strip_article(tok)
        return _canon_skeleton("".join(_AR2LAT.get(ch, "") for ch in tok))
    s = tok
    if s[:2] in ("el", "al") and len(s) >= 6:
        s = s[2:]                             # glued article (Elgarhi)
    for a, b in _LAT_DIGRAPHS:
        s = s.replace(a, b)
    s = re.sub(r"c(?=[eiy])", "s", s).replace("c", "k")
    s = re.sub(r"[aeiou]", "", s)
    return _canon_skeleton(s.lower())


COMMON_CROSS = {cross_skeleton(t) for t in COMMON_TOKENS}


# --- field canonicalisation (0.3.0) ---------------------------------------
# Registries encode the same fields differently per organisation: sex as
# M/male/ذكر, district with case/article/prefix variants, birth_year as a
# JSON/CSV string. Compared raw, equivalent encodings scored as mismatches
# (sex -3.2 log-odds) and a string year crashed scoring. Canonicalise once
# at the Record boundary; unknown/implausible values become missing, which
# the scorer already treats as no evidence — never as disagreement.
_SEX_CANON = {"m": "M", "male": "M", "man": "M", "ذكر": "M", "رجل": "M",
              "f": "F", "female": "F", "woman": "F", "انثي": "F",
              "أنثى": "F", "امراه": "F", "امرأة": "F"}
_DISTRICT_PREFIXES = {"مدينه", "محافظه", "مديريه", "city", "governorate"}


def canon_sex(value) -> str | None:
    if not isinstance(value, str):
        return None
    return _SEX_CANON.get(fold(value))


def canon_district(value) -> str | None:
    if not isinstance(value, str):
        return None
    toks = [t for t in fold(value).split() if t not in _DISTRICT_PREFIXES]
    toks = [_strip_article(t) if is_arabic(t) else t for t in toks]
    return " ".join(toks) or None


def canon_birth_year(value) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        year = int(float(value)) if isinstance(value, str) else int(value)
    except (TypeError, ValueError):
        return None
    from datetime import date
    return year if 1900 <= year <= date.today().year + 1 else None
