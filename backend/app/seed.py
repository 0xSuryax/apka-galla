"""Sample catalogues (50 items per shop type), parties, opening balances and a week of history."""
from __future__ import annotations

import hashlib
import json
import random
from datetime import date, datetime, timedelta

from . import db, ledger, matching

# (name, aliases, mrp_rupees, gst%, unit, opening_stock, reorder, salt)
CHEMIST = [
    ("Crocin Advance 500mg", ["crocin", "क्रोसिन", "குரோசின்"], 22, 5, "strip", 40, 10, "paracetamol 500mg"),
    ("Dolo 650", ["dolo", "dolo 650", "डोलो"], 30, 5, "strip", 60, 15, "paracetamol 650mg"),
    ("Calpol 650", ["calpol"], 31, 5, "strip", 25, 10, "paracetamol 650mg"),
    ("Pacimol 650", ["pacimol"], 28, 5, "strip", 4, 10, "paracetamol 650mg"),
    ("Combiflam", ["combiflam", "कॉम्बिफ्लेम"], 45, 5, "strip", 30, 10, "ibuprofen 400mg + paracetamol 325mg"),
    ("Brufen 400", ["brufen"], 18, 5, "strip", 20, 8, "ibuprofen 400mg"),
    ("Pan 40", ["pan", "pan 40"], 155, 5, "strip", 18, 6, "pantoprazole 40mg"),
    ("Pantocid 40", ["pantocid"], 160, 5, "strip", 10, 6, "pantoprazole 40mg"),
    ("Pantop 40", ["pantop"], 120, 5, "strip", 3, 6, "pantoprazole 40mg"),
    ("Azithral 500", ["azithral", "azithromycin"], 119, 5, "strip", 12, 5, "azithromycin 500mg"),
    ("Azee 500", ["azee"], 115, 5, "strip", 8, 5, "azithromycin 500mg"),
    ("Augmentin 625 Duo", ["augmentin"], 223, 5, "strip", 10, 4, "amoxicillin 500mg + clavulanic acid 125mg"),
    ("Moxikind CV 625", ["moxikind"], 190, 5, "strip", 6, 4, "amoxicillin 500mg + clavulanic acid 125mg"),
    ("Cetzine 10mg", ["cetzine", "cetirizine"], 20, 5, "strip", 35, 10, "cetirizine 10mg"),
    ("Okacet 10mg", ["okacet"], 18, 5, "strip", 22, 10, "cetirizine 10mg"),
    ("Allegra 120", ["allegra"], 210, 5, "strip", 9, 4, "fexofenadine 120mg"),
    ("Montair LC", ["montair"], 240, 5, "strip", 2, 5, "montelukast 10mg + levocetirizine 5mg"),
    ("Glycomet 500", ["glycomet", "metformin"], 32, 5, "strip", 50, 15, "metformin 500mg"),
    ("Gluconorm 500", ["gluconorm"], 30, 5, "strip", 20, 10, "metformin 500mg"),
    ("Telma 40", ["telma"], 120, 5, "strip", 25, 8, "telmisartan 40mg"),
    ("Telmikind 40", ["telmikind"], 78, 5, "strip", 14, 8, "telmisartan 40mg"),
    ("Amlokind 5", ["amlokind", "amlodipine"], 28, 5, "strip", 30, 10, "amlodipine 5mg"),
    ("Amlong 5", ["amlong"], 52, 5, "strip", 12, 8, "amlodipine 5mg"),
    ("Ecosprin 75", ["ecosprin"], 6, 5, "strip", 80, 20, "aspirin 75mg"),
    ("Atorva 10", ["atorva", "atorvastatin"], 98, 5, "strip", 20, 6, "atorvastatin 10mg"),
    ("Shelcal 500", ["shelcal"], 125, 5, "strip", 15, 5, "calcium carbonate 1250mg + vitamin d3"),
    ("Becosules", ["becosules", "b complex"], 46, 5, "strip", 30, 10, "vitamin b complex"),
    ("Zincovit", ["zincovit"], 105, 5, "strip", 20, 6, "multivitamin + zinc"),
    ("Limcee 500", ["limcee", "vitamin c"], 25, 5, "strip", 40, 10, "vitamin c 500mg"),
    ("Electral ORS", ["electral", "ors"], 22, 5, "sachet", 60, 20, "oral rehydration salts"),
    ("Digene Tablet", ["digene"], 25, 5, "strip", 25, 10, "magnesium hydroxide + simethicone"),
    ("Gelusil MPS", ["gelusil"], 30, 5, "strip", 15, 8, "magnesium hydroxide + simethicone"),
    ("Eno Regular", ["eno"], 10, 18, "sachet", 100, 30, None),
    ("Vicks Action 500", ["vicks", "vicks action"], 42, 5, "strip", 18, 8, "paracetamol + phenylephrine + caffeine"),
    ("Sinarest", ["sinarest"], 60, 5, "strip", 12, 6, "paracetamol + phenylephrine + chlorpheniramine"),
    ("Benadryl Syrup 150ml", ["benadryl"], 135, 5, "bottle", 10, 4, "diphenhydramine syrup"),
    ("Ascoril LS Syrup", ["ascoril"], 118, 5, "bottle", 8, 4, "ambroxol + levosalbutamol + guaifenesin"),
    ("Volini Gel 30g", ["volini"], 150, 18, "tube", 10, 4, None),
    ("Moov 50g", ["moov"], 170, 18, "tube", 6, 4, None),
    ("Betadine Ointment", ["betadine"], 120, 5, "tube", 8, 3, "povidone iodine 5%"),
    ("Dettol 125ml", ["dettol"], 70, 18, "bottle", 20, 6, None),
    ("Band-Aid (10)", ["band aid", "bandaid"], 30, 5, "pack", 25, 8, None),
    ("Savlon 100ml", ["savlon"], 65, 18, "bottle", 3, 5, None),
    ("Thyronorm 50", ["thyronorm"], 210, 5, "bottle", 10, 4, "thyroxine 50mcg"),
    ("Eltroxin 50", ["eltroxin"], 160, 5, "bottle", 5, 4, "thyroxine 50mcg"),
    ("Omez 20", ["omez", "omeprazole"], 65, 5, "strip", 25, 8, "omeprazole 20mg"),
    ("Meftal Spas", ["meftal"], 48, 5, "strip", 20, 8, "mefenamic acid + dicyclomine"),
    ("Cyclopam", ["cyclopam"], 55, 5, "strip", 10, 6, "dicyclomine + paracetamol"),
    ("Norflox TZ", ["norflox"], 105, 5, "strip", 8, 4, "norfloxacin + tinidazole"),
    ("Otrivin Nasal Spray", ["otrivin"], 110, 5, "bottle", 6, 3, "xylometazoline 0.1%"),
]

KIRANA = [
    ("Aashirvaad Atta 5kg", ["atta", "aata", "आटा", "aashirvaad"], 285, 5, "bag", 12, 4, None),
    ("India Gate Basmati 1kg", ["basmati", "chawal", "rice", "चावल"], 150, 5, "kg", 20, 5, None),
    ("Sona Masoori Rice 1kg", ["sona masoori", "arisi", "அரிசி", "biyyam"], 65, 5, "kg", 40, 10, None),
    ("Tata Salt 1kg", ["namak", "salt", "नमक", "uppu", "உப்பு"], 28, 0, "pc", 50, 12, None),
    ("Fortune Sunflower Oil 1L", ["tel", "oil", "तेल", "fortune", "ennai", "எண்ணெய்"], 165, 5, "pc", 24, 6, None),
    ("Saffola Gold 1L", ["saffola"], 210, 5, "pc", 8, 4, None),
    ("Toor Dal 1kg", ["toor dal", "arhar", "dal", "दाल", "paruppu", "பருப்பு"], 160, 0, "kg", 30, 8, None),
    ("Moong Dal 1kg", ["moong"], 135, 0, "kg", 14, 5, None),
    ("Chana Dal 1kg", ["chana dal"], 95, 0, "kg", 3, 5, None),
    ("Sugar 1kg", ["cheeni", "sugar", "चीनी", "shakkar", "sakkarai", "சர்க்கரை"], 46, 5, "kg", 60, 15, None),
    ("Amul Butter 100g", ["butter", "makhan", "amul butter"], 60, 5, "pc", 15, 5, None),
    ("Amul Taaza Milk 500ml", ["doodh", "milk", "दूध", "paal", "பால்"], 28, 5, "pc", 30, 10, None),
    ("Mother Dairy Curd 400g", ["dahi", "curd", "दही", "thayir"], 35, 5, "pc", 4, 6, None),
    ("Britannia Bread", ["bread", "double roti"], 45, 5, "pc", 10, 4, None),
    ("Parle-G 250g", ["parle g", "parle", "biscuit"], 25, 5, "pc", 48, 12, None),
    ("Good Day Cashew", ["good day"], 30, 5, "pc", 24, 8, None),
    ("Maggi 70g", ["maggi", "मैगी", "noodles"], 15, 5, "pc", 80, 20, None),
    ("Tata Tea Gold 500g", ["chai patti", "tea", "चाय", "chai"], 290, 5, "pc", 10, 4, None),
    ("Red Label Tea 250g", ["red label"], 140, 5, "pc", 12, 4, None),
    ("Nescafe Classic 50g", ["nescafe", "coffee", "kaapi"], 175, 5, "pc", 6, 3, None),
    ("Bru Instant 50g", ["bru"], 110, 5, "pc", 8, 3, None),
    ("Surf Excel 1kg", ["surf", "surf excel"], 140, 18, "pc", 15, 5, None),
    ("Rin Bar", ["rin"], 12, 18, "pc", 40, 10, None),
    ("Vim Bar", ["vim"], 10, 18, "pc", 35, 10, None),
    ("Lifebuoy Soap", ["lifebuoy", "sabun", "soap", "साबुन"], 38, 18, "pc", 30, 10, None),
    ("Dove Soap", ["dove"], 60, 18, "pc", 12, 5, None),
    ("Colgate 100g", ["colgate", "paste", "toothpaste"], 55, 18, "pc", 20, 6, None),
    ("Clinic Plus Shampoo 175ml", ["clinic plus", "shampoo"], 120, 18, "pc", 8, 4, None),
    ("Parachute Coconut Oil 250ml", ["parachute", "nariyal tel", "thengai ennai"], 120, 5, "pc", 14, 5, None),
    ("Everest Haldi 100g", ["haldi", "turmeric", "हल्दी", "manjal"], 38, 5, "pc", 20, 6, None),
    ("Everest Chilli Powder 100g", ["mirchi", "lal mirch", "chilli", "milagai"], 45, 5, "pc", 18, 6, None),
    ("MDH Garam Masala 100g", ["garam masala", "masala"], 82, 5, "pc", 10, 4, None),
    ("Jeera 100g", ["jeera", "जीरा", "cumin", "seeragam"], 60, 5, "pc", 2, 4, None),
    ("Rai 100g", ["rai", "sarson", "kadugu"], 25, 5, "pc", 15, 5, None),
    ("Besan 500g", ["besan", "बेसन"], 60, 5, "pc", 12, 4, None),
    ("Sooji 500g", ["sooji", "rava", "suji"], 32, 5, "pc", 14, 4, None),
    ("Poha 500g", ["poha", "aval"], 40, 5, "pc", 10, 4, None),
    ("Kissan Ketchup 500g", ["ketchup", "sauce"], 120, 5, "pc", 6, 3, None),
    ("Haldiram Bhujia 200g", ["bhujia", "namkeen", "haldiram"], 55, 5, "pc", 20, 6, None),
    ("Lays Classic", ["lays", "chips"], 20, 5, "pc", 40, 12, None),
    ("Coca-Cola 750ml", ["coke", "cold drink", "coca cola"], 40, 40, "pc", 24, 8, None),
    ("Frooti 600ml", ["frooti"], 35, 12, "pc", 18, 6, None),
    ("Kinley Water 1L", ["paani", "water", "bisleri"], 20, 18, "pc", 48, 12, None),
    ("Eggs (dozen)", ["anda", "egg", "ande", "muttai"], 84, 0, "dozen", 10, 3, None),
    ("Onion 1kg", ["pyaaz", "kanda", "onion", "vengayam"], 40, 0, "kg", 25, 8, None),
    ("Potato 1kg", ["aloo", "batata", "potato", "urulaikizhangu"], 30, 0, "kg", 30, 8, None),
    ("Agarbatti Cycle", ["agarbatti", "cycle"], 50, 5, "pc", 15, 5, None),
    ("Matchbox (10)", ["machis", "matchbox", "theepetti"], 10, 5, "pack", 30, 8, None),
    ("Harpic 500ml", ["harpic"], 105, 18, "pc", 7, 3, None),
    ("Good Knight Refill", ["good knight", "mosquito"], 85, 18, "pc", 9, 4, None),
]

RESTAURANT = [
    ("Masala Dosa", ["dosa", "dosai", "दोसा", "தோசை"], 90, 5, "plate", 999, 0, None),
    ("Plain Dosa", ["plain dosa", "sada dosa"], 70, 5, "plate", 999, 0, None),
    ("Idli (2)", ["idli", "इडली", "இட்லி"], 50, 5, "plate", 999, 0, None),
    ("Vada (2)", ["vada", "medu vada", "vadai"], 55, 5, "plate", 999, 0, None),
    ("Upma", ["upma"], 60, 5, "plate", 999, 0, None),
    ("Poori Bhaji", ["poori", "puri"], 80, 5, "plate", 999, 0, None),
    ("Chole Bhature", ["chole bhature", "bhature"], 120, 5, "plate", 999, 0, None),
    ("Paneer Butter Masala", ["paneer", "paneer butter masala"], 220, 5, "plate", 999, 0, None),
    ("Dal Makhani", ["dal makhani"], 180, 5, "plate", 999, 0, None),
    ("Dal Tadka", ["dal tadka", "dal fry"], 150, 5, "plate", 999, 0, None),
    ("Veg Biryani", ["biryani", "veg biryani"], 180, 5, "plate", 999, 0, None),
    ("Chicken Biryani", ["chicken biryani"], 240, 5, "plate", 999, 0, None),
    ("Butter Chicken", ["butter chicken"], 280, 5, "plate", 999, 0, None),
    ("Butter Roti", ["roti", "रोटी", "chapati"], 25, 5, "pc", 999, 0, None),
    ("Butter Naan", ["naan", "नान"], 45, 5, "pc", 999, 0, None),
    ("Jeera Rice", ["jeera rice"], 120, 5, "plate", 999, 0, None),
    ("Veg Thali", ["thali", "थाली", "meals", "saapadu"], 160, 5, "plate", 999, 0, None),
    ("Masala Chai", ["chai", "चाय", "tea"], 20, 5, "cup", 999, 0, None),
    ("Filter Coffee", ["coffee", "kaapi", "காபி"], 30, 5, "cup", 999, 0, None),
    ("Sweet Lassi", ["lassi", "लस्सी"], 60, 5, "glass", 999, 0, None),
    ("Buttermilk", ["chaas", "chhach", "mor", "majjige"], 30, 5, "glass", 999, 0, None),
    ("Fresh Lime Soda", ["lime soda", "nimbu soda"], 50, 5, "glass", 999, 0, None),
    ("Gulab Jamun (2)", ["gulab jamun"], 50, 5, "plate", 999, 0, None),
    ("Samosa (2)", ["samosa", "समोसा"], 30, 5, "plate", 999, 0, None),
    ("Pav Bhaji", ["pav bhaji"], 110, 5, "plate", 999, 0, None),
    ("Vada Pav", ["vada pav"], 25, 5, "pc", 999, 0, None),
    ("Pani Puri", ["pani puri", "golgappe"], 40, 5, "plate", 999, 0, None),
    ("Veg Fried Rice", ["fried rice"], 140, 5, "plate", 999, 0, None),
    ("Hakka Noodles", ["noodles", "hakka"], 140, 5, "plate", 999, 0, None),
    ("Gobi Manchurian", ["manchurian", "gobi"], 130, 5, "plate", 999, 0, None),
    ("Mineral Water 1L", ["water", "paani"], 20, 18, "pc", 60, 24, None),
    ("Cold Drink 300ml", ["cold drink", "coke", "pepsi"], 40, 40, "pc", 30, 12, None),
    ("Curd Rice", ["curd rice", "thayir sadam"], 90, 5, "plate", 999, 0, None),
    ("Lemon Rice", ["lemon rice"], 80, 5, "plate", 999, 0, None),
    ("Rava Kesari", ["kesari", "sheera"], 50, 5, "plate", 999, 0, None),
    ("Onion Uttapam", ["uttapam"], 90, 5, "plate", 999, 0, None),
    ("Pesarattu", ["pesarattu"], 80, 5, "plate", 999, 0, None),
    ("Misal Pav", ["misal"], 90, 5, "plate", 999, 0, None),
    ("Dhokla", ["dhokla"], 60, 5, "plate", 999, 0, None),
    ("Kachori", ["kachori"], 30, 5, "pc", 999, 0, None),
    ("Aloo Paratha", ["paratha", "parotta", "पराठा"], 70, 5, "pc", 999, 0, None),
    ("Rajma Chawal", ["rajma"], 140, 5, "plate", 999, 0, None),
    ("Kadhi Chawal", ["kadhi"], 130, 5, "plate", 999, 0, None),
    ("Mutton Curry", ["mutton"], 320, 5, "plate", 999, 0, None),
    ("Fish Fry", ["fish fry", "meen varuval"], 260, 5, "plate", 999, 0, None),
    ("Egg Curry", ["egg curry", "anda curry"], 150, 5, "plate", 999, 0, None),
    ("Ice Cream Scoop", ["ice cream"], 60, 18, "pc", 40, 10, None),
    ("Rasmalai (2)", ["rasmalai"], 80, 5, "plate", 999, 0, None),
    ("Jalebi 100g", ["jalebi"], 50, 5, "plate", 999, 0, None),
    ("Paan", ["paan", "pan"], 30, 18, "pc", 50, 15, None),
]


def _wholesale() -> list[tuple]:
    """Wholesale: kirana lines sold by the case/bag at a pack price."""
    out = []
    for name, aliases, mrp, gst, unit, stock, reorder, salt in KIRANA:
        out.append((f"{name} (case of 10)", aliases, round(mrp * 10 * 0.88), gst, "case",
                    max(2, stock // 3), max(1, reorder // 3), salt))
    return out


CATALOGUES = {"chemist": CHEMIST, "kirana": KIRANA, "wholesale": _wholesale(), "restaurant": RESTAURANT, "general": []}

# Free-text shop descriptions -> the closest tool pack (anything else runs the general pack)
_PACK_WORDS = {
    "chemist": ["medical", "chemist", "pharma", "dawa", "dawai", "medicine", "दवा", "मेडिकल", "மருந்து", "మెడికల్", "ওষুধ", "औषध", "દવા", "ಔಷಧ"],
    "restaurant": ["restaurant", "hotel", "dhaba", "cafe", "café", "canteen", "tea stall", "chai", "mess", "bakery", "sweet",
                   "mithai", "रेस्टोरेंट", "होटल", "ढाबा", "உணவகம்", "హోటల్", "রেস্টুরেন্ট", "હોટલ", "ಹೋಟೆಲ್"],
    "wholesale": ["wholesale", "distributor", "thok", "थोक", "होलसेल", "மொத்த", "హోల్‌సేల్", "পাইকারি", "घाऊक", "ಸಗಟು"],
    "kirana": ["kirana", "grocery", "general store", "provision", "किराना", "மளிகை", "కిరాణా", "মুদি", "किराणा", "કરિયાણા", "ದಿನಸಿ"],
}


def pack_for(category: str) -> str:
    low = (category or "").lower()
    for pack, words in _PACK_WORDS.items():
        if any(w in low for w in words):
            return pack
    return "general"


def add_items(items: list[dict]) -> int:
    """Owner-approved starter items (name, price rupees, unit, gst_rate); no stock."""
    n = 0
    for it in items:
        name = " ".join(str(it.get("name", "")).split())[:80]
        price = float(it.get("price") or 0)
        if not name or price <= 0:
            continue
        gst = float(it.get("gst_rate", 5))
        mrp = round(price * 100)
        with db.tx() as c:
            c.execute("""INSERT INTO items (name, aliases, unit, mrp_paise, cost_paise, gst_rate, reorder_level)
                         VALUES (?, '[]', ?, ?, ?, ?, 5)""",
                      (name, str(it.get("unit") or "pc")[:12], mrp, round(mrp * 0.72 * 100 / (100 + gst)), gst))
        n += 1
    matching.invalidate()
    return n

# (name, aliases, kind, phone, credit_days, opening_rupees, opened_days_ago)
PARTIES = [
    ("Ramesh Sharma", ["Sharma ji", "शर्मा जी", "சர்மா"], "customer", "9810000001", 30, 1200, 10),
    ("Rajesh Verma", [], "customer", "9810000002", 30, 850, 5),
    ("Mukesh Verma", [], "customer", "9810000003", 30, 400, 3),
    ("Anita Gupta", ["Gupta ji", "गुप्ता जी"], "customer", "9810000004", 15, 2300, 42),
    ("Lakshmi Iyer", ["Iyer madam", "லட்சுமி"], "customer", "9810000005", 15, 1650, 35),
    ("Venkat Rao", ["Rao garu", "వెంకట్", "రావు"], "customer", "9810000006", 30, 600, 8),
    ("Subhash Das", ["Das babu", "সুভাষ"], "customer", "9810000007", 30, 950, 12),
    ("Ganesh Patil", ["Patil", "पाटील"], "customer", "9810000008", 30, 300, 4),
    ("Hasmukh Patel", ["Patel bhai", "પટેલ"], "customer", "9810000009", 30, 700, 6),
    ("Manjunath Gowda", ["Gowda", "ಗೌಡ"], "customer", "9810000010", 30, 500, 7),
    ("Mahalaxmi Pharma Distributors", ["mahalaxmi", "mahalakshmi"], "supplier", "9820000001", 30, -8500, 20),
    ("Shree Ganesh Traders", ["ganesh traders", "shree ganesh"], "supplier", "9820000002", 30, -4200, 15),
]


def pin_hash(pin: str) -> str:
    return hashlib.sha256(("galla:" + pin).encode()).hexdigest()


def create_shop(name: str, shop_type: str, language: str, gstin: str | None, pin: str, category: str | None = None) -> None:
    with db.tx() as c:
        c.execute("DELETE FROM shop")
        c.execute("INSERT INTO shop (id, name, shop_type, category, language, gstin, owner_pin_hash) VALUES (1,?,?,?,?,?,?)",
                  (name, shop_type, category, language, gstin, pin_hash(pin)))


def _ts(days_ago: int, hour: int = 11, minute: int = 0) -> str:
    d = datetime.now() - timedelta(days=days_ago)
    return d.replace(hour=hour, minute=minute, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M:%S")


def load_items(shop_type: str, rnd: random.Random) -> None:
    for name, aliases, mrp, gst, unit, stock, reorder, salt in CATALOGUES[shop_type]:
        with db.tx() as c:
            iid = c.execute(
                """INSERT INTO items (name, aliases, salt, unit, mrp_paise, cost_paise, gst_rate, reorder_level)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (name, json.dumps(aliases, ensure_ascii=False), salt, unit, mrp * 100,
                 round(mrp * 100 * 0.72 * 100 / (100 + gst)), gst, reorder)).lastrowid
        if shop_type == "chemist":
            # two batches: an older one (some near expiry) and a fresh one
            near = rnd.random() < 0.15
            exp1 = (date.today() + timedelta(days=rnd.randint(20, 55) if near else rnd.randint(120, 400))).isoformat()
            exp2 = (date.today() + timedelta(days=rnd.randint(420, 720))).isoformat()
            first = max(1, stock // 3)
            ledger.post_opening_stock(iid, first, f"B{iid:03d}A", exp1)
            if stock - first > 0:
                ledger.post_opening_stock(iid, stock - first, f"B{iid:03d}B", exp2)
        else:
            ledger.post_opening_stock(iid, stock, None, None)


def load_parties() -> None:
    for name, aliases, kind, phone, cdays, opening, ago in PARTIES:
        with db.tx() as c:
            pid = c.execute("INSERT INTO parties (name, aliases, kind, phone, credit_days) VALUES (?,?,?,?,?)",
                            (name, json.dumps(aliases, ensure_ascii=False), kind, phone, cdays)).lastrowid
        ledger.CLOCK = _ts(ago, 10)
        try:
            ledger.post_opening_party(pid, opening * 100)
        finally:
            ledger.CLOCK = None


def load_history(rnd: random.Random, days: int = 7) -> None:
    """A week of cash sales so insights and summaries have something to show."""
    items = db.q("SELECT id, mrp_paise FROM items WHERE active = 1")
    if not items:
        return
    popular = items[:8]
    for ago in range(days, 0, -1):
        for k in range(rnd.randint(5, 9)):
            lines = []
            for it in rnd.sample(popular, rnd.randint(1, 3)) + ([rnd.choice(items)] if rnd.random() < 0.4 else []):
                if any(l["item_id"] == it["id"] for l in lines):
                    continue
                qty = rnd.randint(1, 3)
                if ledger.stock_on_hand(it["id"]) - qty < 1:      # sample history never oversells
                    continue
                lines.append({"item_id": it["id"], "qty": qty})
            if not lines:
                continue
            ledger.CLOCK = _ts(ago, 9 + k, rnd.randint(0, 59))
            try:
                ledger.post_sale(ledger.compute_sale(None, lines, "cash"))
            finally:
                ledger.CLOCK = None


def seed_sample(shop_type: str, with_history: bool = True) -> None:
    rnd = random.Random(42)
    load_items(shop_type, rnd)
    load_parties()
    if with_history:
        load_history(rnd)
    matching.invalidate()


def demo(path=None, shop_type: str = "chemist", language: str = "hi") -> None:
    """Fresh DB with a seeded chemist shop. PIN 1234."""
    db.reset(path)
    create_shop("Shree Ram Medical", shop_type, language, "27ABCDE1234F1Z5", "1234")
    seed_sample(shop_type)
