"""Fuzzy + phonetic matching over names and aliases, across Indic scripts.

Speech arrives in native script ("दो क्रोसिन", "ரெண்டு க்ரோசின்") mixed with Latin
brand names. We transliterate every Indic script to a rough Latin form (all Indic
Unicode blocks share the same internal layout), then compare both the Latin text
and a coarse phonetic key.
"""
from __future__ import annotations

import json
import re
import threading
import unicodedata

from rapidfuzz import fuzz

from . import db

# ---------------------------------------------------------------- transliteration

_BLOCKS = {  # script base code points; offsets inside each block align with Devanagari
    0x0900: "deva", 0x0980: "beng", 0x0A00: "guru", 0x0A80: "gujr", 0x0B00: "orya",
    0x0B80: "taml", 0x0C00: "telu", 0x0C80: "knda", 0x0D00: "mlym",
}
_VOWELS = {0x05: "a", 0x06: "aa", 0x07: "i", 0x08: "ii", 0x09: "u", 0x0A: "uu", 0x0B: "ri",
           0x0E: "e", 0x0F: "e", 0x10: "ai", 0x12: "o", 0x13: "o", 0x14: "au"}
_CONS = {0x15: "k", 0x16: "kh", 0x17: "g", 0x18: "gh", 0x19: "ng", 0x1A: "ch", 0x1B: "chh", 0x1C: "j",
         0x1D: "jh", 0x1E: "ny", 0x1F: "t", 0x20: "th", 0x21: "d", 0x22: "dh", 0x23: "n", 0x24: "t",
         0x25: "th", 0x26: "d", 0x27: "dh", 0x28: "n", 0x29: "n", 0x2A: "p", 0x2B: "ph", 0x2C: "b",
         0x2D: "bh", 0x2E: "m", 0x2F: "y", 0x30: "r", 0x31: "r", 0x32: "l", 0x33: "l", 0x34: "zh",
         0x35: "v", 0x36: "sh", 0x37: "sh", 0x38: "s", 0x39: "h"}
_MATRAS = {0x3E: "aa", 0x3F: "i", 0x40: "ii", 0x41: "u", 0x42: "uu", 0x43: "ri", 0x46: "e",
           0x47: "e", 0x48: "ai", 0x4A: "o", 0x4B: "o", 0x4C: "au", 0x57: "au"}
_VIRAMA = 0x4D
_NASAL = {0x01: "n", 0x02: "n", 0x03: "h"}


def _script_offset(ch: str) -> int | None:
    cp = ord(ch)
    base = cp & ~0x7F
    if base in _BLOCKS:
        return cp - base
    return None


def translit(text: str) -> str:
    """Indic scripts -> rough lowercase Latin. Latin text passes through unchanged.
    Word-final inherent 'a' is dropped (schwa deletion: दस -> das, एक -> ek)."""
    text = unicodedata.normalize("NFC", text).replace("\u200c", "").replace("\u200d", "")
    out: list[str] = []
    pending_a = False
    syl = 0  # Indic letters in the current word

    def close_word(boundary: bool):
        nonlocal pending_a, syl
        if pending_a and (not boundary or syl <= 1):
            out.append("a")
        pending_a = False
        if boundary:
            syl = 0

    for ch in text:
        off = _script_offset(ch)
        if off is None:
            close_word(boundary=True)
            out.append(ch.lower())
            continue
        if off in _CONS:
            if pending_a:
                out.append("a")
            out.append(_CONS[off])
            pending_a = True
            syl += 1
        elif off in _MATRAS:
            out.append(_MATRAS[off])
            pending_a = False
        elif off == _VIRAMA:
            pending_a = False
        elif off in _VOWELS:
            close_word(boundary=False)
            out.append(_VOWELS[off])
            syl += 1
        elif off in _NASAL:
            close_word(boundary=False)
            out.append(_NASAL[off])
        elif 0x66 <= off <= 0x6F:
            close_word(boundary=True)
            out.append(str(off - 0x66))
        elif off == 0x3C:  # nukta
            continue
        else:
            close_word(boundary=False)
    close_word(boundary=True)
    return "".join(out)


# ---------------------------------------------------------------- normalisation

_FILLER = {"ji", "jee", "jikku", "jiki", "babur", "bhaine", "bhainu", "bhai", "avarige", "avaru", "ka", "ki", "ke", "ko", "ne", "se", "ka", "da", "the", "sir", "bhai", "saab", "sahab",
           "babu", "anna", "garu", "dada", "bhau", "bhaiya", "madam", "mr", "mrs", "shri", "sri", "kaun", "wala", "wale"}


def norm(text: str) -> str:
    s = translit(text).lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = s.replace("aa", "a").replace("ee", "i").replace("ii", "i").replace("oo", "u").replace("uu", "u")
    return " ".join(t for t in s.split() if t not in _FILLER)


def pkey(text: str) -> str:
    """Coarse phonetic key: merges aspiration, voicing, vowel length, c/k/s, v/w, z/j."""
    s = norm(text)
    s = re.sub(r"c(?=[eiy])", "s", s)
    s = s.replace("ch", "C").replace("c", "k").replace("q", "k").replace("x", "ks")
    s = s.replace("ph", "f").replace("w", "v").replace("z", "j")
    s = re.sub(r"([kgtdpbjC])h", r"\1", s)
    s = s.replace("sh", "s")
    s = s.translate(str.maketrans({"g": "k", "d": "t", "b": "p", "j": "C", "f": "p", "y": "i"}))
    s = re.sub(r"(aa|a)", "a", s)
    s = re.sub(r"(ee|ii|i|e)", "i", s)
    s = re.sub(r"(oo|uu|u|o)", "u", s)
    s = re.sub(r"(.)\1+", r"\1", s)
    # keep vowels only at word starts; consonant skeleton carries the rest
    s = " ".join(w[0] + re.sub(r"[aiu]", "", w[1:]) if w else w for w in s.split())
    return s


_GENERIC = {"mg", "ml", "g", "kg", "tablet", "tab", "tablets", "syrup", "gel", "ointment", "the", "of", "a"}


def _vkey(t: str) -> str:
    t = re.sub(r"([kgtdpbc])h", r"\1", t)
    t = re.sub(r"c(?=[eiy])", "s", t).replace("c", "k").replace("z", "j").replace("w", "v")
    t = t.translate(str.maketrans({"g": "k", "d": "t", "b": "p"}))
    t = re.sub(r"aa", "a", t).replace("ee", "i").replace("ii", "i").replace("oo", "u").replace("uu", "u")
    return re.sub(r"(.)\1+", r"\1", t)


def _tok_sim(q: str, c: str) -> float:
    s = fuzz.ratio(q, c)
    if len(q) >= 4 and len(c) >= 4:
        s = max(s, fuzz.ratio(_vkey(q), _vkey(c)) * 0.98)
    elif len(q) >= 3 and len(c) >= 3 and _vkey(q) == _vkey(c):
        s = max(s, 95.0)
    if len(q) >= 4 and len(c) >= 4:
        kq, kc = pkey(q), pkey(c)
        if len(kq) >= 3 and len(kc) >= 3:
            s = max(s, fuzz.ratio(kq, kc) * 0.97)
    return s


def score(query: str, candidate: str, anchor_first: bool = True) -> float:
    """Token-level: the candidate's anchor token (brand = first word for items; any word for
    people) must be present in the query; extra query words cost a little; digits must agree."""
    qn, cn = norm(query), norm(candidate)
    if not qn or not cn:
        return 0.0
    if qn == cn:
        return 100.0
    qt = [t for t in qn.split() if t not in _GENERIC]
    ct = [t for t in cn.split() if t not in _GENERIC]
    if not qt or not ct:
        return 0.0
    q_words = [t for t in qt if not t.isdigit()]
    c_words = [t for t in ct if not t.isdigit()]
    if not q_words or not c_words:
        return 0.0
    anchors = c_words[:1] if anchor_first else c_words
    s_anchor = max(_tok_sim(q, a) for q in q_words for a in anchors)
    # coverage of the rest of the candidate name, if the query mentions more words
    rest = [c for c in c_words if c not in anchors]
    unmatched = sum(1 for q in q_words if max(_tok_sim(q, c) for c in c_words) < 75)
    s = s_anchor - 4 * unmatched
    if rest and len(q_words) > 1:
        s += 3 * sum(1 for c in rest if max(_tok_sim(q, c) for q in q_words) >= 80) / len(rest)
    qd, cd = set(t for t in qt if t.isdigit()), set(t for t in ct if t.isdigit())
    if qd and cd and not (qd & cd):
        s -= 30
    return max(0.0, min(99.0, s))


# ---------------------------------------------------------------- catalogue cache

_cache: dict[str, list[dict]] = {}
_cache_lock = threading.Lock()


def invalidate() -> None:
    with _cache_lock:
        _cache.clear()


def _catalogue(kind: str) -> list[dict]:
    with _cache_lock:
        if kind not in _cache:
            if kind == "item":
                rows = db.q("SELECT id, name, aliases, salt FROM items WHERE active = 1")
            else:
                rows = db.q("SELECT id, name, aliases, kind FROM parties")
            _cache[kind] = [{**dict(r), "aliases": json.loads(r["aliases"] or "[]")} for r in rows]
        return _cache[kind]


def search(kind: str, query: str, limit: int = 3, party_kind: str | None = None) -> dict:
    """Returns {status: found|ambiguous|not_found, matches:[{id,name,score,exact}]}."""
    rows = _catalogue(kind)
    if party_kind:
        rows = [r for r in rows if r.get("kind") == party_kind]
    qn = norm(query)
    scored = []
    for r in rows:
        names = [r["name"], *r["aliases"]]
        best, exact = 0.0, False
        for n in names:
            if norm(n) == qn and qn:
                best, exact = 100.0, True
                break
            best = max(best, score(query, n, anchor_first=(kind == "item")))
        scored.append({"id": r["id"], "name": r["name"], "score": round(best, 1), "exact": exact})
    scored.sort(key=lambda m: (m["exact"], m["score"]), reverse=True)
    top = [m for m in scored if m["score"] >= 75][:limit]
    if not top:
        return {"status": "not_found", "query": query, "matches": []}
    exacts = [m for m in top if m["exact"]]
    if len(exacts) == 1:
        return {"status": "found", "query": query, "matches": [exacts[0]]}
    if len(top) >= 2 and top[1]["score"] >= top[0]["score"] * 0.9:
        close = [m for m in top if m["score"] >= top[0]["score"] * 0.9]
        return {"status": "ambiguous", "query": query, "matches": close}
    return {"status": "found", "query": query, "matches": [top[0]]}


def add_alias(kind: str, entity_id: int, alias: str) -> bool:
    alias = alias.strip()
    if not alias:
        return False
    table = "items" if kind == "item" else "parties"
    row = db.q1(f"SELECT aliases, name FROM {table} WHERE id = ?", entity_id)
    if row is None:
        return False
    aliases = json.loads(row["aliases"] or "[]")
    if norm(alias) in {norm(a) for a in aliases} or norm(alias) == norm(row["name"]):
        return False
    aliases.append(alias)
    with db.tx() as c:
        c.execute(f"UPDATE {table} SET aliases = ? WHERE id = ?", (json.dumps(aliases, ensure_ascii=False), entity_id))
    invalidate()
    return True
