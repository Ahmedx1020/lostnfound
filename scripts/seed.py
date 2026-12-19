#!/usr/bin/env python3
"""Generate a realistic synthetic FindIt dataset.

    python scripts/seed.py --reset              # full size (proposal numbers)
    python scripts/seed.py --reset --scale 0.2  # smaller and faster
"""
import argparse
import math
import random
import string
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bson import ObjectId  # noqa: E402
from faker import Faker  # noqa: E402

from findit.auth import hash_password  # noqa: E402
from findit.crud import point  # noqa: E402
from findit.db import get_db, setup_database  # noqa: E402
from findit.matching import find_matches  # noqa: E402

NOW = datetime.now(timezone.utc)
PKT = timezone(timedelta(hours=5))
CAMPUS = (67.0645, 24.9320)
TARGET_LOCATIONS = 150

CAMPUS_SPOTS = [
    ("Central Library, Ground Floor", "library"), ("Central Library, Reading Hall", "library"),
    ("Main Cafeteria", "cafeteria"), ("Student Food Court", "cafeteria"), ("Block A, Security Office", "office"),
    ("Block B, Classrooms", "academic"), ("Block C, Computer Labs", "lab"), ("Block D, Lecture Halls", "academic"),
    ("Auditorium", "hall"), ("Sports Complex", "sports"), ("Campus Mosque", "mosque"), ("Admin Block", "office"),
    ("Main Gate", "gate"), ("Back Gate", "gate"), ("Student Parking", "parking"), ("Point Bus Stop", "bus_stop"),
    ("Girls Common Room", "common_room"), ("Boys Common Room", "common_room"), ("Photocopy Shop", "shop"),
    ("Medical Centre", "clinic"),
]
# Approximate real coordinates (lon, lat)
CITY_PLACES = [
    ("University of Karachi", "university", "Gulshan-e-Iqbal", 67.1140, 24.9420),
    ("NED University", "university", "Gulshan-e-Iqbal", 67.1110, 24.9330),
    ("FAST NUCES Karachi", "university", "Shah Latif Town", 67.2646, 24.8569),
    ("Dolmen Mall Clifton", "mall", "Clifton", 67.0297, 24.8022),
    ("Dolmen Mall Tariq Road", "mall", "PECHS", 67.0619, 24.8727),
    ("Lucky One Mall", "mall", "FB Area", 67.0870, 24.9325),
    ("Ocean Mall", "mall", "Clifton", 67.0335, 24.8250),
    ("Millennium Mall", "mall", "Gulistan-e-Jauhar", 67.1120, 24.9000),
    ("Saddar Bazaar", "market", "Saddar", 67.0300, 24.8560),
    ("Empress Market", "market", "Saddar", 67.0290, 24.8600),
    ("Hyderi Market", "market", "North Nazimabad", 67.0410, 24.9370),
    ("Zamzama Boulevard", "market", "DHA", 67.0390, 24.8140),
    ("Karachi Cantonment Station", "station", "Saddar", 67.0400, 24.8490),
    ("Jinnah International Airport", "airport", "Malir", 67.1608, 24.9065),
    ("Numaish BRT Station", "bus_stop", "Numaish", 67.0350, 24.8730),
    ("Nagan Chowrangi", "bus_stop", "North Karachi", 67.0650, 24.9640),
    ("Gulshan Chowrangi", "bus_stop", "Gulshan-e-Iqbal", 67.0930, 24.9240),
    ("Sea View Beach", "park", "Clifton", 67.0400, 24.7930),
    ("Frere Hall", "park", "Saddar", 67.0330, 24.8478),
    ("Mazar-e-Quaid", "landmark", "Jamshed Town", 67.0409, 24.8752),
    ("Port Grand", "food_street", "Keamari", 66.9860, 24.8440),
    ("Boat Basin Food Street", "food_street", "Clifton", 67.0300, 24.8140),
    ("Aga Khan University Hospital", "hospital", "Stadium Road", 67.0750, 24.8920),
    ("Civil Hospital Karachi", "hospital", "Saddar", 67.0100, 24.8590),
    ("Karachi Zoo", "park", "Garden", 67.0230, 24.8760),
    ("National Stadium", "sports", "Stadium Road", 67.0770, 24.8960),
    ("Expo Centre", "hall", "Gulshan-e-Iqbal", 67.0830, 24.9030),
    ("Imtiaz Supermarket Bahadurabad", "market", "Bahadurabad", 67.0720, 24.8820),
]
SUB_SPOTS = [("Main Entrance", "gate"), ("Parking", "parking"), ("Food Court", "cafeteria"),
             ("Bus Stop", "bus_stop"), ("Washroom Area", "other")]

FIRST = ["Ahmed", "Ali", "Hamza", "Usman", "Bilal", "Fatima", "Ayesha", "Zainab", "Hira", "Sana", "Saad",
         "Hassan", "Hussain", "Maryam", "Iqra", "Areeba", "Danish", "Fahad", "Kashif", "Mahnoor", "Noor",
         "Rabia", "Sara", "Umair", "Waqas", "Zara", "Rayyan", "Ilsa", "Murtaza", "Taha", "Anas", "Mehwish",
         "Komal", "Shahzaib", "Faizan", "Laiba", "Eman", "Huzaifa", "Ibrahim", "Khadija"]
LAST = ["Khan", "Ahmed", "Siddiqui", "Qureshi", "Hussain", "Shaikh", "Malik", "Raza", "Baig", "Ansari",
        "Memon", "Abbasi", "Hashmi", "Javed", "Iqbal", "Farooqui", "Rizvi", "Mirza", "Chaudhry", "Butt"]

CATEGORY_WEIGHTS = {"phone": .16, "wallet": .14, "id_card": .13, "keys": .12, "bag": .10, "laptop": .05,
                    "bottle": .10, "book": .08, "earphones": .08, "watch": .04}

COLOR_VARIANTS = {
    "black": ["black", "dark", "jet black"], "white": ["white", "off-white"], "blue": ["blue", "light blue"],
    "red": ["red", "maroon"], "grey": ["grey", "gray"], "silver": ["silver", "grey metallic"],
    "brown": ["brown", "dark brown", "tan"], "green": ["green", "olive green"], "pink": ["pink", "light pink"],
    "golden": ["golden", "gold"], "navy": ["navy", "dark blue"],
}

SPEC = {
    "phone": {"nouns": ["phone", "mobile phone", "smartphone", "cell phone", "mobile"],
              "brands": ["Samsung", "iPhone", "Infinix", "Tecno", "Oppo", "Vivo", "Xiaomi", "Realme"],
              "colors": ["black", "blue", "silver", "golden", "white", "green"],
              "features": [("a cracked screen", "a broken screen"), ("a transparent back cover", "a clear case"),
                           ("a sticker on the back", "a sticker at the back"), ("a pop socket", "a phone grip"),
                           ("a black silicone cover", "a dark rubber case")],
              "hints": [("Lock screen wallpaper is a photo of mountains", "Lock screen shows mountains"),
                        ("Name Ali engraved on the back cover", "Back cover engraved with Ali"),
                        ("SIM tray is slightly bent", "SIM tray looks bent"),
                        ("Small crack on the camera lens", "Camera lens has a crack")]},
    "wallet": {"nouns": ["wallet", "purse", "card holder", "billfold"],
               "brands": ["Bonanza", "Leather Craft", "Levis", ""],
               "colors": ["black", "brown", "navy", "red"],
               "features": [("my student ID card", "a university card"), ("some cash", "some money"),
                            ("two bank cards", "ATM cards"), ("a family photo", "a photo"),
                            ("visiting cards", "business cards")],
               "hints": [("Contains a photo of a cat in the back pocket", "Cat photo in back pocket"),
                         ("A 50 rupee note folded into a triangle", "Rs 50 note folded into triangle"),
                         ("Receipt from Imtiaz supermarket inside", "Imtiaz receipt inside"),
                         ("Coin pocket zip is broken", "Broken zip on coin pocket")]},
    "id_card": {"nouns": ["student ID card", "university card", "CNIC", "ID card", "identity card"],
                "brands": [""], "colors": ["blue", "white", "green"],
                "features": [("a blue lanyard", "a blue strap"), ("a plastic card holder", "a card cover"),
                             ("my photo on it", "a photo of the owner"), ("a hole punched at the top", "a punched hole")],
                "hints": [("Signature on the back is smudged", "Smudged signature on back"),
                          ("Small star sticker on the corner", "Star sticker in corner"),
                          ("Library barcode is scratched", "Barcode scratched")]},
    "keys": {"nouns": ["keys", "bunch of keys", "key ring", "keychain with keys"],
             "brands": [""], "colors": ["silver", "golden", "black"],
             "features": [("a car key", "a car remote key"), ("a small teddy keychain", "a teddy bear key ring"),
                          ("a bottle opener", "an opener on the ring"), ("a red tag", "a red label")],
             "hints": [("One key has blue nail polish on it", "Blue paint on one key"),
                       ("Toyota logo on the remote", "Remote has Toyota logo"),
                       ("Tag says Room 12", "Label reads Room 12")]},
    "bag": {"nouns": ["backpack", "bag", "rucksack", "laptop bag", "handbag", "tote bag"],
            "brands": ["Nike", "Adidas", "Puma", "Samsonite", ""],
            "colors": ["black", "grey", "navy", "blue", "red", "brown", "pink"],
            "features": [("my notebooks", "some notebooks"), ("a charger", "a charging cable"),
                         ("a lunch box", "a tiffin box"), ("a water bottle in the side pocket", "a bottle in the side pocket"),
                         ("a keychain on the zip", "a key ring on the zip")],
            "hints": [("Inner pocket has a chemistry assignment with my name", "Chemistry assignment inside"),
                      ("Torn lining near the bottom", "Lining torn at bottom"),
                      ("A small Pakistan flag badge on the strap", "Flag badge on strap")]},
    "laptop": {"nouns": ["laptop", "notebook computer", "laptop computer"],
               "brands": ["Dell", "HP", "Lenovo", "Apple MacBook", "Asus", "Acer"],
               "colors": ["silver", "black", "grey"],
               "features": [("stickers on the lid", "stickers on the top cover"), ("a sleeve cover", "a padded sleeve"),
                            ("a scratched corner", "a dented corner"), ("its charger", "a charger")],
               "hints": [("Wallpaper is the Karachi skyline", "Wallpaper shows city skyline"),
                         ("The F5 key is missing", "F5 key missing"),
                         ("Login username is rayyan.a", "Login user rayyan.a")]},
    "bottle": {"nouns": ["water bottle", "bottle", "flask", "tumbler"],
               "brands": ["Milton", "Cello", "Stanley", ""],
               "colors": ["blue", "pink", "black", "green", "silver"],
               "features": [("a dent at the bottom", "a dented base"), ("stickers on it", "stickers"),
                            ("a straw lid", "a straw cap"), ("a carry strap", "a handle strap")],
               "hints": [("Initials MH written with marker", "Marked MH"),
                         ("Lid is from a different bottle", "Lid does not match bottle"),
                         ("Half full of green tea", "Green tea inside")]},
    "book": {"nouns": ["book", "textbook", "notebook", "register"],
             "brands": [""], "colors": ["blue", "red", "green", "black", "white"],
             "features": [("my handwritten notes", "handwritten notes inside"), ("a brown paper cover", "a paper cover"),
                          ("highlighted pages", "highlighting on pages"), ("a bookmark", "a bookmark inside")],
             "hints": [("Name written on page 1 in green ink", "Name on first page in green ink"),
                       ("Page 50 is torn", "Torn page in the middle"),
                       ("A bus ticket used as a bookmark", "Bus ticket bookmark")]},
    "earphones": {"nouns": ["earbuds", "earphones", "headphones", "wireless earbuds", "handsfree"],
                  "brands": ["Apple AirPods", "Samsung", "Audionic", "JBL", "Xiaomi"],
                  "colors": ["white", "black", "blue"],
                  "features": [("a charging case", "a case"), ("a silicone cover on the case", "a rubber case cover"),
                               ("a scratch on the case", "a scratched case"), ("a keychain hook", "a hook clip")],
                  "hints": [("Bluetooth name shows Hamza Buds", "Bluetooth name Hamza Buds"),
                            ("Left bud has a small crack", "Crack on left earbud"),
                            ("Smiley drawn inside the lid", "Smiley inside lid")]},
    "watch": {"nouns": ["watch", "wristwatch", "smartwatch"],
              "brands": ["Casio", "Apple Watch", "Xiaomi", "Titan", "Fossil", ""],
              "colors": ["black", "silver", "golden", "brown"],
              "features": [("a leather strap", "a leather band"), ("a metal chain strap", "a steel strap"),
                           ("a scratched glass", "a scratch on the glass"), ("a silicone strap", "a rubber strap")],
                                         "hints": [("Engraved Happy Birthday S on the back", "Back engraved Happy Birthday S"),
                        ("Time is set 5 minutes ahead", "Running 5 minutes fast"),
                        ("Extra hole punched in the strap", "Extra strap hole")]},
}

OWNER_TEMPLATES = [
    "I lost my {color} {brand_sp}{noun} near {place}. It has {f1}.",
    "Lost my {color} {noun}{brand_par} somewhere around {place} in the {daypart}. It has {f1} and {f2}.",
    "My {color} {noun} went missing at {place}. It has {f1}. Please contact me if found.",
    "Can't find my {brand_sp}{noun}, {color} colour, last seen at {place} in the {daypart}. It has {f1}.",
]
FINDER_TEMPLATES = [
    "Found a {color} {noun}{brand_par} {where} at {place}. It has {f1}.",
    "{Color} {noun} found lying {where} near {place}, with {f1}.",
    "Someone left a {color} {brand_sp}{noun} {where} in {place}. It has {f1} and {f2}.",
    "{Color} {noun} handed in after being found {where} at {place}. Noticed {f1}.",
]
WHERE = ["on a bench", "under a table", "near the entrance", "in the washroom", "on the floor",
         "in a classroom", "at the counter", "in the parking area", "on a chair", "near the stairs"]
HOUR_WEIGHTS = [0.2, 0.1, 0.1, 0.1, 0.1, 0.2, 0.5, 1.5, 3, 4, 4.5, 4.5, 5, 5, 4.5, 4, 3.5, 3, 2.5, 2, 1.5, 1, 0.6, 0.3]
PHONE_MODELS = ["A14", "A54", "Note 30", "Spark 20", "Reno 8", "Y21", "Redmi 12", "C55", "13", "14 Pro", "15"]
LAPTOP_MODELS = ["Inspiron 15", "Pavilion 14", "ThinkPad E14", "Air M1", "VivoBook 15", "Aspire 5"]


# ---------------- helpers ----------------

def jitter(lon, lat, meters, rng):
    r = meters * math.sqrt(rng.random())
    theta = rng.uniform(0, 2 * math.pi)
    dlat = (r * math.sin(theta)) / 111_320
    dlon = (r * math.cos(theta)) / (111_320 * math.cos(math.radians(lat)))
    return round(lon + dlon, 6), round(lat + dlat, 6)


def random_time(rng, start_days_ago, end_days_ago):
    """Random datetime between start_days_ago and end_days_ago, skewed to recent, realistic hours."""
    span = start_days_ago - end_days_ago
    days_ago = end_days_ago + span * (rng.random() ** 1.3)
    day = (NOW - timedelta(days=days_ago)).astimezone(PKT)
    hour = rng.choices(range(24), HOUR_WEIGHTS)[0]
    local = day.replace(hour=hour, minute=rng.randint(0, 59), second=0, microsecond=0)
    return min(local.astimezone(timezone.utc), NOW - timedelta(hours=1))


def daypart(dt):
    h = dt.astimezone(PKT).hour
    return "morning" if h < 12 else "afternoon" if h < 17 else "evening"


def clamp(dt):
    return min(dt, NOW - timedelta(minutes=5))


def build_locations(rng):
    locs = []
    for name, typ in CAMPUS_SPOTS:
        lon, lat = CAMPUS if name.startswith("Central Library, Ground") else jitter(*CAMPUS, 350, rng)
        locs.append({"name": name, "type": typ, "area": "Main Campus", "group": "campus", "lon": lon, "lat": lat})
    subs = []
    for name, typ, area, lon, lat in CITY_PLACES:
        locs.append({"name": name, "type": typ, "area": area, "group": name, "lon": lon, "lat": lat})
        for sub, styp in SUB_SPOTS:
            slon, slat = jitter(lon, lat, 300, rng)
            subs.append({"name": f"{name} - {sub}", "type": styp, "area": area, "group": name,
                         "lon": slon, "lat": slat})
    rng.shuffle(subs)
    locs.extend(subs[: max(0, TARGET_LOCATIONS - len(locs))])
    for loc in locs:
        loc["_id"] = ObjectId()
        loc["weight"] = rng.paretovariate(1.6) * (2.5 if loc["group"] == "campus" else 1.0)
    return locs


def stored_at(rng, loc):
    if loc["group"] == "campus":
        return rng.choice(["Security Office, Block A", "Lost & Found Desk, Admin Block"])
    return f"{loc['group']} - Help Desk"


def make_attributes(rng, fake, cat, color, brand):
    if cat == "phone":
        return {"brand": brand, "model": rng.choice(PHONE_MODELS), "color": color,
                "imei": "".join(rng.choices(string.digits, k=15))}
    if cat == "wallet":
        return {"color": color, "material": rng.choice(["leather", "fabric", "synthetic"]),
                "contents": rng.sample(["cash", "cards", "CNIC", "photos", "receipts"], 2)}
    if cat == "id_card":
        return {"issuer": rng.choice(["University", "NADRA", "Office"]),
                "nameOnCard": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
                "idNumber": f"42{rng.randint(100, 999)}-{rng.randint(1000000, 9999999)}-{rng.randint(1, 9)}"}
    if cat == "keys":
        return {"keyCount": rng.randint(1, 6), "keychain": rng.choice(["teddy", "metal ring", "leather tag", "none"]),
                "color": color}
    if cat == "bag":
        return {"color": color, "size": rng.choice(["small", "medium", "large"]),
                "material": rng.choice(["nylon", "leather", "canvas", "polyester"]), "brand": brand or "unknown"}
    if cat == "laptop":
        return {"brand": brand, "model": rng.choice(LAPTOP_MODELS), "color": color,
                "serialNumber": fake.bothify("??#####??#").upper()}
    if cat == "bottle":
        return {"brand": brand or "unknown", "color": color, "capacityMl": rng.choice([500, 750, 1000])}
    if cat == "book":
        return {"bookTitle": fake.catch_phrase().title(),
                "subject": rng.choice(["Database Systems", "Calculus", "Physics", "Economics", "English"]),
                "color": color}
    if cat == "earphones":
        return {"brand": brand, "type": rng.choice(["wireless", "wired"]), "color": color}
    return {"brand": brand or "unknown", "strap": rng.choice(["leather", "metal", "silicone"]), "color": color}


def build_item(rng, fake, cat):
    spec = SPEC[cat]
    color, brand = rng.choice(spec["colors"]), rng.choice(spec["brands"])
    return {"cat": cat, "spec": spec, "color": color, "brand": brand,
            "feats": rng.sample(spec["features"], 2), "hint": rng.choice(spec["hints"]),
            "attrs": make_attributes(rng, fake, cat, color, brand)}


def _brand_parts(brand):
    return (f"{brand} " if brand else ""), (f" ({brand})" if brand else "")


def make_lost(rng, item, user_id, loc, lost_at):
    noun = rng.choice(item["spec"]["nouns"])
    brand_sp, brand_par = _brand_parts(item["brand"])
    desc = rng.choice(OWNER_TEMPLATES).format(
        color=item["color"], noun=noun, brand_sp=brand_sp, brand_par=brand_par, place=loc["name"],
        f1=item["feats"][0][0], f2=item["feats"][1][0], daypart=daypart(lost_at))
    lon, lat = jitter(loc["lon"], loc["lat"], 150, rng)
    return {"_id": ObjectId(), "userId": user_id, "category": item["cat"],
            "title": f"{item['color'].capitalize()} {brand_sp}{noun}", "description": desc,
            "attributes": dict(item["attrs"]), "lastSeenLocation": point(lon, lat),
            "locationId": loc["_id"], "locationName": loc["name"], "lostDate": lost_at, "status": "open",
            "verificationHint": item["hint"][0],
            "createdAt": clamp(lost_at + timedelta(minutes=rng.randint(10, 600)))}


def make_found(rng, item, finder_id, loc, found_at):
    color2 = rng.choice(COLOR_VARIANTS.get(item["color"], [item["color"]]))
    noun = rng.choice(item["spec"]["nouns"])
    brand = item["brand"] if rng.random() < 0.5 else ""
    brand_sp, brand_par = _brand_parts(brand)
    desc = rng.choice(FINDER_TEMPLATES).format(
        color=color2, Color=color2.capitalize(), noun=noun, brand_sp=brand_sp, brand_par=brand_par,
        where=rng.choice(WHERE), place=loc["name"], f1=item["feats"][0][1], f2=item["feats"][1][1])
    attrs = {k: v for k, v in item["attrs"].items() if k == "color" or rng.random() < 0.6}
    if "imei" in attrs and rng.random() < 0.7:
        attrs.pop("imei")
    lon, lat = jitter(loc["lon"], loc["lat"], 120, rng)
    created = clamp(found_at + timedelta(minutes=rng.randint(5, 240)))
    return {"_id": ObjectId(), "finderId": finder_id, "category": item["cat"],
            "title": f"{color2.capitalize()} {brand_sp}{noun}", "description": desc, "attributes": attrs,
            "foundLocation": point(lon, lat), "locationId": loc["_id"], "locationName": loc["name"],
            "foundDate": found_at, "storedAt": stored_at(rng, loc), "status": "unclaimed",
            "statusHistory": [{"status": "reported", "at": created}], "privateNotes": item["hint"][1],
            "createdAt": created}


def insert_batches(coll, docs, size=2000):
    for i in range(0, len(docs), size):
        coll.insert_many(docs[i:i + size], ordered=False)


# ---------------- main generation ----------------

def build_users(rng, n_users):
    demo = [("FindIt Admin", "admin@findit.pk", "Admin@123", "admin"),
            ("Desk Staff", "staff@findit.pk", "Staff@123", "staff"),
            ("Demo Student", "student@findit.pk", "Student@123", "user")]
    users = [{"_id": ObjectId(), "name": n, "email": e, "phone": "0300-0000000", "role": r,
              "passwordHash": hash_password(p), "createdAt": NOW - timedelta(days=400)} for n, e, p, r in demo]
    common_hash = hash_password("password123", rounds=10)
    for i in range(n_users - len(demo)):
        first, last = rng.choice(FIRST), rng.choice(LAST)
        users.append({"_id": ObjectId(), "name": f"{first} {last}", "email": f"{first}.{last}{i}@example.com".lower(),
                      "phone": "03" + "".join(rng.choices(string.digits, k=9)),
                      "role": "staff" if i < 20 else "user", "passwordHash": common_hash,
                      "createdAt": NOW - timedelta(days=rng.uniform(30, 400))})
    return users


def proposal_wallet_pair(student_id, staff_id, library):
    """The exact example from the proposal: ready for the live demo."""
    lost_at = (NOW - timedelta(days=2)).astimezone(PKT).replace(hour=12, minute=0, second=0, microsecond=0)
    lost_at = lost_at.astimezone(timezone.utc)
    found_at = lost_at + timedelta(hours=2, minutes=30)
    lost = {"_id": ObjectId(), "userId": student_id, "category": "wallet", "title": "Lost dark wallet",
            "description": "Dark leather wallet containing my student ID card and some money, lost near library",
            "attributes": {"color": "black", "material": "leather"},
            "lastSeenLocation": point(67.0650, 24.9325), "locationId": library["_id"],
            "locationName": library["name"], "lostDate": lost_at, "status": "open",
            "verificationHint": "Contains a photo of a cat in the back pocket", "createdAt": lost_at + timedelta(hours=1)}
    found = {"_id": ObjectId(), "finderId": staff_id, "category": "wallet", "title": "Black leather wallet",
             "description": "Black leather wallet with some cash and a university card, found under a table "
                            "at Central Library",
             "attributes": {"color": "black", "material": "leather", "brand": "unknown"},
             "foundLocation": point(67.0645, 24.9320), "locationId": library["_id"],
             "locationName": library["name"], "foundDate": found_at, "storedAt": "Security Office, Block A",
             "status": "unclaimed", "statusHistory": [{"status": "reported", "at": found_at + timedelta(minutes=30)}],
             "privateNotes": "Cat photo in back pocket", "createdAt": found_at + timedelta(minutes=30)}
    return lost, found


def generate(rng, fake, scale, locs, users):
    admin_staff = [u["_id"] for u in users if u["role"] in ("staff", "admin")]
    student_id = next(u["_id"] for u in users if u["email"] == "student@findit.pk")
    user_ids = [u["_id"] for u in users if u["role"] == "user" and u["_id"] != student_id]
    weights = [l["weight"] for l in locs]
    groups = {}
    for loc in locs:
        groups.setdefault(loc["group"], []).append(loc)
    cats, cat_w = list(CATEGORY_WEIGHTS), list(CATEGORY_WEIGHTS.values())

    def pick_loc():
        return rng.choices(locs, weights)[0]

    def pick_cat():
        return rng.choices(cats, cat_w)[0]

    n_lost, n_found = int(10000 * scale), int(8000 * scale)
    n_pairs, n_approved = int(4500 * scale), int(3000 * scale)
    n_pending, n_rejected = int(500 * scale), int(500 * scale)
    lost_docs, found_docs, claim_docs, truth = [], [], [], []

    for k in range(n_pairs):
        item = build_item(rng, fake, pick_cat())
        lost_loc = pick_loc()
        found_loc = lost_loc if rng.random() < 0.65 else rng.choice(groups[lost_loc["group"]])
        if k < n_approved:
            lost_at = random_time(rng, 360, 30)
        elif k < n_approved + n_pending:
            lost_at = random_time(rng, 40, 3)
        else:
            lost_at = random_time(rng, 45, 1)
        found_at = clamp(lost_at + timedelta(hours=rng.uniform(0.5, 96)))
        owner = rng.choice(user_ids)
        if 0 <= k - n_approved - n_pending < 3:
            owner = student_id  # demo student gets a few open reports with real matches
        finder = rng.choice(user_ids + admin_staff)
        lost = make_lost(rng, item, owner, lost_loc, lost_at)
        found = make_found(rng, item, finder, found_loc, found_at)

        if k < n_approved:
            claim_at = clamp(found_at + timedelta(hours=rng.uniform(2, 120)))
            handover = clamp(claim_at + timedelta(hours=rng.uniform(1, 72)))
            staff = rng.choice(admin_staff)
            lost.update(status="closed", closedAt=handover, recoveredFoundItemId=found["_id"])
            found.update(status="returned", returnedTo=owner, returnedAt=handover)
            found["statusHistory"] += [{"status": "claim_pending", "at": claim_at},
                                       {"status": "returned", "at": handover}]
            claim_docs.append({"lostReportId": lost["_id"], "foundItemId": found["_id"], "claimantId": owner,
                               "verificationAnswers": {"hiddenDetail": item["hint"][0],
                                                       "extraDetails": f"It has {item['feats'][0][0]}."},
                               "status": "approved", "createdAt": claim_at, "approvedBy": staff,
                               "decidedAt": handover, "handedOverAt": handover})
        elif k < n_approved + n_pending:
            claim_at = clamp(found_at + timedelta(hours=rng.uniform(1, 48)))
            lost["status"] = "claimed"
            found["status"] = "claim_pending"
            found["statusHistory"].append({"status": "claim_pending", "at": claim_at})
            claim_docs.append({"lostReportId": lost["_id"], "foundItemId": found["_id"], "claimantId": owner,
                               "verificationAnswers": {"hiddenDetail": item["hint"][0],
                                                       "extraDetails": f"It has {item['feats'][0][0]}."},
                               "status": "pending", "createdAt": claim_at})
        lost_docs.append(lost)
        found_docs.append(found)
        truth.append({"lostReportId": lost["_id"], "foundItemId": found["_id"]})

    library = next(l for l in locs if l["name"].startswith("Central Library, Ground"))
    wl, wf = proposal_wallet_pair(student_id, admin_staff[0], library)
    lost_docs.append(wl)
    found_docs.append(wf)
    truth.append({"lostReportId": wl["_id"], "foundItemId": wf["_id"]})

    unpaired_lost = [make_lost(rng, build_item(rng, fake, pick_cat()), rng.choice(user_ids), pick_loc(),
                               random_time(rng, 365, 1)) for _ in range(max(0, n_lost - len(lost_docs)))]
    unpaired_found = [make_found(rng, build_item(rng, fake, pick_cat()), rng.choice(user_ids + admin_staff),
                                 pick_loc(), random_time(rng, 365, 1)) for _ in range(max(0, n_found - len(found_docs)))]

    by_cat = {}
    for f in unpaired_found:
        by_cat.setdefault(f["category"], []).append(f)
    for _ in range(n_rejected):
        lost = rng.choice(unpaired_lost)
        candidates = by_cat.get(lost["category"])
        if not candidates:
            continue
        found = rng.choice(candidates)
        created = clamp(max(lost["lostDate"], found["foundDate"]) + timedelta(hours=rng.uniform(1, 72)))
        claim_docs.append({"lostReportId": lost["_id"], "foundItemId": found["_id"], "claimantId": lost["userId"],
                           "verificationAnswers": {"hiddenDetail": lost["verificationHint"]},
                           "status": "rejected", "createdAt": created,
                           "decidedAt": clamp(created + timedelta(hours=6)), "decidedBy": rng.choice(admin_staff),
                           "rejectReason": "Verification details did not match"})

    open_pair_lost_ids = [t["lostReportId"] for t, l in zip(truth, lost_docs) if l["status"] == "open"]
    return (lost_docs + unpaired_lost, found_docs + unpaired_found, claim_docs, truth,
            open_pair_lost_ids, [l["_id"] for l in unpaired_lost])


def seed_matches(db, lost_ids, workers):
    total, done = 0, 0
    with ThreadPoolExecutor(workers) as ex:
        for n in ex.map(lambda lid: len(find_matches(db, lid, "lost_to_found", save=True, limit=10, min_score=20)),
                        lost_ids):
            total += n
            done += 1
            if done % 100 == 0:
                print(f"  matched {done}/{len(lost_ids)} reports ({total} matches)")
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="drop all FindIt collections first")
    ap.add_argument("--scale", type=float, default=1.0, help="1.0 = proposal size")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    db = get_db()
    if args.reset:
        for name in db.list_collection_names():
            db.drop_collection(name)
        print("Dropped existing collections.")
    elif "lostReports" in db.list_collection_names() and db.lostReports.estimated_document_count():
        print("Database already has data. Use --reset to rebuild.")
        return
    setup_database(db)

    t0 = time.time()
    rng = random.Random(args.seed)
    Faker.seed(args.seed)
    fake = Faker()

    users = build_users(rng, max(50, int(2000 * args.scale)))
    insert_batches(db.users, users)
    print(f"users: {len(users)}")

    locs = build_locations(rng)
    db.locations.insert_many([{"_id": l["_id"], "name": l["name"], "type": l["type"], "area": l["area"],
                               "coordinates": point(l["lon"], l["lat"])} for l in locs])
    print(f"locations: {len(locs)}")

    lost, found, claim_docs, truth, open_pair_ids, unpaired_ids = generate(rng, fake, args.scale, locs, users)
    insert_batches(db.lostReports, lost)
    insert_batches(db.foundItems, found)
    insert_batches(db.claims, claim_docs)
    insert_batches(db.seedTruth, truth)
    print(f"lostReports: {len(lost)}  foundItems: {len(found)}  claims: {len(claim_docs)}")

    target = int(1500 * args.scale)
    extra = rng.sample(unpaired_ids, max(0, min(len(unpaired_ids), target - len(open_pair_ids))))
    print(f"Running matching pipeline for {len(open_pair_ids) + len(extra)} lost reports…")
    n = seed_matches(db, open_pair_ids + extra, args.workers)
    print(f"matches: {n}")
    print(f"Done in {time.time() - t0:.0f}s. Demo logins: admin@findit.pk/Admin@123, "
          f"staff@findit.pk/Staff@123, student@findit.pk/Student@123")


if __name__ == "__main__":
    main()