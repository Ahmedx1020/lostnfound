"""FindIt: Smart Lost & Found (Streamlit entry point)."""
import streamlit as st

st.set_page_config(page_title="FindIt · Smart Lost & Found", page_icon="🔎", layout="wide")

from findit import auth  # noqa: E402
from findit.db import get_db, setup_database  # noqa: E402
from findit.ui import current_user, inject_css, show_flash  # noqa: E402
from findit.views import admin, analytics, browse, claims_desk, home, lab, my_reports, report  # noqa: E402


@st.cache_resource(show_spinner="Connecting to MongoDB…")
def init_db():
    setup_database(get_db())
    return True


def sidebar_auth(db):
    user = current_user()
    with st.sidebar:
        if user:
            st.success(f"Signed in as **{user['name']}**  \nRole: `{user['role']}`")
            if st.button("Log out", use_container_width=True):
                st.session_state.clear()
                st.rerun()
            return
        login_tab, register_tab = st.tabs(["Log in", "Register"])
        with login_tab:
            with st.form("login_form"):
                email = st.text_input("E-mail")
                password = st.text_input("Password", type="password")
                if st.form_submit_button("Log in", use_container_width=True, type="primary"):
                    found = auth.authenticate(db, email, password)
                    if found:
                        st.session_state["user"] = found
                        st.rerun()
                    st.error("Wrong e-mail or password.")
        with register_tab:
            with st.form("register_form"):
                name = st.text_input("Full name")
                email = st.text_input("E-mail")
                phone = st.text_input("Phone")
                password = st.text_input("Password (min 6)", type="password")
                if st.form_submit_button("Create account", use_container_width=True):
                    try:
                        st.session_state["user"] = auth.register_user(db, name, email, phone, password)
                    except ValueError as exc:
                        st.error(str(exc))
                    else:
                        st.rerun()
        with st.expander("🔑 Demo accounts"):
            st.code("admin@findit.pk    Admin@123\nstaff@findit.pk    Staff@123\nstudent@findit.pk  Student@123")


try:
    init_db()
except Exception as exc:  # noqa: BLE001
    st.error(f"Could not connect to MongoDB: {exc}")
    st.stop()

db = get_db()
inject_css()
sidebar_auth(db)
user = current_user()

pages = {"Explore": [
    st.Page(home.render, title="Home", icon="🏠", default=True),
    st.Page(browse.render, title="Browse found items", icon="🔎", url_path="browse"),
]}
if user:
    pages["My FindIt"] = [
        st.Page(report.render_lost, title="Report lost item", icon="📝", url_path="report-lost"),
        st.Page(report.render_found, title="Report found item", icon="📦", url_path="report-found"),
        st.Page(my_reports.render, title="My reports & matches", icon="🤝", url_path="my-reports"),
    ]
    if user["role"] in ("staff", "admin"):
        pages["Help desk"] = [
            st.Page(claims_desk.render, title="Claims desk", icon="🛡️", url_path="claims"),
            st.Page(analytics.render, title="Analytics", icon="📊", url_path="analytics"),
        ]
    if user["role"] == "admin":
        pages["Admin"] = [
            st.Page(lab.render, title="Database lab", icon="🧪", url_path="lab"),
            st.Page(admin.render, title="Administration", icon="⚙️", url_path="admin"),
        ]

pg = st.navigation(pages)
show_flash()
pg.run()