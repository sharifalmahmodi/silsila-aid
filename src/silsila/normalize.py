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
_CONNECTORS = {"بن", "ابن", "بنت", "ابنة", "ابنه", "آل", "ال"}
_KUNYA_HEADS = {"ابو", "أبو", "ام", "أم", "ابا", "ابي"}
_TITLES = {"الدكتور", "دكتور", "الاستاذ", "استاذ", "الشيخ", "شيخ", "الحاج", "حاج",
           "المهندس", "مهندس", "السيد", "سيده", "السيدة", "الامير", "امير",
           "الملك", "ملك", "السلطان", "سلطان", "الاستاذه", "الدكتوره"}
# Very common chain tokens: agreeing on them is weak evidence (IDF handles
# this quantitatively when a registry is available; this is the prior).
COMMON_TOKENS = {"محمد", "احمد", "علي", "عبد", "الله", "حسن", "حسين", "خالد",
                 "سعيد", "عمر", "يوسف", "ابراهيم", "سالم", "ناصر", "فاطمه",
                 "مريم", "خديجه", "عائشه", "نور", "الدين", "عبدالله", "عبدالرحمن"}


def fold(text: str) -> str:
    """Fold orthographic variants; keep letters that distinguish names."""
    text = unicodedata.normalize("NFKC", text or "")
    text = _DIACRITICS.sub("", text)
    text = text.translate(_FOLD)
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
        if tok in _TITLES:
            dropped.append(tok); i += 1; continue
        if tok in _KUNYA_HEADS and i + 1 < len(parts):
            kunya = [fold(tok), _strip_article(parts[i + 1])]
            dropped.extend(parts[i:i + 2]); i += 2; continue
        if tok in _CONNECTORS:
            dropped.append(tok); i += 1; continue
        # عبد الله / عبد الرحمن written split vs joined
        if tok == "عبد" and i + 1 < len(parts):
            tokens.append("عبد" + _strip_article(parts[i + 1])); i += 2; continue
        tokens.append(_strip_article(tok)); i += 1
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
    if birth_year:
        keys.add(f"by:{birth_year}")
        if sk:
            keys.add(f"by-ism:{birth_year}|{sk[0]}")
    return keys
