import streamlit as st

# ── Multi-page navigation ─────────────────────────────────────────────────
brazil_page = st.Page("pages/brazil_managers.py", title="Brazil Asset Managers", icon="🇧🇷", default=True)
bdc_page = st.Page("pages/2_BDC_Industry_Monitor.py", title="BDC Industry Monitor", icon="🏦")

pg = st.navigation([brazil_page, bdc_page])
st.set_page_config(
    page_title="Funds Dashboard",
    page_icon="📊",
    layout="wide",
)
pg.run()
