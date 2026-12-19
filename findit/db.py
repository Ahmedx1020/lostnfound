"""MongoDB connection, schema validation, indexes and views."""
import os
import tomllib
from functools import lru_cache
from pathlib import Path

from pymongo import ASCENDING, DESCENDING, GEOSPHERE, TEXT, MongoClient
from pymongo.errors import OperationFailure

from .constants import AVAILABLE_FOUND, SENSITIVE_FIELDS
from .schemas import VALIDATORS

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _setting(name, default=None):
    if os.environ.get(name):
        return os.environ[name]
    secrets_file = PROJECT_ROOT / ".streamlit" / "secrets.toml"
    if secrets_file.exists():
        with secrets_file.open("rb") as fh:
            data = tomllib.load(fh)
        if name in data:
            return data[name]
    try:
        import streamlit as st
        if name in st.secrets:
            return st.secrets[name]
    except Exception:
        pass
    return default


@lru_cache(maxsize=1)
def get_client():
    uri = _setting("MONGODB_URI")
    if not uri:
        raise RuntimeError("MONGODB_URI is not set. Add it to .streamlit/secrets.toml or the environment.")
    return MongoClient(uri, appname="FindIt", tz_aware=True, serverSelectionTimeoutMS=15000)


def get_db():
    return get_client()[_setting("FINDIT_DB", "findit")]


INDEXES = {
    "users": [
        ([("email", ASCENDING)], {"name": "email_unique", "unique": True}),
        ([("role", ASCENDING)], {"name": "role"}),
    ],
    "locations": [
        ([("coordinates", GEOSPHERE)], {"name": "coordinates_2dsphere"}),
        ([("name", ASCENDING)], {"name": "name_unique", "unique": True}),
    ],
    "lostReports": [
        ([("title", TEXT), ("description", TEXT)],
         {"name": "lost_text", "weights": {"title": 3, "description": 1}, "default_language": "english"}),
        ([("lastSeenLocation", GEOSPHERE)], {"name": "lastSeenLocation_2dsphere"}),
        ([("category", ASCENDING), ("status", ASCENDING), ("lostDate", DESCENDING)], {"name": "category_status_date"}),
        ([("userId", ASCENDING), ("createdAt", DESCENDING)], {"name": "user_created"}),
    ],
    "foundItems": [
        ([("title", TEXT), ("description", TEXT)],
         {"name": "found_text", "weights": {"title": 3, "description": 1}, "default_language": "english"}),
        ([("foundLocation", GEOSPHERE)], {"name": "foundLocation_2dsphere"}),
        ([("category", ASCENDING), ("status", ASCENDING), ("foundDate", DESCENDING)], {"name": "category_status_date"}),
        ([("status", ASCENDING), ("foundDate", ASCENDING)], {"name": "status_date"}),
        ([("finderId", ASCENDING), ("createdAt", DESCENDING)], {"name": "finder_created"}),
    ],
    "matches": [
        ([("lostReportId", ASCENDING), ("foundItemId", ASCENDING)], {"name": "pair_unique", "unique": True}),
        ([("lostReportId", ASCENDING), ("matchScore", DESCENDING)], {"name": "lost_score"}),
        ([("foundItemId", ASCENDING), ("matchScore", DESCENDING)], {"name": "found_score"}),
    ],
    "claims": [
        ([("foundItemId", ASCENDING), ("status", ASCENDING)], {"name": "found_status"}),
        ([("claimantId", ASCENDING), ("createdAt", DESCENDING)], {"name": "claimant_created"}),
        ([("lostReportId", ASCENDING)], {"name": "lost"}),
        ([("status", ASCENDING), ("createdAt", DESCENDING)], {"name": "status_created"}),
        # Safety net: at most ONE approved claim per found item.
        ([("foundItemId", ASCENDING)], {"name": "one_approved_claim_per_item", "unique": True,
                                         "partialFilterExpression": {"status": "approved"}}),
    ],
    "seedTruth": [([("lostReportId", ASCENDING)], {"name": "lost"})],
}

# Read-only views that never expose sensitive data.
VIEWS = {
    "publicFoundItems": ("foundItems", [
        {"$match": {"status": {"$in": AVAILABLE_FOUND}}},
        {"$unset": SENSITIVE_FIELDS + ["finderId", "statusHistory", "returnedTo"]},
    ]),
    "lostReportStats": ("lostReports", [
        {"$project": {"category": 1, "locationName": 1, "lostDate": 1, "status": 1}},
    ]),
}


def setup_database(db):
    """Create collections with validators, indexes and views (safe to run many times)."""
    existing = set(db.list_collection_names())
    for name, validator in VALIDATORS.items():
        if name in existing:
            try:
                db.command("collMod", name, validator=validator, validationLevel="strict", validationAction="error")
            except OperationFailure as exc:
                print(f"[setup] collMod {name} skipped: {exc}")
        else:
            db.create_collection(name, validator=validator, validationLevel="strict", validationAction="error")
    if "seedTruth" not in existing:
        db.create_collection("seedTruth")
    for coll, specs in INDEXES.items():
        for keys, opts in specs:
            try:
                db[coll].create_index(keys, **opts)
            except OperationFailure as exc:
                print(f"[setup] index {opts['name']} on {coll}: {exc}")
    for view, (source, pipeline) in VIEWS.items():
        if view not in existing:
            db.command("create", view, viewOn=source, pipeline=pipeline)