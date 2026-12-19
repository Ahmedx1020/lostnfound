import pandas as pd
import plotly.express as px
import streamlit as st

from findit import crud
from findit.db import get_db
from findit.ui import cat_label, item_card


@st.cache_data(ttl=60, show_spinner=False)
def _stats(_db):
    return crud.headline_stats(_db)


@st.cache_data(ttl=120, show_spinner=False)
def _points(_db):
    return crud.recent_found_points(_db)


def render():
    db = get_db()
    st.markdown("""<div class="fi-hero"><h1>🔎 FindIt</h1>
    <p>Smart lost-and-found for campus and Karachi. Lost and found reports are matched by
    <b>meaning</b>, <b>place</b> and <b>time</b>, not just exact keywords.</p></div>""", unsafe_allow_html=True)

    s = _stats(db)
    c = st.columns(4)
    c[0].metric("Lost reports", f"{s['lost']:,}")
    c[1].metric("Found items", f"{s['found']:,}")
    c[2].metric("Waiting for owners", f"{s['waiting']:,}")
    c[3].metric("Recovery rate", f"{s['rate']:.1f}%")

    st.subheader("How it works")
    steps = [("1. Report", "Lost something? Found something? Submit a report with a place and time."),
             ("2. Match", "A MongoDB aggregation pipeline scores text, category, distance and date."),
             ("3. Verify", "The owner answers a secret question. Staff compare it with the finder's notes."),
             ("4. Hand over", "One ACID transaction closes everything, so double handovers can't happen.")]
    for col, (title, text) in zip(st.columns(4), steps):
        col.markdown(f"<div class='fi-step'><b>{title}</b><br>{text}</div>", unsafe_allow_html=True)

    st.write("")
    left, right = st.columns([3, 2])
    with left:
        st.subheader("🗺️ Items waiting to be collected (last 60 days)")
        df = pd.DataFrame(_points(db))
        if df.empty:
            st.info("No data yet — run the seed script.")
        else:
            df["category"] = df["category"].map(cat_label)
            fig = px.scatter_map(df, lat="lat", lon="lon", color="category", hover_name="title",
                                 hover_data={"locationName": True, "lat": False, "lon": False},
                                 zoom=10.3, center={"lat": 24.89, "lon": 67.07}, height=480,
                                 map_style="carto-positron")
            fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), legend=dict(orientation="h", y=-0.05))
            st.plotly_chart(fig, use_container_width=True)
    with right:
        st.subheader("🆕 Just found")
        for doc in crud.recent_found(db, 4):
            item_card(doc)