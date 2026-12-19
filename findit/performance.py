"""Index benchmarks with explain('executionStats')."""
from datetime import timedelta

from .crud import now_utc


def _stages(plan):
    out = []

    def walk(node):
        if isinstance(node, dict):
            if "stage" in node:
                out.append(node["stage"])
            for key in ("queryPlan", "inputStage", "inputStages", "innerStage", "outerStage"):
                child = node.get(key)
                if isinstance(child, list):
                    for c in child:
                        walk(c)
                elif child:
                    walk(child)
    walk(plan)
    return out


def explain_find(db, collection, flt, sort=None, hint=None, limit=None):
    cmd = {"find": collection, "filter": flt}
    if sort:
        cmd["sort"] = sort
    if hint:
        cmd["hint"] = hint
    if limit:
        cmd["limit"] = limit
    res = db.command({"explain": cmd, "verbosity": "executionStats"})
    stats = res.get("executionStats", {})
    return {
        "plan": " → ".join(reversed(_stages(res["queryPlanner"]["winningPlan"]))),
        "returned": stats.get("nReturned", 0),
        "docs": stats.get("totalDocsExamined", 0),
        "keys": stats.get("totalKeysExamined", 0),
        "ms": stats.get("executionTimeMillis", 0),
    }


def run_benchmarks(db):
    lib = db.locations.find_one({"name": {"$regex": "^Central Library"}}) or db.locations.find_one()
    lon, lat = lib["coordinates"]["coordinates"]
    sample_match = db.matches.find_one({}, {"lostReportId": 1})
    sample_user = db.users.find_one({"role": "user"}, {"email": 1})
    cutoff = now_utc() - timedelta(days=90)
    cases = [
        ("Open phone reports, newest first", "lostReports", {"category": "phone", "status": "open"},
         {"lostDate": -1}, "category_status_date", 20),
        ("Found items within 1 km of the library ($geoWithin)", "foundItems",
         {"foundLocation": {"$geoWithin": {"$centerSphere": [[lon, lat], 1 / 6378.1]}}},
         None, "foundLocation_2dsphere", None),
        ("Unclaimed items older than 90 days (cleanup)", "foundItems",
         {"status": "unclaimed", "foundDate": {"$lt": cutoff}}, None, "status_date", None),
        ("Login lookup by e-mail", "users", {"email": sample_user["email"] if sample_user else "x@y.z"},
         None, "email_unique", 1),
    ]
    if sample_match:
        cases.append(("Saved matches for one lost report", "matches", {"lostReportId": sample_match["lostReportId"]},
                      {"matchScore": -1}, "lost_score", 10))
    rows = []
    for name, coll, flt, sort, index, limit in cases:
        before = explain_find(db, coll, flt, sort, {"$natural": 1}, limit)
        after = explain_find(db, coll, flt, sort, index, limit)
        rows.append(_row(name, coll, before, after))
    regex = {"$and": [{"description": {"$regex": w, "$options": "i"}} for w in ("black", "wallet")]}
    before = explain_find(db, "foundItems", regex)
    after = explain_find(db, "foundItems", {"$text": {"$search": '"black" "wallet"'}})
    rows.append(_row("Description has 'black' AND 'wallet' (regex vs text index)", "foundItems", before, after))
    return rows


def _row(name, coll, before, after):
    return {
        "Query": name, "Collection": coll,
        "Plan (no index)": before["plan"], "Docs examined (no index)": before["docs"], "ms (no index)": before["ms"],
        "Plan (index)": after["plan"], "Docs examined (index)": after["docs"],
        "Keys examined (index)": after["keys"], "ms (index)": after["ms"], "Returned": after["returned"],
    }


def index_overview(db):
    rows = []
    for coll in ("users", "locations", "lostReports", "foundItems", "matches", "claims"):
        for name, info in db[coll].index_information().items():
            rows.append({"Collection": coll, "Index": name, "Keys": str(info["key"]),
                         "Unique": info.get("unique", False),
                         "Partial": "partialFilterExpression" in info})
    return rows