"""Analytics built with aggregation pipelines ($facet, $group, $lookup, $geoWithin, $near)."""

TZ = "Asia/Karachi"


def dashboard(db):
    lost = next(db.lostReports.aggregate([{"$facet": {
        "totals": [{"$group": {"_id": None, "total": {"$sum": 1},
                               "closed": {"$sum": {"$cond": [{"$eq": ["$status", "closed"]}, 1, 0]}}}}],
        "byCategory": [{"$group": {"_id": "$category", "count": {"$sum": 1},
                                   "recovered": {"$sum": {"$cond": [{"$eq": ["$status", "closed"]}, 1, 0]}}}},
                       {"$sort": {"count": -1}}],
        "byStatus": [{"$group": {"_id": "$status", "count": {"$sum": 1}}}],
        "byMonth": [{"$group": {"_id": {"$dateToString": {"format": "%Y-%m", "date": "$lostDate", "timezone": TZ}},
                                "count": {"$sum": 1}}}, {"$sort": {"_id": 1}}],
        "byHour": [{"$group": {"_id": {"$hour": {"date": "$lostDate", "timezone": TZ}}, "count": {"$sum": 1}}},
                   {"$sort": {"_id": 1}}],
        "byWeekday": [{"$group": {"_id": {"$dayOfWeek": {"date": "$lostDate", "timezone": TZ}}, "count": {"$sum": 1}}},
                      {"$sort": {"_id": 1}}],
        "hotspots": [{"$group": {"_id": "$locationName", "count": {"$sum": 1}}},
                     {"$sort": {"count": -1}}, {"$limit": 15}],
    }}]))
    found = next(db.foundItems.aggregate([{"$facet": {
        "byStatus": [{"$group": {"_id": "$status", "count": {"$sum": 1}}}],
        "byMonth": [{"$group": {"_id": {"$dateToString": {"format": "%Y-%m", "date": "$foundDate", "timezone": TZ}},
                                "count": {"$sum": 1}}}, {"$sort": {"_id": 1}}],
    }}]))
    recovery_base = [
        {"$match": {"status": "approved", "handedOverAt": {"$exists": True}}},
        {"$lookup": {"from": "lostReports", "localField": "lostReportId", "foreignField": "_id", "as": "lost"}},
        {"$unwind": "$lost"},
        {"$project": {"category": "$lost.category",
                      "days": {"$divide": [{"$subtract": ["$handedOverAt", "$lost.lostDate"]}, 86_400_000]}}},
    ]
    by_cat = list(db.claims.aggregate(recovery_base + [
        {"$group": {"_id": "$category", "avgDays": {"$avg": "$days"}, "n": {"$sum": 1}}},
        {"$sort": {"avgDays": 1}}]))
    overall = next(db.claims.aggregate(recovery_base + [{"$group": {"_id": None, "avg": {"$avg": "$days"}}}]), None)
    points = list(db.lostReports.aggregate([
        {"$sample": {"size": 4000}},
        {"$project": {"_id": 0, "category": 1,
                      "lon": {"$arrayElemAt": ["$lastSeenLocation.coordinates", 0]},
                      "lat": {"$arrayElemAt": ["$lastSeenLocation.coordinates", 1]}}}]))
    return {"lost": lost, "found": found, "recoveryByCategory": by_cat,
            "avgRecoveryDays": overall["avg"] if overall else None, "points": points}


def zone_analysis(db, lon, lat, radius_km):
    sphere = {"$centerSphere": [[lon, lat], radius_km / 6378.1]}
    lost_q = {"lastSeenLocation": {"$geoWithin": sphere}}
    lost = db.lostReports.count_documents(lost_q)
    found = db.foundItems.count_documents({"foundLocation": {"$geoWithin": sphere}})
    recovered = db.lostReports.count_documents({**lost_q, "status": "closed"})
    categories = list(db.lostReports.aggregate([
        {"$match": lost_q}, {"$group": {"_id": "$category", "count": {"$sum": 1}}}, {"$sort": {"count": -1}}]))
    nearest = list(db.lostReports.find(
        {"lastSeenLocation": {"$near": {"$geometry": {"type": "Point", "coordinates": [lon, lat]},
                                        "$maxDistance": radius_km * 1000}}},
        {"title": 1, "category": 1, "locationName": 1, "lostDate": 1, "status": 1}).limit(10))
    return {"lost": lost, "found": found, "recovered": recovered, "categories": categories, "nearest": nearest}