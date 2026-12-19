"""Matching engine: text + category + distance + date combined in ONE aggregation pipeline."""
import math
import re
import time
from datetime import timedelta

from pymongo import UpdateOne

from .constants import AVAILABLE_FOUND, OPEN_LOST, SENSITIVE_ATTRIBUTES, SENSITIVE_FIELDS, STOPWORDS, SYNONYMS

WEIGHTS = {"text": 0.40, "category": 0.25, "distance": 0.20, "date": 0.15}
EARTH_RADIUS_M = 6_371_000
HIDE = SENSITIVE_FIELDS + ["userId", "finderId", "statusHistory", "returnedTo", "maxTextScore"]


def tokens(text):
    return [w for w in re.findall(r"[a-z0-9]+", (text or "").lower())
            if w not in STOPWORDS and (len(w) > 2 or w.isdigit())]


def expand_query(text, max_terms=40):
    terms = []
    for word in tokens(text):
        for term in (word, *SYNONYMS.get(word, ())):
            if term not in terms:
                terms.append(term)
    return " ".join(terms[:max_terms])


def _reference_text(ref):
    parts = [ref.get("title", ""), ref.get("description", "")]
    for key, value in (ref.get("attributes") or {}).items():
        if key in SENSITIVE_ATTRIBUTES:
            continue
        parts.append(" ".join(map(str, value)) if isinstance(value, list) else str(value))
    return " ".join(parts)


def _haversine_expr(coords_path, lon, lat):
    """Great-circle distance in metres, computed inside MongoDB with trig operators."""
    lat1, lon1 = math.radians(lat), math.radians(lon)
    lat2 = {"$degreesToRadians": {"$arrayElemAt": [coords_path, 1]}}
    lon2 = {"$degreesToRadians": {"$arrayElemAt": [coords_path, 0]}}
    a = {"$add": [
        {"$pow": [{"$sin": {"$divide": [{"$subtract": [lat2, lat1]}, 2]}}, 2]},
        {"$multiply": [math.cos(lat1), {"$cos": lat2},
                       {"$pow": [{"$sin": {"$divide": [{"$subtract": [lon2, lon1]}, 2]}}, 2]}]},
    ]}
    return {"$multiply": [2 * EARTH_RADIUS_M, {"$asin": {"$min": [1, {"$sqrt": a}]}}]}


def build_match_pipeline(ref, direction="lost_to_found", max_km=5.0, max_days=30, limit=10, min_score=25.0):
    if direction == "lost_to_found":
        lon, lat = ref["lastSeenLocation"]["coordinates"]
        ref_date, loc_field, date_field = ref["lostDate"], "foundLocation", "foundDate"
        status_filter = {"$in": AVAILABLE_FOUND}
        date_range = {"$gte": ref_date - timedelta(days=2), "$lte": ref_date + timedelta(days=max_days)}
    else:
        lon, lat = ref["foundLocation"]["coordinates"]
        ref_date, loc_field, date_field = ref["foundDate"], "lastSeenLocation", "lostDate"
        status_filter = {"$in": OPEN_LOST}
        date_range = {"$gte": ref_date - timedelta(days=max_days), "$lte": ref_date + timedelta(days=2)}

    query = expand_query(_reference_text(ref)) or ref["category"]
    max_m = max_km * 1000
    return [
        # 1. Full-text candidates (uses the text index) + status/date filter
        {"$match": {"$text": {"$search": query}, "status": status_filter, date_field: date_range}},
        {"$addFields": {"textScore": {"$meta": "textScore"}}},
        # 2. Best text score in the candidate set, for normalisation
        {"$setWindowFields": {"output": {"maxTextScore": {"$max": "$textScore"}}}},
        # 3. Distance, date gap, category
        {"$addFields": {
            "distanceMeters": _haversine_expr(f"${loc_field}.coordinates", lon, lat),
            "dateGapDays": {"$divide": [{"$abs": {"$subtract": [f"${date_field}", ref_date]}}, 86_400_000]},
            "categoryMatch": {"$eq": ["$category", ref["category"]]},
        }},
        # 4. Component scores in 0..1
        {"$addFields": {"scores": {
            "text": {"$divide": ["$textScore", {"$max": ["$maxTextScore", 1]}]},
            "category": {"$cond": ["$categoryMatch", 1, 0]},
            "distance": {"$max": [0, {"$subtract": [1, {"$divide": ["$distanceMeters", max_m]}]}]},
            "date": {"$max": [0, {"$subtract": [1, {"$divide": ["$dateGapDays", max_days]}]}]},
        }}},
        # 5. Weighted final score 0..100
        {"$addFields": {"matchScore": {"$round": [{"$multiply": [100, {"$add": [
            {"$multiply": ["$scores.text", WEIGHTS["text"]]},
            {"$multiply": ["$scores.category", WEIGHTS["category"]]},
            {"$multiply": ["$scores.distance", WEIGHTS["distance"]]},
            {"$multiply": ["$scores.date", WEIGHTS["date"]]},
        ]}]}, 1]}}},
        {"$match": {"matchScore": {"$gte": min_score}}},
        {"$sort": {"matchScore": -1}},
        {"$limit": limit},
        {"$unset": HIDE},
    ]


def save_matches(db, ref, results, direction):
    from .crud import now_utc
    now = now_utc()
    ops = []
    for r in results:
        lost_id, found_id = (ref["_id"], r["_id"]) if direction == "lost_to_found" else (r["_id"], ref["_id"])
        ops.append(UpdateOne(
            {"lostReportId": lost_id, "foundItemId": found_id},
            {"$set": {"textScore": float(r["textScore"]), "distanceMeters": float(r["distanceMeters"]),
                      "dateGapDays": float(r["dateGapDays"]), "categoryMatch": r["categoryMatch"],
                      "matchScore": float(r["matchScore"]), "direction": direction, "updatedAt": now},
             "$setOnInsert": {"createdAt": now}},
            upsert=True))
    if ops:
        db.matches.bulk_write(ops, ordered=False)


def find_matches(db, ref_id, direction="lost_to_found", save=True, **opts):
    source, target = ("lostReports", "foundItems") if direction == "lost_to_found" else ("foundItems", "lostReports")
    ref = db[source].find_one({"_id": ref_id})
    if not ref:
        return []
    results = list(db[target].aggregate(build_match_pipeline(ref, direction, **opts)))
    if save and results:
        save_matches(db, ref, results, direction)
    return results


def found_items_near(db, lon, lat, max_km=1.0, categories=None, limit=60):
    """$geoNear: available found items closest to a point."""
    query = {"status": {"$in": AVAILABLE_FOUND}}
    if categories:
        query["category"] = {"$in": list(categories)}
    return list(db.foundItems.aggregate([
        {"$geoNear": {"near": {"type": "Point", "coordinates": [lon, lat]}, "distanceField": "distanceMeters",
                      "maxDistance": max_km * 1000, "query": query, "spherical": True, "key": "foundLocation"}},
        {"$limit": limit},
        {"$unset": HIDE},
    ]))


# ---------- evaluation: FindIt vs plain keyword search ----------

def keyword_regex_search(db, lost, limit=10):
    words = tokens(lost["title"])[:4]
    if not words:
        return []
    query = {"status": {"$in": AVAILABLE_FOUND}, "$and": [
        {"$or": [{"title": {"$regex": re.escape(w), "$options": "i"}},
                 {"description": {"$regex": re.escape(w), "$options": "i"}}]} for w in words]}
    return list(db.foundItems.find(query, {"_id": 1}).sort("foundDate", -1).limit(limit))


def text_only_search(db, lost, limit=10):
    query = " ".join(tokens(f"{lost['title']} {lost['description']}")) or lost["category"]
    return list(db.foundItems.find(
        {"$text": {"$search": query}, "status": {"$in": AVAILABLE_FOUND}},
        {"_id": 1, "score": {"$meta": "textScore"}},
    ).sort([("score", {"$meta": "textScore"})]).limit(limit))


def findit_search(db, lost, limit=10):
    return list(db.foundItems.aggregate(build_match_pipeline(lost, "lost_to_found", limit=limit, min_score=0)))


def _rank(results, target_id):
    for i, r in enumerate(results, 1):
        if r["_id"] == target_id:
            return i
    return None


def evaluate_matching(db, sample=40):
    pairs = list(db.seedTruth.aggregate([
        {"$lookup": {"from": "lostReports", "localField": "lostReportId", "foreignField": "_id", "as": "lost"}},
        {"$lookup": {"from": "foundItems", "localField": "foundItemId", "foreignField": "_id", "as": "found"}},
        {"$unwind": "$lost"}, {"$unwind": "$found"},
        {"$match": {"lost.status": {"$in": OPEN_LOST}, "found.status": {"$in": AVAILABLE_FOUND}}},
        {"$sample": {"size": sample}},
        {"$project": {"lost": 1, "foundItemId": 1}},
    ]))
    if not pairs:
        return [], 0
    methods = {
        "Keyword search (regex)": keyword_regex_search,
        "Text search only ($text)": text_only_search,
        "FindIt combined score": findit_search,
    }
    rows, n = [], len(pairs)
    for name, fn in methods.items():
        t0 = time.perf_counter()
        ranks = [_rank(fn(db, p["lost"], limit=10), p["foundItemId"]) for p in pairs]
        elapsed = time.perf_counter() - t0
        rows.append({
            "Method": name,
            "Top-1 %": 100 * sum(1 for r in ranks if r == 1) / n,
            "Top-5 %": 100 * sum(1 for r in ranks if r and r <= 5) / n,
            "Top-10 %": 100 * sum(1 for r in ranks if r) / n,
            "MRR": sum(1 / r for r in ranks if r) / n,
            "Avg ms/query": 1000 * elapsed / n,
        })
    return rows, n