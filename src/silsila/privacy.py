"""Privacy-preserving cross-organisation matching (CLK Bloom filters).

Two charities can find overlapping beneficiaries without either seeing the
other's names: each encodes records locally into keyed Bloom filters
(Cryptographic Long-term Keys, Schnell et al. 2009) over Arabic-normalised
name bigrams + birth year, using a shared secret agreed out of band.
Only bit arrays cross the boundary. Adaptations for Arabic chains:
normalisation/skeleton bigrams (respellings collide), token-role prefixes
(ism bigrams never match nisba bigrams), and balanced padding bits to
blunt frequency attacks on common names. This is defence-in-depth, not
anonymity: see docs/operations-and-safety.md for the threat model.
"""
from __future__ import annotations

import base64
import hashlib
import hmac

from .linkage import Record
from .normalize import cross_skeleton, skeleton

BITS = 1024
HASHES = 12


def _features(rec: Record) -> list[str]:
    feats: list[str] = []
    toks = rec.chain.tokens
    for pos, tok in enumerate(toks):
        role = "ism" if pos == 0 else "nisba" if pos == len(toks) - 1 and len(toks) > 1 else "nasab"
        padded = f"#{tok}#"
        feats += [f"{role}:{padded[i:i+2]}" for i in range(len(padded) - 1)]
        sk = skeleton(tok)
        feats.append(f"{role}-sk:{sk}")
        xsk = cross_skeleton(tok)
        feats.append(f"{role}-xsk:{xsk}")
        padded_x = f"#{xsk}#"
        feats += [f"{role}-xsk2:{padded_x[i:i+2]}"
                  for i in range(len(padded_x) - 1)]
    if rec.birth_year:
        feats.append(f"by:{rec.birth_year}")
    return feats


def encode(rec: Record, secret: bytes, bits: int = BITS,
           hashes: int = HASHES) -> bytes:
    """Encode one record as a CLK bit array (bytes, length bits/8)."""
    arr = bytearray(bits // 8)
    for feat in _features(rec):
        for h in range(hashes):
            digest = hmac.new(secret, f"{h}:{feat}".encode(),
                              hashlib.sha256).digest()
            pos = int.from_bytes(digest[:4], "big") % bits
            arr[pos // 8] |= 1 << (pos % 8)
    # Balanced padding: deterministic dummy bits so popcount does not leak
    # name length / token count to a frequency attacker.
    target = bits // 2
    pop = sum(bin(b).count("1") for b in arr)
    seed = hmac.new(secret, b"pad:" + bytes(arr), hashlib.sha256).digest()
    i = 0
    while pop < target:
        pos = int.from_bytes(
            hashlib.sha256(seed + i.to_bytes(4, "big")).digest()[:4],
            "big") % bits
        if not arr[pos // 8] >> (pos % 8) & 1:
            arr[pos // 8] |= 1 << (pos % 8); pop += 1
        i += 1
    return bytes(arr)


def dice(a: bytes, b: bytes) -> float:
    if len(a) != len(b):
        raise ValueError("CLK length mismatch: agree parameters first")
    inter = sum(bin(x & y).count("1") for x, y in zip(a, b))
    total = sum(bin(x).count("1") for x in a) + sum(bin(x).count("1") for x in b)
    return 2 * inter / total if total else 0.0


def to_b64(clk: bytes) -> str:
    return base64.b64encode(clk).decode()


def from_b64(text: str) -> bytes:
    return base64.b64decode(text.encode())
