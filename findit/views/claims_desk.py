import html

import pandas as pd
import streamlit as st

from findit import claims
from findit.constants import SENSITIVE_ATTRIBUTES
from findit.db import get_db
from findit.ui import badge, cat_label, flash, fmt_dt, require_role, status_badge


def render():
    staff = require_role("staff", "admin")
    db = get_db()
    st.title("🛡️ Claims desk")
    t1, t2 = st.tabs(["⏳ Pending claims", "✅ Recent handovers"])
    with t1:
        pending = claims.pending_claims(db)
        st.caption(f"{len(pending)} pending claims, oldest first. Approving runs one multi-document ACID transaction.")
        for c in pending:
            _claim_card(db, staff, c)
    with t2:
        rows = claims.recent_handovers(db)
        st.dataframe(pd.DataFrame([{
            "Item": r["item"]["title"], "Category": cat_label(r["item"]["category"]),
            "Owner": r["owner"]["name"], "Handed over": fmt_dt(r.get("handedOverAt")),
            "Desk": r["item"].get("storedAt", ""),
        } for r in rows]), use_container_width=True, hide_index=True)


def _claim_card(db, staff, c):
    lost, found, who = c["lost"], c["found"], c["claimant"]
    cid = str(c["_id"])
    competing = c["competing"][0]["n"] if c["competing"] else 1
    answer = c.get("verificationAnswers", {})
    with st.container(border=True):
        extra = badge(f"{competing} competing claims", "#dc2626") if competing > 1 else ""
        st.markdown(f"#### {html.escape(found['title'])} {status_badge(found['status'])} {extra}",
                    unsafe_allow_html=True)
        a, b, cc = st.columns(3)
        with a:
            st.markdown("**📦 Found item (staff view)**")
            st.write(found["description"])
            st.caption(f"📍 {found.get('locationName', '')} · {fmt_dt(found['foundDate'])}")
            st.markdown(f"🔒 Finder's private notes: **{found.get('privateNotes', '—')}**")
            for k in SENSITIVE_ATTRIBUTES:
                if found.get("attributes", {}).get(k):
                    st.caption(f"🔒 {k}: {found['attributes'][k]}")
        with b:
            st.markdown("**📝 Claimant's lost report**")
            st.write(lost["description"])
            st.caption(f"📍 {lost.get('locationName', '')} · {fmt_dt(lost['lostDate'])}")
            st.markdown(f"🔒 Owner's secret detail: **{lost.get('verificationHint', '—')}**")
        with cc:
            st.markdown(f"**🙋 Claim by {html.escape(who['name'])}**")
            st.caption(f"{who.get('email', '')} · {who.get('phone', '')} · {fmt_dt(c['createdAt'])}")
            st.info(answer.get("hiddenDetail", "—"))
            if answer.get("extraDetails"):
                st.caption(answer["extraDetails"])
            sim = claims.verification_similarity(answer.get("hiddenDetail", ""), found.get("privateNotes", ""))
            st.progress(sim, text=f"Answer matches finder's notes: {sim * 100:.0f}%")
        reason = st.text_input("Rejection reason", "Verification details did not match", key=f"reason_{cid}")
        b1, b2 = st.columns(2)
        if b1.button("✅ Approve & hand over", key=f"ap_{cid}", type="primary", use_container_width=True):
            try:
                claims.approve_claim(db, c["_id"], staff["_id"])
            except claims.ClaimError as exc:
                st.error(str(exc))
            else:
                flash("success", f"Handed over to {who['name']}. Item, report and claim were updated atomically.")
                st.rerun()
        if b2.button("❌ Reject", key=f"rj_{cid}", use_container_width=True):
            try:
                claims.reject_claim(db, c["_id"], staff["_id"], reason)
            except claims.ClaimError as exc:
                st.error(str(exc))
            else:
                flash("info", "Claim rejected.")
                st.rerun()