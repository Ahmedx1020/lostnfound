import pandas as pd
import plotly.express as px
import streamlit as st

from findit import reports
from findit.db import get_db
from findit.ui import cat_label, fmt_dt, location_picker, require_role

WEEKDAYS = {1: "Sun", 2: "Mon", 3: "Tue", 4: "Wed", 5: "Thu", 6: "Fri", 7: "Sat"}


@st.cache_data(ttl=120, show_spinner="Running aggregation pipelines…")
def _dashboard(_db):
    return reports.dashboard(_db)


def render():
    require_role("staff", "admin")
    db = get_db()
    st.title("📊 Loss & recovery analytics")
    if st.button("↻ Refresh data"):
        _dashboard.clear()
    d = _dashboard(db)
    lost, found = d["lost"], d["found"]
    totals = (lost["totals"] or [{"total": 0, "closed": 0}])[0]
    rate = 100 * totals["closed"] / totals["total"] if totals["total"] else 0
    c = st.columns(4)
    c[0].metric("Lost reports", f"{totals['total']:,}")
    c[1].metric("Recovered", f"{totals['closed']:,}")
    c[2].metric("Recovery rate", f"{rate:.1f}%")
    c[3].metric("Avg. days to recovery",
                f"{d['avgRecoveryDays']:.1f}" if d["avgRecoveryDays"] is not None else "—")

    left, right = st.columns([3, 2])
    cat = pd.DataFrame(lost["byCategory"]).rename(columns={"_id": "category"})
    if not cat.empty:
        cat["category"] = cat["category"].map(cat_label)
        left.plotly_chart(px.bar(cat, x="category", y=["count", "recovered"], barmode="group",
                                 title="Most-lost categories vs recovered",
                                 labels={"value": "reports", "variable": ""}), use_container_width=True)
    fs = pd.DataFrame(found["byStatus"]).rename(columns={"_id": "status"})
    if not fs.empty:
        right.plotly_chart(px.pie(fs, names="status", values="count", hole=0.55, title="Found items by status"),
                           use_container_width=True)

    lm = pd.DataFrame(lost["byMonth"]).rename(columns={"_id": "month", "count": "Lost"})
    fm = pd.DataFrame(found["byMonth"]).rename(columns={"_id": "month", "count": "Found"})
    if not lm.empty:
        months = lm.merge(fm, on="month", how="outer").fillna(0).sort_values("month")
        st.plotly_chart(px.line(months, x="month", y=["Lost", "Found"], markers=True, title="Monthly trend",
                                labels={"value": "reports", "variable": ""}), use_container_width=True)

    left, right = st.columns([3, 2])
    pts = pd.DataFrame(d["points"])
    if not pts.empty:
        fig = px.density_map(pts, lat="lat", lon="lon", radius=9, zoom=10.2, center={"lat": 24.89, "lon": 67.06},
                             map_style="carto-positron", height=480, title="🔥 Loss heatmap")
        fig.update_layout(margin=dict(l=0, r=0, t=40, b=0))
        left.plotly_chart(fig, use_container_width=True)
    hs = pd.DataFrame(lost["hotspots"]).rename(columns={"_id": "location"})
    if not hs.empty:
        right.plotly_chart(px.bar(hs.sort_values("count"), x="count", y="location", orientation="h",
                                  title="Top 15 loss hotspots", height=480), use_container_width=True)

    left, mid, right = st.columns(3)
    hr = pd.DataFrame(lost["byHour"]).rename(columns={"_id": "hour"})
    if not hr.empty:
        left.plotly_chart(px.bar(hr, x="hour", y="count", title="Losses by hour (PKT)"), use_container_width=True)
    wd = pd.DataFrame(lost["byWeekday"]).rename(columns={"_id": "day"})
    if not wd.empty:
        wd["day"] = wd["day"].map(WEEKDAYS)
        mid.plotly_chart(px.bar(wd, x="day", y="count", title="Losses by weekday"), use_container_width=True)
    rc = pd.DataFrame(d["recoveryByCategory"]).rename(columns={"_id": "category"})
    if not rc.empty:
        rc["category"] = rc["category"].map(cat_label)
        right.plotly_chart(px.bar(rc, x="category", y="avgDays", title="Avg. days to recovery"),
                           use_container_width=True)

    st.subheader("📍 Zone analysis ($geoWithin + $near)")
    c1, c2 = st.columns([3, 1])
    with c1:
        place = location_picker(db, "Centre of zone", "zone_place")
    radius = c2.slider("Radius (km)", 0.2, 5.0, 0.5, 0.1)
    z = reports.zone_analysis(db, place["lon"], place["lat"], radius)
    m = st.columns(4)
    m[0].metric("Lost in zone", z["lost"])
    m[1].metric("Found in zone", z["found"])
    m[2].metric("Recovered", z["recovered"])
    m[3].metric("Zone recovery rate", f"{100 * z['recovered'] / z['lost']:.1f}%" if z["lost"] else "—")
    a, b = st.columns(2)
    if z["categories"]:
        zc = pd.DataFrame(z["categories"]).rename(columns={"_id": "category"})
        zc["category"] = zc["category"].map(cat_label)
        a.plotly_chart(px.bar(zc, x="category", y="count", title="What gets lost here"), use_container_width=True)
    b.markdown("**Nearest lost reports**")
    b.dataframe(pd.DataFrame([{"Title": n["title"], "Where": n.get("locationName", ""),
                               "When": fmt_dt(n["lostDate"], False), "Status": n["status"]}
                              for n in z["nearest"]]), use_container_width=True, hide_index=True)