import pandas as pd
import plotly.express as px
import streamlit as st

from findit import crud, matching
from findit.constants import CATEGORIES
from findit.db import get_db
from findit.ui import cat_label, item_card, location_picker


def render():
    db = get_db()
    st.title("🔎 Browse found items")
    st.caption("Public view. IMEI and ID numbers, the finder's identity and hidden notes are never shown here.")
    mode = st.radio("Search by", ["🔤 Description (smart text search)", "📍 Near a place (geospatial)"],
                    horizontal=True)
    cats = st.multiselect("Categories", CATEGORIES, format_func=cat_label)

    if mode.startswith("🔤"):
        c1, c2 = st.columns([3, 1])
        q = c1.text_input("What are you looking for?", placeholder="e.g. dark purse with cards")
        smart = c2.toggle("Synonyms", value=True, help="purse ↔ wallet, mobile ↔ phone, dark ↔ black…")
        results = crud.search_found_items(db, q, cats, smart=smart)
        if q.strip() and smart:
            st.caption(f"MongoDB `$text` terms: `{matching.expand_query(q)}`")
    else:
        c1, c2 = st.columns([3, 1])
        with c1:
            place = location_picker(db, "Place", "browse_place")
        radius = c2.slider("Radius (km)", 0.2, 10.0, 1.0, 0.2)
        results = matching.found_items_near(db, place["lon"], place["lat"], radius, cats)

    st.markdown(f"**{len(results)}** items")
    if not results:
        return
    df = pd.DataFrame([{"title": r["title"], "category": cat_label(r["category"]),
                        "lon": r["foundLocation"]["coordinates"][0], "lat": r["foundLocation"]["coordinates"][1]}
                       for r in results])
    fig = px.scatter_map(df, lat="lat", lon="lon", color="category", hover_name="title", zoom=12,
                         height=340, map_style="carto-positron")
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), showlegend=False)
    st.plotly_chart(fig, use_container_width=True)
    shown = results[:30]
    for i in range(0, len(shown), 3):
        for col, doc in zip(st.columns(3), shown[i:i + 3]):
            with col:
                item_card(doc, distance=doc.get("distanceMeters"))