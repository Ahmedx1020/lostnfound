"""Claims, verification and ACID handover transactions."""
import re
import threading
import time

from pymongo import ReadPreference
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

from .constants import AVAILABLE_FOUND, OPEN_LOST, STOPWORDS
from .crud import now_utc, point
from .matching import expand_query


class ClaimError(Exception):
    pass


def _transaction(db, callback):
    with db.client.start_session() as session:
        return session.with_transaction(
            callback, read_concern=ReadConcern("snapshot"),
            write_concern=WriteConcern("majority"), read_preference=ReadPreference.PRIMARY)


def create_claim(db, *, lost_id, found_id, claimant_id, hidden_detail, extra_details=""):
    def callback(s):
        lost = db.lostReports.find_one({"_id": lost_id, "userId": claimant_id}, session=s)
        if not lost:
            raise ClaimError("You can only claim using your own lost report.")
        if lost["status"] not in OPEN_LOST:
            raise ClaimError("This lost report is already closed.")
        found = db.foundItems.find_one({"_id": found_id}, session=s)
        if not found or found["status"] not in AVAILABLE_FOUND:
            raise ClaimError("This item is no longer available.")
        if db.claims.find_one({"foundItemId": found_id, "claimantId": claimant_id, "status": "pending"}, session=s):
            raise ClaimError("You already have a pending claim on this item.")
        now = now_utc()
        claim_id = db.claims.insert_one({
            "lostReportId": lost_id, "foundItemId": found_id, "claimantId": claimant_id,
            "verificationAnswers": {"hiddenDetail": hidden_detail.strip(), "extraDetails": extra_details.strip()},
            "status": "pending", "createdAt": now}, session=s).inserted_id
        if found["status"] == "unclaimed":
            db.foundItems.update_one(
                {"_id": found_id, "status": "unclaimed"},
                {"$set": {"status": "claim_pending"},
                 "$push": {"statusHistory": {"status": "claim_pending", "at": now, "by": claimant_id}}}, session=s)
        db.lostReports.update_one({"_id": lost_id}, {"$set": {"status": "claimed", "updatedAt": now}}, session=s)
        return claim_id
    return _transaction(db, callback)


def approve_claim(db, claim_id, staff_id):
    """Atomically: found item -> returned, lost report -> closed, claim -> approved, rivals -> rejected."""
    def callback(s):
        claim = db.claims.find_one({"_id": claim_id, "status": "pending"}, session=s)
        if not claim:
            raise ClaimError("Claim is no longer pending (another desk may have handled this item).")
        now = now_utc()
        res = db.foundItems.update_one(
            {"_id": claim["foundItemId"], "status": {"$in": AVAILABLE_FOUND}},
            {"$set": {"status": "returned", "returnedTo": claim["claimantId"], "returnedAt": now},
             "$push": {"statusHistory": {"status": "returned", "at": now, "by": staff_id}}}, session=s)
        if res.modified_count != 1:
            raise ClaimError("Item was already handed over — double handover prevented.")
        res = db.lostReports.update_one(
            {"_id": claim["lostReportId"], "status": {"$in": OPEN_LOST}},
            {"$set": {"status": "closed", "closedAt": now, "recoveredFoundItemId": claim["foundItemId"]}}, session=s)
        if res.modified_count != 1:
            raise ClaimError("Lost report is already closed.")
        db.claims.update_one({"_id": claim_id}, {"$set": {
            "status": "approved", "approvedBy": staff_id, "decidedAt": now, "handedOverAt": now}}, session=s)
        db.claims.update_many(
            {"foundItemId": claim["foundItemId"], "_id": {"$ne": claim_id}, "status": "pending"},
            {"$set": {"status": "rejected", "decidedAt": now, "decidedBy": staff_id,
                      "rejectReason": "Item handed over to the verified owner"}}, session=s)
        return True
    return _transaction(db, callback)


def reject_claim(db, claim_id, staff_id, reason="Verification details did not match"):
    def callback(s):
        now = now_utc()
        claim = db.claims.find_one_and_update(
            {"_id": claim_id, "status": "pending"},
            {"$set": {"status": "rejected", "decidedBy": staff_id, "decidedAt": now, "rejectReason": reason}},
            session=s)
        if not claim:
            raise ClaimError("Claim is no longer pending.")
        if not db.claims.count_documents({"foundItemId": claim["foundItemId"], "status": "pending"}, session=s):
            db.foundItems.update_one(
                {"_id": claim["foundItemId"], "status": "claim_pending"},
                {"$set": {"status": "unclaimed"},
                 "$push": {"statusHistory": {"status": "unclaimed", "at": now, "by": staff_id}}}, session=s)
        if not db.claims.count_documents({"lostReportId": claim["lostReportId"], "status": "pending"}, session=s):
            db.lostReports.update_one({"_id": claim["lostReportId"], "status": "claimed"},
                                      {"$set": {"status": "open"}}, session=s)
        return True
    return _transaction(db, callback)


def pending_claims(db, limit=30):
    return list(db.claims.aggregate([
        {"$match": {"status": "pending"}}, {"$sort": {"createdAt": 1}}, {"$limit": limit},
        {"$lookup": {"from": "lostReports", "localField": "lostReportId", "foreignField": "_id", "as": "lost"}},
        {"$lookup": {"from": "foundItems", "localField": "foundItemId", "foreignField": "_id", "as": "found"}},
        {"$lookup": {"from": "users", "localField": "claimantId", "foreignField": "_id", "as": "claimant",
                     "pipeline": [{"$project": {"name": 1, "email": 1, "phone": 1}}]}},
        {"$unwind": "$lost"}, {"$unwind": "$found"}, {"$unwind": "$claimant"},
        {"$lookup": {"from": "claims", "let": {"fid": "$foundItemId"}, "as": "competing", "pipeline": [
            {"$match": {"$expr": {"$and": [{"$eq": ["$foundItemId", "$$fid"]}, {"$eq": ["$status", "pending"]}]}}},
            {"$count": "n"}]}},
    ]))


def recent_handovers(db, limit=25):
    return list(db.claims.aggregate([
        {"$match": {"status": "approved"}}, {"$sort": {"handedOverAt": -1}}, {"$limit": limit},
        {"$lookup": {"from": "foundItems", "localField": "foundItemId", "foreignField": "_id", "as": "item",
                     "pipeline": [{"$project": {"title": 1, "category": 1, "storedAt": 1}}]}},
        {"$lookup": {"from": "users", "localField": "claimantId", "foreignField": "_id", "as": "owner",
                     "pipeline": [{"$project": {"name": 1}}]}},
        {"$unwind": "$item"}, {"$unwind": "$owner"},
    ]))


def _norm(word):
    return word[:-1] if word.endswith("s") and len(word) > 3 else word


def verification_similarity(answer, notes):
    """Share of the finder's private-note keywords that appear in the claimant's answer."""
    answer_terms = {_norm(w) for w in expand_query(answer, max_terms=200).split()}
    answer_terms |= {_norm(w) for w in re.findall(r"[a-z0-9]+", (answer or "").lower())}
    note_terms = [_norm(w) for w in re.findall(r"[a-z0-9]+", (notes or "").lower())
                  if w not in STOPWORDS and (len(w) > 2 or w.isdigit())]
    if not note_terms:
        return 0.0
    return sum(1 for w in note_terms if w in answer_terms) / len(note_terms)


def demo_double_handover(db, staff_id):
    """Two desks approve two different claims on the same item at the same instant."""
    users = list(db.users.aggregate([{"$match": {"role": "user"}}, {"$sample": {"size": 2}}, {"$project": {"name": 1}}]))
    if len(users) < 2:
        raise ClaimError("Need at least two users in the database.")
    now = now_utc()
    loc = point(67.0645, 24.9320)
    found_id = db.foundItems.insert_one({
        "finderId": staff_id, "category": "phone", "title": "DEMO silver iPhone 13",
        "description": "Demo item used to test concurrent handovers.", "attributes": {"color": "silver"},
        "foundLocation": loc, "locationName": "Central Library, Ground Floor", "foundDate": now,
        "storedAt": "Security Office, Block A", "status": "claim_pending",
        "statusHistory": [{"status": "reported", "at": now}], "createdAt": now, "demo": True}).inserted_id
    lost_ids, claim_ids = [], []
    for u in users:
        lid = db.lostReports.insert_one({
            "userId": u["_id"], "category": "phone", "title": "DEMO lost iPhone",
            "description": "Demo lost report for the transaction test.", "attributes": {},
            "lastSeenLocation": loc, "locationName": "Central Library, Ground Floor", "lostDate": now,
            "status": "claimed", "createdAt": now, "demo": True}).inserted_id
        lost_ids.append(lid)
        claim_ids.append(db.claims.insert_one({
            "lostReportId": lid, "foundItemId": found_id, "claimantId": u["_id"],
            "verificationAnswers": {"hiddenDetail": "demo"}, "status": "pending",
            "createdAt": now, "demo": True}).inserted_id)

    barrier = threading.Barrier(2)
    results = [None, None]

    def worker(i):
        barrier.wait()
        t0 = time.perf_counter()
        name = f"Desk {i + 1} → {users[i]['name']}"
        try:
            approve_claim(db, claim_ids[i], staff_id)
            results[i] = {"name": name, "ok": True, "message": "Approved and handed over",
                          "ms": 1000 * (time.perf_counter() - t0)}
        except Exception as exc:  # noqa: BLE001
            results[i] = {"name": name, "ok": False, "message": f"Blocked: {exc}",
                          "ms": 1000 * (time.perf_counter() - t0)}

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    final = {
        "foundStatus": db.foundItems.find_one({"_id": found_id})["status"],
        "claims": [db.claims.find_one({"_id": c})["status"] for c in claim_ids],
        "approved": db.claims.count_documents({"foundItemId": found_id, "status": "approved"}),
    }
    db.claims.delete_many({"_id": {"$in": claim_ids}})
    db.lostReports.delete_many({"_id": {"$in": lost_ids}})
    db.foundItems.delete_one({"_id": found_id})
    return results, final