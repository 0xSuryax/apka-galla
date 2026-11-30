"""Deterministic multilingual intent parser.

Runs with no network. Used (a) when no LLM is configured or the LLM is unreachable,
so typed billing always works locally, and (b) as the eval baseline.
It only chooses a tool and its arguments; it never computes money.
"""
from __future__ import annotations

import re

from . import matching
from .matching import translit


def _vn(s: str) -> str:
    """Spelling-insensitive key: vowel length, aspiration, voicing, doubled letters."""
    s = translit(s).lower()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = s.replace("aa", "a").replace("ee", "i").replace("ii", "i").replace("oo", "u").replace("uu", "u")
    s = re.sub(r"([kgtdpb])h", r"\1", s)
    s = s.replace("chh", "ch").replace("z", "j").replace("w", "v")
    s = s.translate(str.maketrans({"g": "k", "d": "t", "b": "p"}))
    s = re.sub(r"([a-z])\1+", r"\1", s)
    return " ".join(s.split())


def _table(d: dict) -> dict:
    out = {}
    for v, words in d.items():
        for w in words:
            out[_vn(w)] = v
    return out


NUMS = _table({
    0.5: ["aadha", "adha", "half", "ara"], 1.5: ["dedh", "dhed"], 2.5: ["dhai", "dhaai", "arai"],
    1: ["ek", "ak", "ik", "one", "onnu", "ondru", "onru", "oru", "okati", "okka", "ondu", "এক"],
    2: ["do", "dui", "don", "be", "rendu", "irandu", "eradu", "two", "rendo"],
    3: ["teen", "tin", "tran", "moonu", "munru", "moodu", "mooru", "three", "tinta"],
    4: ["char", "chaar", "naalu", "nangu", "naalugu", "naalku", "four", "charta"],
    5: ["paanch", "panch", "paach", "pach", "anju", "aindhu", "aintu", "aidu", "five", "panchta"],
    6: ["chhah", "che", "chhe", "chhoy", "saha", "aaru", "six"],
    7: ["saat", "sat", "ezhu", "elu", "edu", "seven"],
    8: ["aath", "aat", "ettu", "enimidi", "entu", "eight"],
    9: ["nau", "nav", "onbadhu", "tommidi", "ombattu", "nine"],
    10: ["das", "dus", "dash", "daha", "pathu", "padi", "hattu", "ten"],
    12: ["barah", "baara", "dozen", "darjan", "बारह"], 20: ["bees", "vis", "irupathu", "twenty", "बीस"],
    11: ["gyarah", "gyara", "ग्यारह"], 13: ["terah", "तेरह"], 14: ["chaudah", "चौदह"], 15: ["pandrah", "पंद्रह"],
    16: ["solah", "सोलह"], 17: ["satrah", "सत्रह"], 18: ["atharah", "अठारह"], 19: ["unnis", "उन्नीस"],
    21: ["ikkis", "इक्कीस"], 22: ["bais", "बाईस"], 24: ["chaubis", "चौबीस"], 25: ["pachchis", "pachees", "पच्चीस"],
    30: ["tees", "तीस", "thirty"], 35: ["paintis", "पैंतीस"], 40: ["chalis", "chaalis", "चालीस", "forty"],
    45: ["paintalis", "पैंतालीस"], 50: ["pachas", "pachaas", "पचास", "fifty"], 55: ["pachpan", "पचपन"],
    65: ["painsath", "पैंसठ"], 70: ["sattar", "सत्तर", "seventy"], 75: ["pachattar", "पचहत्तर"],
    80: ["assi", "अस्सी", "eighty"], 90: ["nabbe", "नब्बे", "ninety"], 99: ["ninyanve", "निन्यानवे"],
})
MULT = _table({100: ["sau", "so", "shau", "nooru", "vanda", "nuru", "hundred", "shoh"],
               1000: ["hazaar", "hajar", "hazar", "aayiram", "veyyi", "savira", "thousand", "hajaar"]})

UDHAAR = {_vn(w) for w in ["udhaar", "udhar", "udhari", "khate", "khata", "credit", "baaki", "baki", "kadan", "kadanaa",
                            "appu", "saala", "sala", "उधार", "उधारी", "கடன்", "అప్పు", "বাকি", "ઉધાર", "ಸಾಲ"]}
UPI = {_vn(w) for w in ["upi", "gpay", "phonepe", "paytm", "online", "qr"]}
CASH = {_vn(w) for w in ["cash", "nakad", "nagad", "rokda", "rokad", "ரொக்கம்", "నగదు", "নগদ", "रोख", "રોકડ", "ನಗದು"]}
UNITS = {_vn(w) for w in ["strip", "strips", "patta", "patte", "goli", "tablet", "tablets", "tab", "packet", "pack",
                           "dabba", "bottle", "kg", "kilo", "gram", "litre", "liter", "plate", "cup", "glass", "pc",
                           "piece", "nos", "ta", "ti", "khana"]}
STOP = {_vn(w) for w in [
    "bill", "bil", "banao", "bana", "banado", "karo", "kar", "kardo", "kariye", "de", "dena", "dijiye", "dedo",
    "mein", "me", "main", "mai", "ka", "ki", "ke", "ko", "ji", "jee", "hai", "hain", "kya", "please", "pls", "ek",
    "aur", "and", "or", "um", "mattu", "ani", "ane", "o", "mariyu", "ebong", "ar", "aani", "plus", "va",
    "podu", "podunga", "kudu", "kodu", "kodunga", "ivvandi", "veyyandi", "veyi", "dao", "dya", "dyaa",
    "aapo", "apo", "kodi", "maadi", "maadu", "lo", "la", "liye", "vaste", "mate", "sathi", "ge", "ku", "kku",
    "ko", "ke", "nu", "ne", "er", "na", "ra", "re", "bhai", "sir", "madam", "ok", "hey", "galla", "aapka",
    "aaj", "aj", "today", "kitna", "kitni", "kitne", "kya", "kaun", "kaunsa", "wala", "wali", "wale", "hone", "raha",
    "rahi", "sakte", "sakta", "jo", "abhi", "dawai", "dawa", "cheez", "cheezein", "maal", "hua", "hui", "gaya",
    "kiye", "kiya", "rupaye", "rupay", "rs", "rupees", "se", "ne", "baat", "batao", "bataiye", "dikhao",
    "par", "khate", "kathe", "khaate", "khaata",
    "yanche", "yancha", "yanchi", "chya", "cha", "avarige", "avaru", "avara", "avarinda", "garu", "gaaru", "garike",
    "babur", "babu", "bhai", "bhainu", "bhaine", "bhaai", "e", "thi", "enna", "evvalavu", "enta", "kitey", "kot",
    "kati", "keti", "ketlu", "eshtu", "yavudu", "eti", "konta", "chupinchu", "dikhav", "kodunga", "taka", "rupai",
    "rupayi", "rupiya", "rupaya",
    "बिल", "का", "की", "के", "को", "में", "और", "जी", "बना", "दीजिए", "பில்", "బిల్", "বিল", "બિલ", "ಬಿಲ್",
]} - {_vn("ek")}
SEP = {_vn(w) for w in ["aur", "and", "um", "mattu", "ani", "ane", "mariyu", "ebong", "plus", "aani", "और", "மற்றும்",
                         "మరియు", "এবং", "आणि", "અને", "ಮತ್ತು", ","]}

ALL_WORDS = {_vn(w) for w in ["saare", "sare", "saara", "sab", "sabka", "sabke", "sabhi", "all", "everyone", "सारे", "सारा",
                               "सब", "सबका", "सभी", "எல்லா", "எல்லோர்", "అందరి", "అన్ని", "সব", "সবার", "सगळ्यांची",
                               "सगळे", "બધા", "બધાનું", "ಎಲ್ಲಾ", "ಎಲ್ಲರ"]}
DEBT_WORDS = UDHAAR | {_vn(w) for w in ["karz", "karza", "baki", "baaki", "dues", "कर्ज़", "कर्ज", "बाकी"]}
PRICE_WORDS = {_vn(w) for w in ["rupaye", "rupay", "rupee", "rupees", "rs", "₹", "rupaiya", "rupiya", "rupai", "rupayi",
                                 "ka", "ki", "ke", "wala", "wali", "रुपये", "रुपए", "रूपये", "ரூபாய்", "రూపాయలు",
                                 "টাকা", "रुपये", "રૂપિયા", "ರೂಪಾಯಿ", "taka"]}
CHANGE_WORDS = {_vn(w) for w in ["rate", "daam", "dam", "price", "mrp", "kharab", "kharaab", "damaged", "toot", "tuta",
                                  "kharcha", "kharch", "expense", "expenses", "chai-pani", "bijli", "kiraya", "salary",
                                  "alias", "reorder", "badal", "badlo", "set", "दाम", "रेट", "खराब", "खर्चा", "ख़र्चा", "किराया"]}
CHANGE_PREFIX = ["kharab", "kharch", "expir"]
BILL_WORDS = {_vn(w) for w in ["bill", "बिल", "பில்", "బిల్", "বিল", "બિલ", "ಬಿಲ್", "bech", "becho", "de do", "dedo"]}
QUESTION_WORDS = {_vn(w) for w in ["kitna", "kitne", "kitni", "kya", "kaun", "kaunsa", "kab", "kahan", "kyun", "how",
                                    "what", "which", "when", "कितना", "कितने", "कितनी", "क्या", "कौन", "कब", "எவ்வளவு",
                                    "எத்தனை", "ఎంత", "ఎన్ని", "কত", "কি", "किती", "काय", "કેટલું", "કેટલા", "ಎಷ್ಟು"]}
RUPEE_WORDS = {_vn(w) for w in ["rupaye", "rupay", "rupee", "rupees", "rs", "rupaiya", "rupiya", "rupai", "rupayi",
                                 "रुपये", "रुपए", "रूपये", "ரூபாய்", "రూపాయలు", "টাকা", "રૂપિયા", "ರೂಪಾಯಿ", "taka"]}
QTY_WORDS = {_vn(w) for w in ["piece", "pieces", "pc", "pcs", "nos", "packet", "packets", "strip", "strips", "bottle",
                              "bottles", "dabba", "stock", "पीस", "पैकेट"]}

INTENTS = [  # (tool, keywords) checked in order; keywords match token prefixes or phrases
    ("undo_last", ["undo", "wapas", "vapas", "galti", "pichhla hatao", "pichla hatao", "cancel last", "last cancel",
                   "radd karo", "rattu", "tirumpa", "venakki", "phiriye", "parat", "pachhu", "hindakke", "वापस",
                   "ரத்து", "వెనక్కి", "ফিরিয়ে", "परत", "પાછું", "ಹಿಂದಕ್ಕೆ", "hatao", "हटाओ"]),
    ("remind_udhaar", ["reminder", "yaad dila", "remind", "याद दिला"]),
    ("waive_udhaar", ["maaf", "maf", "maafi", "waive", "write off", "writeoff", "chhod do", "माफ़", "माफ", "छोड़ दो",
                      "தள்ளுபடி", "மாஃப்", "మాఫీ", "মাফ", "माफी", "માફ", "ಮನ್ನಾ"]),
    ("add_party", ["naya khata", "naya khaata", "khata kholo", "khata khol", "khaata kholo", "account kholo",
                   "naya account", "naya grahak", "new customer", "new account", "नया खाता", "खाता खोलो", "खाता खोल",
                   "புதிய கணக்கு", "కొత్త ఖాతా", "নতুন খাতা", "नवीन खाते", "નવું ખાતું", "ಹೊಸ ಖಾತೆ"]),
    ("add_item", ["add", "jodo", "jod do", "jodiye", "jodna", "naya item", "naya saman", "naya samaan", "naya maal",
                  "new item", "जोड़ो", "जोड़ दो", "जोड़िए", "नया आइटम", "नया सामान", "சேர்", "చేర్చు", "যোগ কর",
                  "जोडा", "ઉમેરો", "ಸೇರಿಸಿ"]),
    ("near_expiry", ["expiry", "expire", "ekspayar", "ekspair", "kalavati", "meyad", "एक्सपायर", "காலாவதி",
                     "ఎక్స్‌పైర్", "মেয়াদ", "એક્સપાયર", "ಎಕ್ಸ್‌ಪೈರ್"]),
    ("substitutes_by_salt", ["substitute", "jagah", "jageh", "jagya", "badle me", "badle mein", "alternative", "salt", "vikalp", "bikalp", "matru",
                             "pratyamnay", "paryay", "badali", "जगह", "विकल्प", "மாற்று", "ప్రత్యామ్నాయ", "বিকল্প",
                             "पर्याय", "વિકલ્પ", "ಬದಲಿ"]),
    ("sales_insights", ["sabse zyada", "sabse jyada", "sabse adhik", "most sold", "best sell", "top sell", "zyada bika",
                        "jyada bika", "adhikam", "athikam", "ekkuva", "sabcheye", "sobcheye", "sarvat", "sauthi",
                        "hechchu", "सबसे ज़्यादा", "सबसे ज्यादा", "அதிகம்", "ఎక్కువ", "সবচেয়ে", "सर्वात", "સૌથી", "ಹೆಚ್ಚು"]),
    ("day_summary", ["bikri", "vikri", "sales", "sale", "becha", "vechan", "virpanai", "ammakal", "ammakam", "marata",
                     "hisab", "hisaab", "kamai", "collection", "summary", "बिक्री", "விற்பனை", "అమ్మకా", "বিক্রি",
                     "विक्री", "વેચાણ", "ಮಾರಾಟ"]),
    ("stock_levels", ["khatam", "khatm", "khalas", "stock", "stok", "low", "tirap", "tirn", "ayipo", "aipo", "shesh",
                      "sesh", "sampat", "sanpat", "sanpa", "khut", "mugi", "खत्म", "ख़त्म", "स्टॉक", "தீர", "ஸ்டாக்",
                      "అయిపో", "শেষ", "संपत", "ખૂટ", "ಮುಗಿ", "ಸ್ಟಾಕ್"]),
    ("record_payment", ["jama", "diye", "de gaye", "de gayi", "de gaya", "mile", "mila", "paid", "payment", "chuka",
                        "kuduthar", "koduthar", "kudutar", "kodut", "kudut", "varavu", "ichcharu", "icharu", "ichaaru", "dilen",
                        "diyechen", "dile", "aapya", "apya", "kottaru", "kottru", "received", "जमा", "दिए", "मिले",
                        "கொடுத்தார்", "வரவு", "ఇచ్చారు", "দিলেন", "দিয়েছেন", "दिले", "આપ્યા", "ಕೊಟ್ಟರು"]),
    ("find_party", ["khata", "khaata", "kitna baaki", "kitna baki", "balance", "kanakku", "khate", "ledger", "खाता",
                    "கணக்கு", "ఖాతా", "খাতা", "खाते", "ખાતું", "ಖಾತೆ"]),
]
_INTENT_KEYS = [(tool, [(_vn(k), k) for k in kws]) for tool, kws in INTENTS]
_VERB_DO = {_vn(w) for w in ["de", "kar", "bana", "dijiye"]}


def _hits(vtext: str, vtokens: list[str], kws) -> list[str]:
    out = []
    for k, raw in kws:
        if not k:
            continue
        if " " in k:
            if k in vtext:
                out.append(k)
        elif any(t.startswith(k) for t in vtokens) and (len(k) >= 3 or k in vtokens):
            out.append(k)
    return out


def _number(tok_v: str, raw: str) -> float | None:
    if re.fullmatch(r"\d+(\.\d+)?", raw):
        return float(raw)
    return NUMS.get(tok_v)


def _amount(tokens: list[tuple[str, str]]) -> float | None:
    """'500', '5 sau', 'paanch sau', 'do hazaar', '1,500' -> rupees."""
    best, cur = None, None
    for v, raw in tokens:
        n = _number(v, raw.replace(",", ""))
        if n is not None and (raw.replace(",", "").replace(".", "").isdigit() or n >= 1):
            cur = n if cur is None else cur + n
            best = max(best or 0, cur)
            continue
        if v in MULT and cur is not None:
            cur *= MULT[v]
            best = max(best or 0, cur)
            continue
        cur = None
    return best


def _strip_case(tok: str) -> str:
    if tok.endswith("r") and len(tok) > 4 and tok[-2] in "aeiou":  # Bengali genitive: babur, daser
        return tok[:-1]
    for suf in ("ukku", "kku", "ikku", "ige", "ge", "ki", "ku", "er", "ke", "la", "che", "chi", "nu", "ne", "ra", "ar"):
        if tok.endswith(suf) and len(tok) > len(suf) + 3:
            return tok[: -len(suf)]
    return tok


def _find_party(raw_tokens: list[str]) -> tuple[str | None, set[int]]:
    """Best n-gram (<=3 tokens) that matches a party; returns (spoken span, token indexes)."""
    best = (0.0, None, None)
    n = len(raw_tokens)
    for i in range(n):
        for j in range(i + 1, min(n, i + 3) + 1):
            span_toks = raw_tokens[i:j]
            if any(t.isdigit() for t in span_toks):
                continue
            numberish = any(_vn(t) in NUMS for t in span_toks)
            variants = [" ".join(span_toks), " ".join(span_toks[:-1] + [_strip_case(translit(span_toks[-1]))])]
            for span in variants:
                if not matching.norm(span):
                    continue
                r = matching.search("party", span)
                if r["status"] == "not_found" or (numberish and not r["matches"][0]["exact"]):
                    continue
                sc = r["matches"][0]["score"] + (5 if r["matches"][0]["exact"] else 0) + 0.5 * (j - i)
                if sc < 88:
                    continue
                # do not steal an item name
                ir = matching.search("item", span)
                if ir["status"] != "not_found" and ir["matches"][0]["score"] >= r["matches"][0]["score"]:
                    continue
                if sc > best[0]:
                    best = (sc, i, j)
    if best[1] is None:
        return None, set()
    _, i, j = best
    # keep honorifics ("ji", "garu") but drop trailing case markers ("ka", "ne", "ko") from the spoken name
    keep = {_vn(w) for w in ["ji", "jee", "garu", "babu", "bhai", "madam", "saab", "anna", "dada", "bhau"]}
    while j - i > 1 and _vn(raw_tokens[j - 1]) in STOP and _vn(raw_tokens[j - 1]) not in keep:
        j -= 1
    return " ".join(raw_tokens[i:j]), set(range(i, best[2]))


def split_glued(text: str) -> str:
    """STT often glues numbers to words: '2क्रोसिन', '1डोलो650', 'Dolo650'. Separate them
    (decimals like 1.5 survive)."""
    letter = r"[^\s\d.,;:!?।|()\-+/₹%]"   # any script incl. Indic vowel signs
    t = re.sub(rf"(?<=\d)(?={letter})", " ", text)
    return re.sub(rf"(?<={letter})(?=\d)", " ", t)


def _tokens(text: str) -> list[str]:
    t = re.sub(r"(?<!\d)[.](?!\d)|[,;!?।|]+", " , ", split_glued(text))
    t = re.sub(r"(\d),(\d{3})", r"\1\2", t)
    return [x for x in t.split() if x]


def _item_chunks(toks: list[str]) -> list[dict]:
    """Group tokens into (qty, name) chunks; handles qty-first (Hindi) and qty-after (Tamil) order."""
    typed = []
    for idx, raw in enumerate(toks):
        v = _vn(raw)
        if raw == "," or v in SEP:
            typed.append(("SEP", raw, None))
            continue
        if v in UNITS or v in STOP:
            continue
        n = _number(v, raw)
        if n is not None and re.fullmatch(r"\d+", raw):
            prev = next((t for t in reversed(typed) if t[0] != "SEP"), None)
            if n >= 100 or (prev and prev[0] == "W" and _brand_number(prev[1], raw)):
                typed.append(("W", raw, None))
                continue
        if n is not None:
            typed.append(("N", raw, n))
        else:
            typed.append(("W", raw, None))
    words = [t for t in typed if t[0] != "SEP"]
    if not words:
        return []
    first_n = next((i for i, t in enumerate(words) if t[0] == "N"), None)
    first_item = next((i for i, t in enumerate(words) if t[0] == "W" and
                       matching.search("item", t[1])["status"] != "not_found"), None)
    qty_first = first_n is not None and (first_item is None or first_n < first_item)
    chunks, cur_name, cur_qty = [], [], None

    def flush():
        nonlocal cur_name, cur_qty
        if cur_name:
            name = " ".join(cur_name)
            # leftover particles (no quantity, no catalogue match) are not items; an unknown
            # item spoken WITH a quantity is kept so the user hears "nahi mila".
            if cur_qty is not None or matching.search("item", name)["status"] != "not_found":
                chunks.append({"name": name, "qty": cur_qty if cur_qty is not None else 1, "explicit": cur_qty is not None})
        cur_name, cur_qty = [], None

    for kind, raw, n in typed:
        if kind == "SEP":
            flush()
        elif kind == "N":
            if qty_first:
                if cur_name:
                    flush()
                cur_qty = n
            else:
                cur_qty = n
                flush()
        else:
            cur_name.append(raw)
    flush()
    return chunks


def _brand_number(word: str, digits: str) -> bool:
    r = matching.search("item", f"{word} {digits}")
    return r["status"] != "not_found" and digits in r["matches"][0]["name"]


def _has_item(chunks: list[dict]) -> bool:
    return any(matching.search("item", c["name"])["status"] != "not_found" for c in chunks)


def parse(text: str, shop_type: str = "chemist", edit_of: dict | None = None) -> list[dict]:
    """-> list of tool calls [{name, args}] (normally exactly one)."""
    from . import skills
    # saved commands work offline too
    if edit_of is None:
        m = re.search(r"(?i)(?:isko|ise|yeh|ye|this|is)?\s*[\"'“‘]?([^\"'”’]{2,60}?)[\"'”’]?\s+(?:naam|नाम)\s+(?:se|से)\s+(?:save|सेव)", text) \
            or re.search(r"(?i)save\s+(?:this|it)\s+as\s+[\"'“‘]?([^\"'”’]{2,60}?)[\"'”’]?\s*$", text)
        if m:
            name = re.sub(r"(?i)^(isko|ise|yeh|ye|this|is)\s+", "", m.group(1)).strip()
            return [{"name": "save_skill", "args": {"name": name}}]
        sk = skills.match(text)
        if sk:
            return [{"name": "run_skill", "args": {"name": sk["name"]}}]
    raw_tokens = _tokens(text)
    vtokens = [_vn(t) for t in raw_tokens]
    vtext = " ".join(vtokens)
    hits = {tool: _hits(vtext, vtokens, kws) for tool, kws in _INTENT_KEYS}

    party_span, party_idx = _find_party(raw_tokens)
    mode = "udhaar" if any(t in UDHAAR for t in vtokens) else "upi" if any(t in UPI for t in vtokens) else \
        "cash" if any(t in CASH for t in vtokens) else None

    # strip intent/payment words and the party before reading items
    kw_all = {k for ks in hits.values() for k in ks}
    rest = []
    for i, (raw, v) in enumerate(zip(raw_tokens, vtokens)):
        if i in party_idx or v in UDHAAR or v in UPI or v in CASH:
            continue
        if any(v.startswith(k) for k in kw_all if " " not in k):
            continue
        # a number followed by "rupaye" is money, not a quantity ("chalis rupaye ka Dettol")
        if i + 1 < len(vtokens) and vtokens[i + 1] in RUPEE_WORDS and _number(v, raw) is not None:
            continue
        if v in RUPEE_WORDS:
            continue
        # Hindi "do" as the verb "give" ("de do", sentence-final "do")
        if v == "to" and (i == len(raw_tokens) - 1 or (i > 0 and vtokens[i - 1] in _VERB_DO)):
            continue
        rest.append(raw)
    chunks = _item_chunks(rest)
    has_item = _has_item(chunks)

    if edit_of is not None:
        return [_merge_edit(edit_of, chunks if has_item else [], party_span, mode, raw_tokens)]

    # catalogue / khata maintenance first: "Dettol 40 ka add karo" names an existing brand,
    # so it must not fall through to a bill.
    if hits["add_party"]:
        drop = {_vn(w) for w in ["naya", "nayi", "khata", "khaata", "kholo", "khol", "kholiye", "account", "grahak",
                                  "new", "customer", "ka", "ki", "ke", "ji", "naam", "se", "par", "pe", "mein", "me",
                                  "नया", "खाता", "खोलो", "खोल", "का", "की", "के", "नाम", "से"]}
        name = " ".join(r for r, v in zip(raw_tokens, vtokens) if r != "," and v not in drop).strip(" ,.।")
        if len(name) >= 2:
            phone = next((r for r in raw_tokens if re.fullmatch(r"[6-9]\d{9}", r)), None)
            args = {"name": " ".join(w for w in name.split() if w != phone)}
            if phone:
                args["phone"] = phone
            return [{"name": "add_party", "args": args}]
    if hits["add_item"]:
        call = _add_item(raw_tokens, vtokens, kw_all)
        if call:
            return [call]
    if hits["waive_udhaar"] and (party_span or any(t in DEBT_WORDS for t in vtokens)):
        if party_span and not any(t in ALL_WORDS for t in vtokens):
            return [{"name": "waive_udhaar", "args": {"party": party_span}}]
        # "saare udhaar maaf", or no one named: all customers. The card lists every name and
        # the owner PIN is required, so nothing is written off by accident.
        return [{"name": "waive_udhaar", "args": {"all": True}}]
    if hits["undo_last"] and not has_item:
        return [{"name": "undo_last", "args": {}}]
    if hits["remind_udhaar"]:
        return [{"name": "remind_udhaar", "args": {}}]
    if shop_type == "chemist" and hits["near_expiry"]:
        return [{"name": "near_expiry", "args": {}}]
    if shop_type == "chemist" and hits["substitutes_by_salt"] and has_item:
        return [{"name": "substitutes_by_salt", "args": {"item": chunks[0]["name"]}}]
    if hits["sales_insights"]:
        return [{"name": "sales_insights", "args": {"days": 7}}]
    if hits["record_payment"] and party_span and not has_item:
        amt = _amount([(v, r) for r, v in zip(raw_tokens, vtokens)])
        if amt:
            args = {"party": party_span, "amount": amt}
            if mode == "upi":
                args["mode"] = "upi"
            return [{"name": "record_payment", "args": args}]
    if hits["day_summary"] and not has_item:
        return [{"name": "day_summary", "args": {}}]
    if hits["stock_levels"]:
        if has_item:
            return [{"name": "stock_levels", "args": {"item": chunks[0]["name"]}}]
        return [{"name": "stock_levels", "args": {}}]
    if hits["find_party"] and party_span and not has_item:
        return [{"name": "find_party", "args": {"query": party_span}}]
    explicit = any(c.get("explicit") for c in chunks)
    # price changes, stock corrections and expenses mention items/numbers but are not bills:
    # leave them to propose_changes (LLM) rather than drafting a wrong bill offline
    if any(t in CHANGE_WORDS or any(t.startswith(w) for w in CHANGE_PREFIX) for t in vtokens) \
            and not any(t in BILL_WORDS for t in vtokens):
        return [{"name": "unsupported", "args": {"reason": "change request needs the model (propose_changes)"}}]
    question = any(t in QUESTION_WORDS for t in vtokens)
    if has_item and question and not explicit:
        # "Dettol kitne bike is mahine?" is a question, not a bill: leave it to query_books (LLM)
        return [{"name": "unsupported", "args": {"reason": "question about an item"}}]
    if has_item:
        items = [{"name": c["name"], "qty": c["qty"]} for c in chunks if matching.norm(c["name"])]
        args = {"items": items, "payment_mode": mode or "cash"}
        if party_span:
            args["party"] = party_span
        calls = []
        if party_span:
            calls.append({"name": "find_party", "args": {"query": party_span}})
        calls += [{"name": "find_item", "args": {"query": c["name"]}} for c in items]
        calls.append({"name": "draft_bill", "args": args, "explicit_qty": explicit})
        return calls
    if party_span and not chunks:
        return [{"name": "find_party", "args": {"query": party_span}}]
    return [{"name": "unsupported", "args": {"reason": "no intent"}}]


def _add_item(raw_tokens: list[str], vtokens: list[str], kw_all: set[str]) -> dict | None:
    """'Dettol chalis rupaye ka add karo' -> add_item{name: Dettol, price: 40};
    'naya item Dettol soap 40 rupaye, 10 piece' -> + qty 10."""
    price = qty = unit = None
    used: set[int] = set()
    n = len(raw_tokens)
    i = 0
    while i < n:
        raw, v = raw_tokens[i], vtokens[i]
        is_kw = any(v.startswith(x) for x in kw_all if " " not in x)      # "add" must not read as "aath" (8)
        val = _number(v, raw.replace(",", "").replace("₹", "")) if raw != "," and not is_kw else None
        if val is None and raw.startswith("₹") and raw[1:].replace(".", "").isdigit():
            val = float(raw[1:])
        if val is not None:
            j = i + 1
            if j < n and vtokens[j] in MULT:                 # "do sau" -> 200
                val *= MULT[vtokens[j]]
                used.add(j)
                j += 1
            nxt = vtokens[j] if j < n else ""
            prev = vtokens[i - 1] if i > 0 else ""
            if nxt in QTY_WORDS and qty is None:
                qty = val
                used.update({i, j})
                unit = raw_tokens[j].lower() if j < n else None
            elif (nxt in PRICE_WORDS or prev in {_vn("rs"), _vn("₹"), _vn("rate"), _vn("price"), _vn("daam")}
                  or raw.startswith("₹")) and price is None:
                price = val
                used.add(i)
                if nxt in PRICE_WORDS:
                    used.add(j)
            elif price is None and not _brand_number(" ".join(raw_tokens[max(0, i - 1):i]), raw):
                price = val
                used.add(i)
            i = j
            continue
        i += 1
    if not price:
        return None
    filler = STOP | PRICE_WORDS | QTY_WORDS | SEP | {_vn(w) for w in ["item", "naya", "nayi", "new", "saman", "samaan",
                                                                         "maal", "karo", "kar", "kariye", "catalogue", "mein", "me",
                                                                         "isko", "ise", "isse", "yeh", "ye", "inventory", "list",
                                                                         "dukaan", "इसको", "इसे", "इन्वेंटरी", "में"]}
    name_toks = [r for k, (r, v) in enumerate(zip(raw_tokens, vtokens))
                 if k not in used and r != "," and v not in filler and not any(v.startswith(x) for x in kw_all if " " not in x)
                 and _number(v, r) is None]
    name = " ".join(name_toks).strip(" ,.")
    if not name:
        return None
    args = {"name": name, "price": price}
    if qty:
        args["qty"] = qty
    if unit and unit not in ("stock",):
        args["unit"] = unit.rstrip("s")[:12]
    return {"name": "add_item", "args": args}


REMOVE = {_vn(w) for w in ["hatao", "hata", "nikalo", "remove", "mat", "nahi chahiye", "vendam", "vaddu", "bad", "kadha",
                            "kadhun", "kadhi", "beda", "हटाओ", "நீக்கு", "వద్దు", "বাদ", "काढा", "કાઢો", "ಬೇಡ"]}


def _merge_edit(draft: dict, chunks: list[dict], party_span: str | None, mode: str | None, raw_tokens: list[str]) -> dict:
    """Correction of a pending bill: 'teen Crocin', 'Dolo hatao', 'cash mein', 'Verma ji ka'."""
    spoken = draft.get("spoken") or {}
    items = [dict(i) for i in spoken.get("items", [])]
    removing = any(_vn(t) in REMOVE for t in raw_tokens)
    for c in chunks:
        target = matching.search("item", c["name"])
        tid = target["matches"][0]["id"] if target["matches"] else None
        idx = None
        for k, it in enumerate(items):
            r = matching.search("item", it["name"])
            if r["matches"] and r["matches"][0]["id"] == tid:
                idx = k
                break
        if removing:
            if idx is not None:
                items.pop(idx)
        elif idx is not None:
            items[idx]["qty"] = c["qty"]
        else:
            items.append({"name": c["name"], "qty": c["qty"]})
    args = {"items": items or spoken.get("items", []), "payment_mode": mode or spoken.get("payment_mode", "cash")}
    party = party_span or spoken.get("party")
    if party:
        args["party"] = party
    return {"name": "draft_bill", "args": args}


AFFIRM = {_vn(w) for w in ["haan", "ha", "han", "haa", "ji haan", "theek hai", "thik hai", "theek", "ok", "okay", "yes",
                            "sahi", "done", "save", "kar do", "aamam", "aama", "sari", "seri", "avunu", "sare", "sarey",
                            "hya", "hyan", "thik ache", "ho", "hoy", "barobar", "haa ji", "bare", "barabar", "hau",
                            "houdu", "howdu", "sari", "हाँ", "हां", "ठीक है", "ஆமாம்", "சரி", "అవును", "సరే", "হ্যাঁ",
                            "ঠিক আছে", "हो", "बरोबर", "હા", "બરાબર", "ಹೌದು", "ಸರಿ"]}
DENY = {_vn(w) for w in ["nahi", "nahin", "na", "no", "cancel", "radd", "mat karo", "venda", "vendam", "illa", "vaddu",
                          "kadu", "na na", "naa", "nako", "nathi", "beda", "illa", "नहीं", "रद्द", "வேண்டாம்", "இல்லை",
                          "వద్దు", "না", "नको", "ના", "ಬೇಡ"]}
CHANGE = {_vn(w) for w in ["badlo", "badal", "change", "galat", "maatru", "marchu", "bodlao", "badla", "badlo ji",
                            "बदलो", "மாற்று", "మార్చు", "বদলাও", "बदला", "બદલો", "ಬದಲಿಸಿ"]}


def classify_reply(text: str) -> str | None:
    """While a draft is pending: 'confirm' | 'cancel' | 'change' | None (a new instruction)."""
    v = _vn(text).strip()
    if not v:
        return None
    if v in CHANGE or any(v.startswith(c) for c in CHANGE if len(c) > 3):
        return "change"
    if v in AFFIRM or (len(v.split()) <= 3 and any(a == v or v.startswith(a + " ") for a in AFFIRM)):
        return "confirm"
    if v in DENY or (len(v.split()) <= 2 and v.split()[0] in DENY):
        return "cancel"
    return None
