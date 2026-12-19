from datetime import datetime, time as dtime

import streamlit as st
from pymongo.errors import WriteError

from findit import crud, matching
from findit.constants import ATTRIBUTE_LABELS, CATEGORIES, CATEGORY_ATTRIBUTES
from findit.db import get_db
from findit.ui import PKT, cat_label, location_picker, match_card, require_login

DESKS = ["Security Office, Block A", "Lost & Found Desk, Admin Block", "Library Counter", "I am keeping it myself"]


def _attribute_inputs(category, prefix):
    attrs, cols = {}, st.columns(2)
    for i, key in enumerate(CATEGORY_ATTRIBUTES[category]):
        attrs[key] = cols[i % 2].text_input(ATTRIBUTE_LABELS.get(key, key), key=f"{prefix}_{category}_{key}")
    return attrs


def _when(label, prefix):
    today = datetime.now(PKT).date()
    c1, c2 = st.columns(2)
    d = c1.date_input(label, value=today, max_value=today, key=f"{prefix}_date")
    t = c2.time_input("Approximate time", value=dtime(12, 0), key=f"{prefix}_time")
    return datetime.combine(d, t, tzinfo=PKT)


def _validate(title, description):
    errors = []
    if len(title.strip()) < 3:
        errors.append("Title must be at least 3 characters.")
    if len(description.strip()) < 10:
        errors.append("Description must be at least 10 characters.")
    for e in errors:
        st.error(e)
    return not errors


def render_lost():
    user = require_login()
    db = get_db()
    st.title("📝 Report a lost item")
    st.caption("Describe it in your own words. FindIt matches by meaning, place and time.")
    category = st.selectbox("What did you lose?", CATEGORIES, format_func=cat_label, key="lost_cat")
    with st.form("lost_form"):
        title = st.text_input("Short title *", placeholder="e.g. Black leather wallet")
        description = st.text_area("Description *", height=110,
                                   placeholder="Colour, brand, what was inside, stickers, scratches…")
        st.markdown("**Details** (these fields change with the category: flexible schema)")
        attributes = _attribute_inputs(category, "lost")
        place = location_picker(db, "Where did you last have it? *", "lost_place")
        lost_at = _when("Date lost *", "lost")
        hint = st.text_input("🔒 Secret detail only the owner would know",
                             help="Never shown publicly. Staff use it to verify your claim.")
        submitted = st.form_submit_button("Submit & find matches", type="primary", use_container_width=True)
    if not submitted or not _validate(title, description):
        return
    try:
        doc = crud.create_lost_report(db, user_id=user["_id"], category=category, title=title,
                                      description=description, attributes=attributes, place=place,
                                      lost_at=lost_at, verification_hint=hint)
    except WriteError as exc:
        st.error(f"MongoDB schema validation rejected the report: {exc}")
        return
    st.success("✅ Report saved. Running the matching pipeline…")
    results = matching.find_matches(db, doc["_id"], "lost_to_found")
    if results:
        st.balloons()
        st.subheader(f"🎯 {len(results)} possible matches")
        for r in results:
            match_card(r)
        st.info("Go to **My reports & matches** to claim an item.")
    else:
        st.info("No matches yet. Your report stays open, so check back later.")


def render_found():
    user = require_login()
    db = get_db()
    st.title("📦 Report a found item")
    category = st.selectbox("What did you find?", CATEGORIES, format_func=cat_label, key="found_cat")
    with st.form("found_form"):
        title = st.text_input("Short title *", placeholder="e.g. Black wallet")
        description = st.text_area("Public description *", height=110,
                                   placeholder="Describe it, but keep one identifying detail private (below).")
        st.markdown("**Details**")
        attributes = _attribute_inputs(category, "found")
        place = location_picker(db, "Where did you find it? *", "found_place")
        found_at = _when("Date found *", "found")
        stored_at = st.selectbox("Where is it kept now? *", DESKS)
        notes = st.text_input("🔒 Private notes for staff (e.g. 'photo of a cat inside')",
                              help="Hidden from the public. Used to check claims.")
        submitted = st.form_submit_button("Submit found item", type="primary", use_container_width=True)
    if not submitted or not _validate(title, description):
        return
    try:
        doc = crud.create_found_item(db, finder_id=user["_id"], category=category, title=title,
                                     description=description, attributes=attributes, place=place,
                                     found_at=found_at, stored_at=stored_at, private_notes=notes)
    except WriteError as exc:
        st.error(f"MongoDB schema validation rejected the item: {exc}")
        return
    st.success("✅ Thank you! Item recorded.")
    results = matching.find_matches(db, doc["_id"], "found_to_lost")
    if not results:
        st.info("No matching lost reports yet. The owner will see it when they report.")
    elif user["role"] in ("staff", "admin"):
        st.subheader(f"🎯 {len(results)} possible owners")
        for r in results:
            match_card(r)
    else:
        st.balloons()
        st.success(f"🎉 {len(results)} people reported losing something similar "
                   f"(best match {results[0]['matchScore']:.0f}%). They will see your item in their matches.")