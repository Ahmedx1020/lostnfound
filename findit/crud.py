"""CRUD operations for reports, found items and users."""
import re
from datetime import datetime, timedelta, timezone

from .constants import AVAILABLE_FOUND, OPEN_LOST, SENSITIVE_FIELDS
from .matching import expand_query

PUBLIC_EXCLUDE = {f: 0 for f in SENSITIVE_FIELDS + ["finderId", "statusHistory", "returnedTo"]}


def now_utc():
    return datetime.now(timezone.utc)


def point(lon, lat):
    return {"type": "Point", "coordinates": [float(lon), float(lat)]}


def _clean(attributes):
    out = {}
    for key, value in (attributes or {}).items():
        if isinstance(value, str):
            value = value.strip()
        if value not in (None, "", []):
            out[key] = value
    return out


# ---------- CREATE ----------

def create_lost_report(db, *, user_id, category, title, description, attributes, place, lost_at, verification_hint=""):
    doc = {
        "userId": user_id, "category": category, "title": title.strip(), "description": description.strip(),
        "attributes": _clean(attributes), "lastSeenLocation": point(place["lon"], place["lat"]),
        "locationId": place["_id"], "locationName": place["name"], "lostDate": lost_at,
        "status": "open", "createdAt": now_utc(),
    }
    if verification_hint.strip():
        doc["verificationHint"] = verification_hint.strip()
    doc["_id"] = db.lostReports.insert_one(doc).inserted_id
    return doc


def create_found_item(db, *, finder_id, category, title, description, attributes, place, found_at, stored_at,
                      private_notes=""):
    now = now_utc()
    doc = {
        "finderId": finder_id, "category": category, "title": title.strip(), "description": description.strip(),
        "attributes": _clean(attributes), "foundLocation": point(place["lon"], place["lat"]),
        "locationId": place["_id"], "locationName": place["name"], "foundDate": found_at,
        "storedAt": stored_at, "status": "unclaimed",
        "statusHistory": [{"status": "reported", "at": now, "by": finder_id}], "createdAt": now,
    }
    if private_notes.strip():
        doc["privateNotes"] = private_notes.strip()
    doc["_id"] = db.foundItems.insert_one(doc).inserted_id
    return doc


# ---------- READ ----------

def my_lost_reports(db, user_id):
    return list(db.lostReports.find({"userId": user_id}).sort("createdAt", -1).limit(100))


def my_found_items(db, user_id):
    return list(db.foundItems.find({"finderId": user_id}).sort("createdAt", -1).limit(100))


def my_claims(db, user_id):
    return list(db.claims.aggregate([
        {"$match": {"claimantId": user_id}}, {"$sort": {"createdAt": -1}}, {"$limit": 50},
        {"$lookup": {"from": "foundItems", "localField": "foundItemId", "foreignField": "_id", "as": "item",
                     "pipeline": [{"$project": {"title": 1, "storedAt": 1, "category": 1}}]}},
        {"$unwind": "$item"},
    ]))


def count_saved_matches(db, lost_id):
    return db.matches.count_documents({"lostReportId": lost_id})


def search_found_items(db, text="", categories=None, smart=True, limit=60):
    query = {"status": {"$in": AVAILABLE_FOUND}}
    if categories:
        query["category"] = {"$in": list(categories)}
    if text.strip():
        query["$text"] = {"$search": expand_query(text) if smart else text}
        projection = {**PUBLIC_EXCLUDE, "score": {"$meta": "textScore"}}
        return list(db.foundItems.find(query, projection).sort([("score", {"$meta": "textScore"})]).limit(limit))
    return list(db.foundItems.find(query, PUBLIC_EXCLUDE).sort("foundDate", -1).limit(limit))


def recent_found(db, limit=6):
    return list(db.foundItems.find({"status": {"$in": AVAILABLE_FOUND}}, PUBLIC_EXCLUDE)
                .sort("foundDate", -1).limit(limit))


def recent_found_points(db, days=60, limit=1500):
    since = now_utc() - timedelta(days=days)
    docs = db.foundItems.find({"status": {"$in": AVAILABLE_FOUND}, "foundDate": {"$gte": since}},
                              {"title": 1, "category": 1, "locationName": 1, "foundLocation": 1}).limit(limit)
    return [{"title": d["title"], "category": d["category"], "locationName": d.get("locationName", ""),
             "lon": d["foundLocation"]["coordinates"][0], "lat": d["foundLocation"]["coordinates"][1]} for d in docs]


def headline_stats(db):
    lost = db.lostReports.estimated_document_count()
    found = db.foundItems.estimated_document_count()
    recovered = db.lostReports.count_documents({"status": "closed"})
    waiting = db.foundItems.count_documents({"status": {"$in": AVAILABLE_FOUND}})
    return {"lost": lost, "found": found, "recovered": recovered, "waiting": waiting,
            "rate": 100 * recovered / lost if lost else 0.0}


# ---------- UPDATE ----------

def update_lost_report(db, report_id, user_id, fields):
    fields = {**fields, "updatedAt": now_utc()}
    return db.lostReports.update_one({"_id": report_id, "userId": user_id, "status": {"$in": OPEN_LOST}},
                                     {"$set": fields}).modified_count


def cancel_lost_report(db, report_id, user_id):
    return db.lostReports.update_one({"_id": report_id, "userId": user_id, "status": "open"},
                                     {"$set": {"status": "cancelled", "updatedAt": now_utc()}}).modified_count


def set_user_role(db, user_id, role):
    return db.users.update_one({"_id": user_id}, {"$set": {"role": role}}).modified_count


def flag_old_unclaimed(db, days=90):
    now = now_utc()
    return db.foundItems.update_many(
        {"status": "unclaimed", "foundDate": {"$lt": now - timedelta(days=days)}},
        {"$set": {"status": "flagged_for_donation", "flaggedAt": now},
         "$push": {"statusHistory": {"status": "flagged_for_donation", "at": now}}}).modified_count


def donate_flagged(db):
    now = now_utc()
    return db.foundItems.update_many(
        {"status": "flagged_for_donation"},
        {"$set": {"status": "donated"}, "$push": {"statusHistory": {"status": "donated", "at": now}}}).modified_count


# ---------- DELETE ----------

def delete_lost_report(db, report_id, user_id):
    if db.claims.count_documents({"lostReportId": report_id, "status": {"$in": ["pending", "approved"]}}):
        raise ValueError("This report has an active or approved claim and cannot be deleted.")
    res = db.lostReports.delete_one({"_id": report_id, "userId": user_id, "status": {"$in": ["open", "cancelled"]}})
    if res.deleted_count:
        db.matches.delete_many({"lostReportId": report_id})
    return res.deleted_count


def purge_cancelled_lost(db):
    ids = [d["_id"] for d in db.lostReports.find({"status": "cancelled"}, {"_id": 1})]
    if not ids:
        return 0
    db.matches.delete_many({"lostReportId": {"$in": ids}})
    return db.lostReports.delete_many({"_id": {"$in": ids}}).deleted_count


def list_users(db, search="", limit=300):
    query = {}
    if search.strip():
        rx = {"$regex": re.escape(search.strip()), "$options": "i"}
        query = {"$or": [{"name": rx}, {"email": rx}]}
    return list(db.users.find(query, {"passwordHash": 0}).sort("createdAt", -1).limit(limit))


def delete_user(db, user_id):
    if (db.lostReports.count_documents({"userId": user_id}, limit=1)
            or db.foundItems.count_documents({"finderId": user_id}, limit=1)
            or db.claims.count_documents({"claimantId": user_id}, limit=1)):
        raise ValueError("User has reports or claims. Change their role instead of deleting.")
    return db.users.delete_one({"_id": user_id}).deleted_count