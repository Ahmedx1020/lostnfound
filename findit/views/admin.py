from datetime import date

import pandas as pd
import streamlit as st

from findit import backup, crud
from findit.constants import ROLES
from findit.db import get_client, get_db
from findit.ui import flash, fmt_dt, require_role


def render():
    admin = require_role("admin")
    db = get_db()
    st.title("⚙️ Administration")
    t1, t2, t3 = st.tabs(["👥 Users", "🧹 Data maintenance", "💾 Backup & restore"])
    with t1:
        _users(db, admin)
    with t2:
        _maintenance(db)
    with t3:
        _backup(db)


def _users(db, admin):
    q = st.text_input("Search name or e-mail")
    users = crud.list_users(db, q)
    st.dataframe(pd.DataFrame([{"Name": u["name"], "Email": u["email"], "Role": u["role"],
                                "Joined": fmt_dt(u.get("createdAt"), False)} for u in users]),
                 use_container_width=True, hide_index=True, height=300)
    if not users:
        return
    i = st.selectbox("Select user", range(len(users)),
                     format_func=lambda i: f"{users[i]['name']} <{users[i]['email']}>")
    u = users[i]
    c1, c2 = st.columns(2)
    role = c1.selectbox("Role", ROLES, index=ROLES.index(u["role"]), key=f"role_{u['_id']}")
    if c1.button("Update role"):
        crud.set_user_role(db, u["_id"], role)
        flash("success", f"{u['name']} is now {role}.")
        st.rerun()
    if c2.button("🗑 Delete user", disabled=u["_id"] == admin["_id"]):
        try:
            crud.delete_user(db, u["_id"])
        except ValueError as exc:
            st.error(str(exc))
        else:
            flash("success", "User deleted.")
            st.rerun()


def _maintenance(db):
    counts = list(db.foundItems.aggregate([{"$group": {"_id": "$status", "count": {"$sum": 1}}},
                                           {"$sort": {"count": -1}}]))
    st.dataframe(pd.DataFrame(counts).rename(columns={"_id": "Found item status"}), hide_index=True)
    days = st.number_input("Flag unclaimed items older than (days)", 30, 365, 90)
    c1, c2, c3 = st.columns(3)
    if c1.button("🏷 Flag for donation", use_container_width=True):
        flash("success", f"{crud.flag_old_unclaimed(db, int(days))} items flagged for donation.")
        st.rerun()
    if c2.button("🎁 Mark flagged as donated", use_container_width=True):
        flash("success", f"{crud.donate_flagged(db)} items marked donated.")
        st.rerun()
    if c3.button("🧹 Delete cancelled lost reports", use_container_width=True):
        flash("success", f"{crud.purge_cancelled_lost(db)} cancelled reports deleted.")
        st.rerun()


def _backup(db):
    st.markdown("**1. Backup**: export every collection as MongoDB Extended JSON (zip).")
    if st.button("Prepare backup"):
        with st.spinner("Exporting…"):
            data, counts = backup.export_zip(db)
        st.session_state["backup"] = (data, counts)
    if st.session_state.get("backup"):
        data, counts = st.session_state["backup"]
        st.write(counts)
        st.download_button("⬇️ Download backup", data, file_name=f"findit-backup-{date.today()}.zip",
                           mime="application/zip")
    st.divider()
    st.markdown("**2. Restore** into a separate database `findit_restore`, then compare counts.")
    up = st.file_uploader("Backup zip", type="zip")
    if up and st.button("Restore"):
        with st.spinner("Restoring…"):
            restored = backup.restore_zip(get_client(), up.getvalue())
        st.dataframe(pd.DataFrame([{"Collection": c, "Live": db[c].estimated_document_count(), "Restored": n}
                                   for c, n in restored.items()]), hide_index=True)
        st.success("Restore complete. The counts match when the backup is current.")
    if st.button("Drop findit_restore"):
        get_client().drop_database("findit_restore")
        st.success("Dropped.")
    st.divider()
    st.markdown("**Command-line backup (for the report)**")
    st.code('mongodump --uri "$MONGODB_URI" --db findit --gzip --out backups/2026-12-29\n'
            'mongorestore --uri "$MONGODB_URI" --gzip --nsFrom "findit.*" --nsTo "findit_restore.*" '
            'backups/2026-12-29', language="bash")