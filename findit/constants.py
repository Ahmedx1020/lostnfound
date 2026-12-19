"""Shared constants used across the FindIt app and the seed script."""

CATEGORIES = ["phone", "wallet", "id_card", "keys", "bag", "laptop", "bottle", "book", "earphones", "watch"]

CATEGORY_LABELS = {
    "phone": "📱 Phone", "wallet": "👛 Wallet", "id_card": "🪪 ID card", "keys": "🔑 Keys",
    "bag": "🎒 Bag", "laptop": "💻 Laptop", "bottle": "🧴 Bottle", "book": "📚 Book",
    "earphones": "🎧 Earphones", "watch": "⌚ Watch",
}

# Flexible schema: every category stores different attributes in the same collection.
CATEGORY_ATTRIBUTES = {
    "phone": ["brand", "model", "color", "imei"],
    "wallet": ["color", "material", "contents"],
    "id_card": ["issuer", "nameOnCard", "idNumber"],
    "keys": ["keyCount", "keychain", "color"],
    "bag": ["color", "size", "material", "brand"],
    "laptop": ["brand", "model", "color", "serialNumber"],
    "bottle": ["brand", "color", "capacityMl"],
    "book": ["bookTitle", "subject", "color"],
    "earphones": ["brand", "type", "color"],
    "watch": ["brand", "strap", "color"],
}

ATTRIBUTE_LABELS = {
    "brand": "Brand", "model": "Model", "color": "Colour", "imei": "IMEI (hidden)",
    "material": "Material", "contents": "Contents", "issuer": "Issued by",
    "nameOnCard": "Name on card", "idNumber": "ID number (hidden)", "keyCount": "Number of keys",
    "keychain": "Keychain", "size": "Size", "serialNumber": "Serial number (hidden)",
    "capacityMl": "Capacity (ml)", "bookTitle": "Book title", "subject": "Subject",
    "type": "Type", "strap": "Strap",
}

ROLES = ["user", "staff", "admin"]
LOST_STATUSES = ["open", "claimed", "closed", "cancelled"]
FOUND_STATUSES = ["unclaimed", "claim_pending", "returned", "flagged_for_donation", "donated", "disposed"]
CLAIM_STATUSES = ["pending", "approved", "rejected"]
OPEN_LOST = ["open", "claimed"]
AVAILABLE_FOUND = ["unclaimed", "claim_pending"]

LOCATION_TYPES = [
    "library", "cafeteria", "office", "academic", "lab", "hall", "sports", "mosque", "gate",
    "parking", "bus_stop", "common_room", "shop", "clinic", "university", "mall", "market",
    "station", "airport", "park", "landmark", "food_street", "hospital", "other",
]

SENSITIVE_ATTRIBUTES = ["imei", "idNumber", "serialNumber"]
SENSITIVE_FIELDS = ["verificationHint", "privateNotes"] + [f"attributes.{a}" for a in SENSITIVE_ATTRIBUTES]

STOPWORDS = set("""
a an and are around as at be been but by can cant could did do does for from had has have her his
i in inside is it its just left lost found lying me my near nearby no not of on or our out please
some somewhere someone that the their them there this to under very was we were with without you
your one item items colour color went missing last seen find contact if
""".split())

# Synonym expansion lets "dark purse" match "black wallet".
SYNONYMS = {
    "wallet": ["purse", "billfold", "cardholder"], "purse": ["wallet", "handbag"],
    "billfold": ["wallet"],
    "phone": ["mobile", "smartphone", "cellphone"], "mobile": ["phone", "smartphone"],
    "smartphone": ["phone", "mobile"], "cell": ["phone", "mobile"],
    "laptop": ["notebook", "macbook", "computer"], "macbook": ["laptop"], "computer": ["laptop"],
    "bag": ["backpack", "rucksack", "handbag", "tote"], "backpack": ["bag", "rucksack"],
    "rucksack": ["bag", "backpack"], "handbag": ["bag", "purse"], "tote": ["bag"],
    "keys": ["key", "keychain", "keyring"], "key": ["keys", "keychain"], "keychain": ["keys", "keyring"],
    "card": ["cnic", "identity"], "cnic": ["card", "identity"], "identity": ["card", "cnic"],
    "university": ["student", "campus"], "student": ["university"],
    "bottle": ["flask", "tumbler"], "flask": ["bottle"], "tumbler": ["bottle"],
    "earphones": ["earbuds", "headphones", "airpods", "handsfree"],
    "earbuds": ["earphones", "airpods", "headphones"], "headphones": ["earphones", "earbuds"],
    "airpods": ["earbuds", "earphones"], "handsfree": ["earphones"],
    "watch": ["wristwatch", "smartwatch"], "wristwatch": ["watch"], "smartwatch": ["watch"],
    "book": ["textbook", "notebook", "novel"], "textbook": ["book"], "notebook": ["book", "laptop"],
    "black": ["dark"], "dark": ["black", "navy", "brown"], "brown": ["dark", "tan"],
    "grey": ["gray", "silver"], "gray": ["grey", "silver"], "silver": ["grey", "gray"],
    "navy": ["dark", "blue"], "golden": ["gold"], "gold": ["golden"], "maroon": ["red"],
    "money": ["cash"], "cash": ["money"], "cover": ["case"], "case": ["cover"],
    "broken": ["cracked"], "cracked": ["broken"], "strap": ["band", "lanyard"], "band": ["strap"],
}