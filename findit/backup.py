"""In-app backup (Extended JSON zip) and restore into a separate database."""
import io
import zipfile

from bson import json_util
from bson.json_util import JSONMode, JSONOptions

BACKUP_COLLECTIONS = ["users", "locations", "lostReports", "foundItems", "matches", "claims", "seedTruth"]
OPTIONS = JSONOptions(json_mode=JSONMode.CANONICAL, tz_aware=True)


def export_zip(db):
    buf, counts = io.BytesIO(), {}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for coll in BACKUP_COLLECTIONS:
            lines = [json_util.dumps(doc, json_options=OPTIONS) for doc in db[coll].find()]
            zf.writestr(f"{coll}.jsonl", "\n".join(lines))
            counts[coll] = len(lines)
    return buf.getvalue(), counts


def restore_zip(client, data, target_db="findit_restore"):
    tdb, counts = client[target_db], {}
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for name in zf.namelist():
            if not name.endswith(".jsonl"):
                continue
            coll = name[:-6]
            tdb[coll].drop()
            docs = [json_util.loads(line, json_options=OPTIONS)
                    for line in zf.read(name).decode().splitlines() if line.strip()]
            for i in range(0, len(docs), 1000):
                tdb[coll].insert_many(docs[i:i + 1000], ordered=False)
            counts[coll] = len(docs)
    return counts