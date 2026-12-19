"""Shared UI helpers for the Streamlit pages."""
import html
import json
from datetime import timedelta, timezone

import streamlit as st
from bson import json_util

from .constants import ATTRIBUTE_LABELS, CATEGORY_LABELS, SENSITIVE_ATTRIBUTES

PKT = timezone(timedelta(hours=5), "PKT")

STATUS_COLORS = {
    "open": "#2563eb", "claimed": "#d97706", "closed": "#16a34a", "cancelled": "#6b7280",
    "unclaimed": "#2563eb", "claim_pending": "#d97706", "returned": "#16a34a",
    "flagged_for_donation": "#db2777", "donated": "#7c3aed", "disposed": "#6b7280",
    "pending": "#d97706", "approved": "#16a34a", "rejected": "#dc2626",
}

CSS = """
<style>
.fi-hero {padding: 2rem 2.2rem; border-radius: 18px; margin-bottom: 1.2rem;
  background: linear-gradient(135deg, #4f46e5 0%, #7c3aed 50%, #db2777 100%); color: #fff;}
.fi-hero h1 {color: #fff; margin: 0; font-size: 2.5rem;}
.fi-hero p {color: #f1f5f9; font-size: 1.1rem; margin: .4rem 0 0;}
.fi-badge {display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: .78rem;
  font-weight: 600; margin: 2px 6px 2px 0;}
.fi-score {font-size: 2.2rem; font-weight: 800; line-height: 1; text-align: center;}
.fi-score-label {font-size: .8rem; color: #64748b; text-align: center;}
.fi-step {background: #f5f3ff; border-radius: 14px; padding: 1rem; height: 100%;}
.fi-step b {color: #6d28d9;}
</style>
"""


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


def badge(text, color="#6d28d9"):
    return (f"<span class='fi-badge' style='background:{color}1a;color:{color};"
            f"border:1px solid {color}55'>{html.escape(str(text))}</span>")


def status_badge(status):
    return badge(status.replace("_", " "), STATUS_COLORS.get(status, "#6b7280"))


def cat_label(category):
    return CATEGORY_LABELS.get(category, category)


def as_local(dt):
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(PKT)


def fmt_dt(dt, with_time=True):
    d = as_local(dt)
    if not d:
        return "—"
    return d.strftime("%d %b %Y, %I:%M %p" if with_time else "%d %b %Y")


def fmt_distance(m):
    if m is None:
        return "—"
    return f"{m:.0f} m" if m < 1000 else f"{m / 1000:.1f} km"


def to_jsonable(doc):
    return json.loads(json_util.dumps(doc))


def current_user():
    return st.session_state.get("user")


def require_login():
    user = current_user()
    if not user:
        st.warning("Please log in from the sidebar to use this page.")
        st.stop()
    return user


def require_role(*roles):
    user = require_login()
    if user["role"] not in roles:
        st.error("You don't have permission to view this page.")
        st.stop()
    return user


def flash(kind, message):
    st.session_state["_flash"] = (kind, message)


def show_flash():
    item = st.session_state.pop("_flash", None)
    if item:
        getattr(st, item[0])(item[1])


@st.cache_data(ttl=900, show_spinner=False)
def load_locations(_db):
    return [{"_id": l["_id"], "name": l["name"], "area": l.get("area", ""),
             "lon": l["coordinates"]["coordinates"][0], "lat": l["coordinates"]["coordinates"][1]}
            for l in _db.locations.find().sort("name", 1)]


def location_picker(db, label, key):
    locs = load_locations(db)
    if not locs:
        st.error("No locations in the database — run `python scripts/seed.py --reset` first.")
        st.stop()
    i = st.selectbox(label, range(len(locs)), key=key,
                     format_func=lambda i: f"{locs[i]['name']} · {locs[i]['area']}")
    return locs[i]


def attribute_chips(attrs):
    chips = []
    for key, value in (attrs or {}).items():
        if key in SENSITIVE_ATTRIBUTES:
            continue
        if isinstance(value, list):
            value = ", ".join(map(str, value))
        chips.append(badge(f"{ATTRIBUTE_LABELS.get(key, key)}: {value}", "#475569"))
    return " ".join(chips)


def item_card(doc, distance=None):
    with st.container(border=True):
        st.markdown(f"**{html.escape(doc['title'])}**  \n{badge(cat_label(doc['category']))}"
                    f"{status_badge(doc['status'])}", unsafe_allow_html=True)
        dist = f" · {fmt_distance(distance)} away" if distance is not None else ""
        when = doc.get("foundDate") or doc.get("lostDate")
        st.caption(f"📍 {doc.get('locationName', '')}{dist} · 🗓 {fmt_dt(when)}")
        st.write(doc["description"])
        chips = attribute_chips(doc.get("attributes"))
        if chips:
            st.markdown(chips, unsafe_allow_html=True)
        if doc.get("storedAt"):
            st.caption(f"🏢 Collect from: {doc['storedAt']}")


def score_color(score):
    return "#16a34a" if score >= 70 else "#d97706" if score >= 45 else "#64748b"


def match_card(doc):
    scores = doc.get("scores", {})
    with st.container(border=True):
        left, right = st.columns([5, 1])
        with left:
            st.markdown(f"**{html.escape(doc['title'])}**  \n{badge(cat_label(doc['category']))}"
                        f"{status_badge(doc['status'])}", unsafe_allow_html=True)
            when = doc.get("foundDate") or doc.get("lostDate")
            st.caption(f"📍 {doc.get('locationName', '')} · {fmt_distance(doc.get('distanceMeters'))} away · "
                       f"🗓 {fmt_dt(when)} ({doc.get('dateGapDays', 0):.1f} days apart)")
            st.write(doc["description"])
            if doc.get("storedAt"):
                st.caption(f"🏢 Kept at: {doc['storedAt']}")
        with right:
            st.markdown(f"<div class='fi-score' style='color:{score_color(doc['matchScore'])}'>"
                        f"{doc['matchScore']:.0f}%</div><div class='fi-score-label'>match score</div>",
                        unsafe_allow_html=True)
        cols = st.columns(4)
        for col, (label, key) in zip(cols, [("Text", "text"), ("Category", "category"),
                                            ("Distance", "distance"), ("Date", "date")]):
            value = float(scores.get(key, 0))
            col.progress(min(max(value, 0.0), 1.0), text=f"{label} {value * 100:.0f}%")