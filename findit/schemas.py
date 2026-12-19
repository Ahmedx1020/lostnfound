"""$jsonSchema validators applied to every collection."""
from .constants import CATEGORIES, CLAIM_STATUSES, FOUND_STATUSES, LOCATION_TYPES, LOST_STATUSES, ROLES

POINT = {
    "bsonType": "object",
    "required": ["type", "coordinates"],
    "properties": {
        "type": {"enum": ["Point"]},
        "coordinates": {"bsonType": "array", "minItems": 2, "maxItems": 2,
                        "items": {"bsonType": ["double", "int", "long"]}},
    },
}
STRING = {"bsonType": "string"}
DATE = {"bsonType": "date"}
OID = {"bsonType": "objectId"}


def _schema(required, properties):
    return {"$jsonSchema": {"bsonType": "object", "required": required, "properties": properties}}


VALIDATORS = {
    "users": _schema(["name", "email", "role", "passwordHash", "createdAt"], {
        "name": {"bsonType": "string", "minLength": 2, "maxLength": 80},
        "email": {"bsonType": "string", "pattern": "^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$"},
        "phone": STRING,
        "role": {"enum": ROLES},
        "passwordHash": {"bsonType": "string", "minLength": 20},
        "createdAt": DATE,
    }),
    "locations": _schema(["name", "type", "area", "coordinates"], {
        "name": STRING, "type": {"enum": LOCATION_TYPES}, "area": STRING, "coordinates": POINT,
    }),
    "lostReports": _schema(
        ["userId", "category", "title", "description", "lastSeenLocation", "lostDate", "status", "createdAt"], {
            "userId": OID,
            "category": {"enum": CATEGORIES},
            "title": {"bsonType": "string", "minLength": 3, "maxLength": 120},
            "description": {"bsonType": "string", "minLength": 10, "maxLength": 2000},
            "attributes": {"bsonType": "object"},
            "lastSeenLocation": POINT,
            "locationId": OID,
            "locationName": STRING,
            "lostDate": DATE,
            "status": {"enum": LOST_STATUSES},
            "verificationHint": {"bsonType": "string", "maxLength": 300},
            "createdAt": DATE,
        }),
    "foundItems": _schema(
        ["finderId", "category", "title", "description", "foundLocation", "foundDate", "storedAt",
         "status", "statusHistory", "createdAt"], {
            "finderId": OID,
            "category": {"enum": CATEGORIES},
            "title": {"bsonType": "string", "minLength": 3, "maxLength": 120},
            "description": {"bsonType": "string", "minLength": 10, "maxLength": 2000},
            "attributes": {"bsonType": "object"},
            "foundLocation": POINT,
            "locationId": OID,
            "locationName": STRING,
            "foundDate": DATE,
            "storedAt": {"bsonType": "string", "minLength": 2},
            "status": {"enum": FOUND_STATUSES},
            "statusHistory": {"bsonType": "array", "items": {
                "bsonType": "object", "required": ["status", "at"],
                "properties": {"status": STRING, "at": DATE}}},
            "privateNotes": {"bsonType": "string", "maxLength": 500},
            "createdAt": DATE,
        }),
    "matches": _schema(["lostReportId", "foundItemId", "matchScore"], {
        "lostReportId": OID, "foundItemId": OID,
        "matchScore": {"bsonType": ["double", "int"], "minimum": 0, "maximum": 100},
        "distanceMeters": {"bsonType": ["double", "int"]},
        "dateGapDays": {"bsonType": ["double", "int"]},
    }),
    "claims": _schema(["lostReportId", "foundItemId", "claimantId", "status", "createdAt"], {
        "lostReportId": OID, "foundItemId": OID, "claimantId": OID,
        "verificationAnswers": {"bsonType": "object"},
        "status": {"enum": CLAIM_STATUSES},
        "createdAt": DATE,
    }),
}