import html

import pandas as pd
import streamlit as st

from findit import claims, crud, matching
from findit.constants import AVAILABLE_FOUND, OPEN_LOST
from findit.db import get_db
from findit.ui import (attribute_chips, cat_label, flash, fmt_dt, match_card, require_login,
                       status_badge)


def render():
    user = require_login()
    db = get_db()
    st.title("🤝 My reports & matches")
    t1, t2, t3 = st.tabs(["📝 Things I lost", "📦 Things I found", "🙋 My claims"])
    with t1:
        _lost_tab(db, user)
    with t2:
        _found_tab(db, user)
    with t3:
        _claims_tab(db, user)


def _lost_tab(db, user):
    reports = crud.my_lost_reports(db, user["_id"])
    if not reports:
        st.info("You have no lost reports yet. Use **Report lost item**.")
        return
    idx = st.selectbox("Choose a report", range(len(reports)),
                       format_func=lambda i: f"{cat_label(reports[i]['category'])} · {reports[i]['title']} "
                                             f"· {reports[i]['status']}")
    r = reports[idx]
    rid = str(r["_id"])
    with st.container(border=True):
        st.markdown(f"### {html.escape(r['title'])} {status_badge(r['status'])}", unsafe_allow_html=True)
        st.caption(f"📍 {r.get('locationName', '')} · 🗓 {fmt_dt(r['lostDate'])}")
        st.write(r["description"])
        chips = attribute_chips(r.get("attributes"))
        if chips:
            st.markdown(chips, unsafe_allow_html=True)
        if r.get("verificationHint"):
            st.caption(f"🔒 Your secret detail (only you and staff see this): {r['verificationHint']}")

    is_open = r["status"] in OPEN_LOST
    c1, c2, c3, c4 = st.columns(4)
    if c1.button("🔄 Find matches", key=f"find_{rid}", type="primary", disabled=not is_open,
                 use_container_width=True):
        with st.spinner("Running the matching aggregation pipeline…"):
            st.session_state[f"matches_{rid}"] = matching.find_matches(db, r["_id"], "lost_to_found")
    with c2.popover("✏️ Edit", use_container_width=True, disabled=not is_open):
        with st.form(f"edit_{rid}"):
            new_title = st.text_input("Title", r["title"])
            new_desc = st.text_area("Description", r["description"])
            if st.form_submit_button("Save"):
                crud.update_lost_report(db, r["_id"], user["_id"],
                                        {"title": new_title.strip(), "description": new_desc.strip()})
                st.session_state.pop(f"matches_{rid}", None)
                flash("success", "Report updated.")
                st.rerun()
    if c3.button("🚫 Cancel", key=f"cancel_{rid}", disabled=r["status"] != "open", use_container_width=True):
        crud.cancel_lost_report(db, r["_id"], user["_id"])
        flash("info", "Report cancelled.")
        st.rerun()
    if c4.button("🗑 Delete", key=f"del_{rid}", disabled=r["status"] not in ("open", "cancelled"),
                 use_container_width=True):
        try:
            crud.delete_lost_report(db, r["_id"], user["_id"])
        except ValueError as exc:
            st.error(str(exc))
        else:
            flash("success", "Report deleted.")
            st.rerun()

    results = st.session_state.get(f"matches_{rid}")
    if results is None:
        if is_open:
            st.info(f"{crud.count_saved_matches(db, r['_id'])} saved suggestions. "
                    f"Click **Find matches** to refresh the ranking.")
        return
    if not results:
        st.warning("No candidates yet. New found items are matched as they arrive, so check again later.")
        return
    st.subheader(f"🎯 Top {len(results)} candidates")
    for doc in results:
        match_card(doc)
        if is_open and doc["status"] in AVAILABLE_FOUND:
            with st.popover("🙋 This is mine. Claim it"):
                with st.form(f"claim_{rid}_{doc['_id']}"):
                    detail = st.text_area("A hidden detail only the owner would know *",
                                          placeholder="e.g. there is a photo of a cat in the back pocket")
                    extra = st.text_input("Anything else (contents, marks, when you lost it)")
                    if st.form_submit_button("Submit claim", type="primary"):
                        if len(detail.strip()) < 5:
                            st.error("Please describe a hidden detail.")
                        else:
                            try:
                                claims.create_claim(db, lost_id=r["_id"], found_id=doc["_id"],
                                                    claimant_id=user["_id"], hidden_detail=detail,
                                                    extra_details=extra)
                            except claims.ClaimError as exc:
                                st.error(str(exc))
                            else:
                                st.session_state.pop(f"matches_{rid}", None)
                                flash("success", f"Claim submitted! Staff will verify it. "
                                                 f"The item is kept at: {doc.get('storedAt', 'the desk')}.")
                                st.rerun()


def _found_tab(db, user):
    items = crud.my_found_items(db, user["_id"])
    if not items:
        st.info("You haven't reported any found items yet.")
        return
    idx = st.selectbox("Choose an item", range(len(items)),
                       format_func=lambda i: f"{cat_label(items[i]['category'])} · {items[i]['title']} "
                                             f"· {items[i]['status']}")
    it = items[idx]
    with st.container(border=True):
        st.markdown(f"### {html.escape(it['title'])} {status_badge(it['status'])}", unsafe_allow_html=True)
        st.caption(f"📍 {it.get('locationName', '')} · 🗓 {fmt_dt(it['foundDate'])} · 🏢 {it['storedAt']}")
        st.write(it["description"])
        st.markdown("**Status history (embedded array)**")
        for h in it.get("statusHistory", []):
            st.markdown(f"- {status_badge(h['status'])} {fmt_dt(h['at'])}", unsafe_allow_html=True)
    if it["status"] in AVAILABLE_FOUND and st.button("🔍 Look for possible owners", key=f"owners_{it['_id']}"):
        res = matching.find_matches(db, it["_id"], "found_to_lost")
        if res:
            st.success(f"{len(res)} possible owners found (best match {res[0]['matchScore']:.0f}%). "
                       f"Their identities stay private. They will see your item in their matches.")
        else:
            st.info("No matching lost reports yet.")


def _claims_tab(db, user):
    rows = crud.my_claims(db, user["_id"])
    if not rows:
        st.info("No claims yet.")
        return
    st.dataframe(pd.DataFrame([{
        "Item": c["item"]["title"], "Category": cat_label(c["item"]["category"]), "Status": c["status"],
        "Submitted": fmt_dt(c["createdAt"]), "Decided": fmt_dt(c.get("decidedAt")),
        "Collect from": c["item"].get("storedAt", ""), "Note": c.get("rejectReason", ""),
    } for c in rows]), use_container_width=True, hide_index=True)