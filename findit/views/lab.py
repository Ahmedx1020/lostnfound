import pandas as pd
import plotly.express as px
import streamlit as st
from pymongo.errors import WriteError

from findit import claims, matching, performance
from findit.constants import AVAILABLE_FOUND
from findit.crud import now_utc, point
from findit.db import get_db
from findit.ui import require_role, to_jsonable


def render():
    admin = require_role("admin")
    db = get_db()
    st.title("🧪 Database lab")
    st.caption("Live demonstrations of the ADBMS concepts used in FindIt.")
    tabs = st.tabs(["⚡ Indexing & explain()", "🔁 Transactions", "🎯 Matching accuracy",
                    "🧬 Schema validation", "🔐 Privacy"])
    with tabs[0]:
        _indexing(db)
    with tabs[1]:
        _transactions(db, admin)
    with tabs[2]:
        _accuracy(db)
    with tabs[3]:
        _validation(db, admin)
    with tabs[4]:
        _privacy(db)


def _indexing(db):
    st.markdown("Each query runs twice with `explain(\"executionStats\")`: first forced to a full "
                "**collection scan** (`hint: {$natural: 1}`), then with its index.")
    if st.button("Run benchmarks", type="primary"):
        with st.spinner("Running explain()…"):
            st.session_state["bench"] = performance.run_benchmarks(db)
    rows = st.session_state.get("bench")
    if rows:
        df = pd.DataFrame(rows)
        st.dataframe(df, use_container_width=True, hide_index=True)
        long = pd.concat([
            df[["Query", "Docs examined (no index)"]].rename(columns={"Docs examined (no index)": "Docs"})
            .assign(Mode="Without index"),
            df[["Query", "Docs examined (index)"]].rename(columns={"Docs examined (index)": "Docs"})
            .assign(Mode="With index"),
        ])
        long["Docs"] = long["Docs"].clip(lower=1)
        fig = px.bar(long, x="Docs", y="Query", color="Mode", barmode="group", orientation="h", log_x=True,
                     height=450, title="Documents examined (log scale): lower is better")
        st.plotly_chart(fig, use_container_width=True)
    with st.expander("All indexes"):
        st.dataframe(pd.DataFrame(performance.index_overview(db)), use_container_width=True, hide_index=True)


def _transactions(db, admin):
    st.markdown("**Scenario:** two desks approve two *different* claims for the **same** item at the "
                "same moment. Without a transaction both could succeed. With one, only one can.")
    if st.button("Run concurrent handover test", type="primary"):
        with st.spinner("Two threads approving at the same instant…"):
            try:
                results, final = claims.demo_double_handover(db, admin["_id"])
            except claims.ClaimError as exc:
                st.error(str(exc))
                return
        for col, r in zip(st.columns(2), results):
            with col:
                (st.success if r["ok"] else st.error)(f"**{r['name']}**: {r['message']} ({r['ms']:.0f} ms)")
        st.info(f"Final item status: **{final['foundStatus']}** · approved claims: **{final['approved']}** "
                f"· claim statuses: {final['claims']}")
        if final["approved"] == 1:
            st.success("✅ Exactly one handover. The transaction prevented a double handover.")


def _accuracy(db):
    st.markdown("The seed data contains lost↔found pairs of the **same item written in different words** "
                "(e.g. *dark purse* vs *black wallet*). We check where the true item ranks.")
    n = st.slider("Test pairs", 10, 100, 40, 10)
    if st.button("Evaluate", type="primary"):
        with st.spinner("Running three search methods…"):
            st.session_state["acc"] = matching.evaluate_matching(db, n)
    if st.session_state.get("acc"):
        rows, used = st.session_state["acc"]
        if not rows:
            st.warning("No open ground-truth pairs found. Run the seed script.")
            return
        df = pd.DataFrame(rows).round(2)
        st.caption(f"Evaluated on {used} known pairs.")
        st.dataframe(df, use_container_width=True, hide_index=True)
        melted = df.melt(id_vars="Method", value_vars=["Top-1 %", "Top-5 %", "Top-10 %"])
        st.plotly_chart(px.bar(melted, x="variable", y="value", color="Method", barmode="group",
                               labels={"variable": "", "value": "% of pairs found"}), use_container_width=True)


def _validation(db, admin):
    now = now_utc()
    loc = point(67.0645, 24.9320)
    tests = {
        "Lost report with unknown category 'spaceship'": ("lostReports", {
            "userId": admin["_id"], "category": "spaceship", "title": "My spaceship",
            "description": "Parked it near the library and now it is gone.", "lastSeenLocation": loc,
            "lostDate": now, "status": "open", "createdAt": now}),
        "Found item without location and storage place": ("foundItems", {
            "finderId": admin["_id"], "category": "keys", "title": "Keys",
            "description": "A bunch of keys found somewhere.", "foundDate": now, "status": "unclaimed",
            "statusHistory": [], "createdAt": now}),
        "User with invalid e-mail and role": ("users", {
            "name": "Test", "email": "not-an-email", "role": "superuser", "passwordHash": "x" * 30,
            "createdAt": now}),
        "Claim with invalid status 'maybe'": ("claims", {
            "lostReportId": admin["_id"], "foundItemId": admin["_id"], "claimantId": admin["_id"],
            "status": "maybe", "createdAt": now}),
        "✅ Valid lost report (inserted, then removed)": ("lostReports", {
            "userId": admin["_id"], "category": "wallet", "title": "Test wallet",
            "description": "A valid test document for validation.", "lastSeenLocation": loc,
            "lostDate": now, "status": "open", "createdAt": now}),
    }
    choice = st.selectbox("Try inserting…", list(tests))
    coll, doc = tests[choice]
    st.json(to_jsonable(doc), expanded=False)
    if st.button("Insert into MongoDB", type="primary"):
        try:
            res = db[coll].insert_one(dict(doc))
            db[coll].delete_one({"_id": res.inserted_id})
            st.success("Accepted by the validator (test document removed again).")
        except WriteError as exc:
            st.error(f"❌ Rejected by the $jsonSchema validator (code {exc.code})")
            st.json(to_jsonable(exc.details.get("errInfo", exc.details)))
    with st.expander(f"Validator of `{coll}`"):
        info = db.command("listCollections", filter={"name": coll})["cursor"]["firstBatch"][0]
        st.json(to_jsonable(info["options"].get("validator", {})))


def _privacy(db):
    doc = (db.foundItems.find_one({"category": "phone", "attributes.imei": {"$exists": True},
                                   "status": {"$in": AVAILABLE_FOUND}})
           or db.foundItems.find_one({"status": {"$in": AVAILABLE_FOUND}}))
    if not doc:
        st.info("No available found items.")
        return
    public = db.publicFoundItems.find_one({"_id": doc["_id"]})
    a, b = st.columns(2)
    with a:
        st.markdown("**🔓 Staff view: full document**")
        st.json(to_jsonable(doc))
    with b:
        st.markdown("**🌐 Public view: `publicFoundItems` MongoDB view**")
        st.json(to_jsonable(public))
    st.caption("The view uses $unset to remove IMEI, ID and serial numbers, hidden notes, finder ID and history. "
               "A database user with the `finditAnalyst` role can only read this view.")