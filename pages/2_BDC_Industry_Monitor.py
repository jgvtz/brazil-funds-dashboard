"""
BDC Industry Monitor
====================
Comprehensive monitoring dashboard for the Business Development Company industry.
Covers traded and non-traded BDCs with focus on:
- Industry stress indicators (PIK rise, non-accruals, NAV erosion)
- Redemption pressure (non-traded BDCs)
- Underwriting quality signals
- Software/tech sector concentration risk
- Leverage and fixed-coupon debt refinancing exposure
- Fund details, balance sheets, dividends
"""

import streamlit as st
import pandas as pd
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bdc_data import (
    get_all_bdcs, get_traded_bdcs, get_non_traded_bdcs,
    get_nav_history, get_pik_trend, get_industry_summary,
)

st.set_page_config(
    page_title="BDC Industry Monitor",
    page_icon="🏦",
    layout="wide",
)

# ═══════════════════════════════════════════════════════════════════════════════
# STYLING
# ═══════════════════════════════════════════════════════════════════════════════

TABLE_CSS = """
<style>
.bdc-wrap { overflow-x: auto; margin-bottom: 1.5rem; }
.bdc-wrap table {
    width: 100%;
    border-collapse: collapse;
    font-family: 'SF Mono', 'Fira Code', 'Consolas', monospace;
    font-size: 0.78rem;
    table-layout: auto;
    background: #fff;
    color: #000;
}
.bdc-wrap th, .bdc-wrap td {
    padding: 5px 8px;
    text-align: right;
    border: 1px solid #ccc;
    white-space: nowrap;
}
.bdc-wrap th:first-child, .bdc-wrap td:first-child {
    text-align: left;
    font-weight: 600;
    position: sticky;
    left: 0;
    background: inherit;
    z-index: 1;
}
.bdc-wrap thead th {
    background: #1a1a2e;
    color: #fff;
    font-weight: 700;
    border-bottom: 2px solid #000;
}
.bdc-wrap tbody tr:nth-child(even) { background: #f8f8f8; }
.bdc-wrap tbody tr:hover { background: #e8f0fe; }
.bdc-wrap .alert-high { color: #d32f2f; font-weight: 700; }
.bdc-wrap .alert-medium { color: #e65100; font-weight: 600; }
.bdc-wrap .alert-low { color: #2e7d32; }
.bdc-wrap .total-row td {
    background: #e0e0e0 !important;
    font-weight: 700;
    border-top: 2px solid #999;
}
.bdc-wrap .separator-row td {
    background: #333 !important;
    color: #fff !important;
    font-weight: 700;
    text-align: left !important;
    padding: 6px 10px;
}
.metric-card {
    background: #f5f5f5;
    border-radius: 8px;
    padding: 12px 16px;
    text-align: center;
    border-left: 4px solid #1a1a2e;
}
.metric-card .value { font-size: 1.6rem; font-weight: 700; color: #1a1a2e; }
.metric-card .label { font-size: 0.8rem; color: #666; margin-top: 2px; }
.metric-card.alert { border-left-color: #d32f2f; }
.metric-card.alert .value { color: #d32f2f; }
.metric-card.warn { border-left-color: #e65100; }
.metric-card.warn .value { color: #e65100; }
.section-note {
    background: #fff3e0;
    border-left: 4px solid #e65100;
    padding: 10px 14px;
    margin: 10px 0 15px 0;
    font-size: 0.85rem;
    color: #333;
}
</style>
"""


def _color_val(val, thresholds, reverse=False):
    """Return CSS class based on threshold levels."""
    if pd.isna(val):
        return ""
    low, med = thresholds
    if reverse:
        if val <= low:
            return "alert-high"
        elif val <= med:
            return "alert-medium"
        return "alert-low"
    if val >= med:
        return "alert-high"
    elif val >= low:
        return "alert-medium"
    return "alert-low"


def _fmt(val, fmt_type="num", decimals=1):
    """Format a value for display."""
    if pd.isna(val):
        return "—"
    if fmt_type == "pct":
        return f"{val:.{decimals}f}%"
    if fmt_type == "money":
        return f"${val:,.0f}"
    if fmt_type == "money_bn":
        return f"${val:.1f}B"
    if fmt_type == "ratio":
        return f"{val:.2f}x"
    if fmt_type == "int":
        return f"{val:,.0f}"
    return f"{val:,.{decimals}f}"


def _render_html_table(headers, rows, title=None):
    """Render a styled HTML table."""
    html = TABLE_CSS
    if title:
        html += f'<h4 style="margin-bottom:8px;">{title}</h4>'
    html += '<div class="bdc-wrap"><table><thead><tr>'
    for h in headers:
        html += f"<th>{h}</th>"
    html += "</tr></thead><tbody>"
    for row in rows:
        row_class = ""
        if row.get("_class"):
            row_class = f' class="{row["_class"]}"'
        html += f"<tr{row_class}>"
        for h in headers:
            cell = row.get(h, "—")
            css_class = row.get(f"_{h}_class", "")
            td_class = f' class="{css_class}"' if css_class else ""
            html += f"<td{td_class}>{cell}</td>"
        html += "</tr>"
    html += "</tbody></table></div>"
    st.markdown(html, unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════════════════════════
# LOAD DATA
# ═══════════════════════════════════════════════════════════════════════════════

all_bdcs = get_all_bdcs()
traded = get_traded_bdcs()
non_traded = get_non_traded_bdcs()
nav_hist = get_nav_history()
pik_data = get_pik_trend()
summary = get_industry_summary()


# ═══════════════════════════════════════════════════════════════════════════════
# SIDEBAR
# ═══════════════════════════════════════════════════════════════════════════════

st.sidebar.title("BDC Industry Monitor")
st.sidebar.markdown("Comprehensive monitoring of the Business Development Company industry")
st.sidebar.divider()

view_mode = st.sidebar.radio(
    "View",
    ["Full Report", "Stress & Risk Focus", "Individual BDC"],
    index=0,
)

bdc_filter = st.sidebar.multiselect(
    "Filter BDCs",
    options=sorted(all_bdcs["ticker"].tolist()),
    default=[],
    help="Leave empty to show all BDCs",
)

type_filter = st.sidebar.radio("Type Filter", ["All", "Traded", "Non-Traded"], index=0)

st.sidebar.divider()
st.sidebar.markdown("**Data Sources**")
st.sidebar.caption("SEC EDGAR 10-K/10-Q filings, investor presentations, press releases")
st.sidebar.caption("Data as of latest available quarterly reports (Q4 2024 / Q1 2025)")

# Apply filters
df = all_bdcs.copy()
if bdc_filter:
    df = df[df["ticker"].isin(bdc_filter)]
if type_filter == "Traded":
    df = df[df["type"] == "Traded"]
elif type_filter == "Non-Traded":
    df = df[df["type"] == "Non-Traded"]

df = df.sort_values("total_assets", ascending=False).reset_index(drop=True)


# ═══════════════════════════════════════════════════════════════════════════════
# HEADER & INDUSTRY OVERVIEW
# ═══════════════════════════════════════════════════════════════════════════════

st.title("BDC Industry Monitor")
st.caption("Business Development Companies — Traded & Non-Traded | Comprehensive Risk & Fundamentals Dashboard")

# Industry metrics
cols = st.columns(6)
metrics = [
    (f"{summary['total_bdcs']}", "BDCs Tracked", ""),
    (f"${summary['total_assets_bn']:.0f}B", "Total Assets", ""),
    (f"${summary['total_net_assets_bn']:.0f}B", "Total Net Assets", ""),
    (f"{summary['avg_pik_pct']:.1f}%", "Avg PIK % of Income", "warn"),
    (f"{summary['avg_non_accrual_pct']:.1f}%", "Avg Non-Accrual %", "alert" if summary['avg_non_accrual_pct'] > 3 else "warn"),
    (f"{summary['avg_software_tech_pct']:.0f}%", "Avg Software/Tech Exp.", "warn"),
]
for col, (val, label, alert_cls) in zip(cols, metrics):
    card_class = f"metric-card {alert_cls}" if alert_cls else "metric-card"
    col.markdown(
        f'<div class="{card_class}"><div class="value">{val}</div>'
        f'<div class="label">{label}</div></div>',
        unsafe_allow_html=True,
    )

st.markdown(
    '<div class="section-note">'
    "<b>Context:</b> The BDC industry faces multiple headwinds — rising PIK income signals borrower stress, "
    "non-accrual rates are ticking up (especially at BDCs with heavy software/tech exposure), "
    "non-traded BDC redemption queues remain elevated, and a wall of fixed-coupon debt faces "
    "refinancing at higher rates. This dashboard monitors these risks across the industry."
    "</div>",
    unsafe_allow_html=True,
)

st.divider()


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 1: FUND DETAILS & OVERVIEW
# ═══════════════════════════════════════════════════════════════════════════════

if view_mode in ["Full Report", "Individual BDC"]:
    st.subheader("1. BDC Universe — Fund Details")

    headers = [
        "Ticker", "Name", "Manager", "Type", "Total Assets ($M)",
        "Net Assets ($M)", "NAV/Share", "NAV YoY %",
        "# Companies", "Wtd Avg Yield %",
    ]
    rows = []
    for _, r in df.iterrows():
        row = {
            "Ticker": r["ticker"],
            "Name": r["name"],
            "Manager": r["manager"],
            "Type": r["type"],
            "Total Assets ($M)": _fmt(r["total_assets"], "int"),
            "Net Assets ($M)": _fmt(r["net_assets"], "int"),
            "NAV/Share": f"${r['nav_per_share']:.2f}" if pd.notna(r["nav_per_share"]) else "—",
            "NAV YoY %": _fmt(r["nav_change_yoy_pct"], "pct"),
            f"_NAV YoY %_class": _color_val(r["nav_change_yoy_pct"], (-2, -5)),
            "# Companies": _fmt(r["num_portfolio_companies"], "int"),
            "Wtd Avg Yield %": _fmt(r["weighted_avg_yield"], "pct"),
        }
        rows.append(row)

    # Total row
    total = {
        "Ticker": "TOTAL / AVG",
        "Name": "",
        "Manager": "",
        "Type": f"{len(df[df['type']=='Traded'])}T / {len(df[df['type']=='Non-Traded'])}NT",
        "Total Assets ($M)": _fmt(df["total_assets"].sum(), "int"),
        "Net Assets ($M)": _fmt(df["net_assets"].sum(), "int"),
        "NAV/Share": "—",
        "NAV YoY %": _fmt(df["nav_change_yoy_pct"].mean(), "pct"),
        "# Companies": _fmt(df["num_portfolio_companies"].sum(), "int"),
        "Wtd Avg Yield %": _fmt(df["weighted_avg_yield"].mean(), "pct"),
        "_class": "total-row",
    }
    rows.append(total)
    _render_html_table(headers, rows)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 2: ASSETS & LIABILITIES — BALANCE SHEET
# ═══════════════════════════════════════════════════════════════════════════════

if view_mode in ["Full Report"]:
    st.subheader("2. Balance Sheet — Assets & Liabilities")

    headers = [
        "Ticker", "Investments FV ($M)", "Total Assets ($M)", "Total Debt ($M)",
        "Net Assets ($M)", "D/E Ratio", "Asset Coverage %",
        "Regulatory Limit", "Headroom to Limit",
    ]
    rows = []
    for _, r in df.iterrows():
        headroom = r["regulatory_leverage_limit"] - r["debt_to_equity"]
        row = {
            "Ticker": r["ticker"],
            "Investments FV ($M)": _fmt(r["total_investments_fv"], "int"),
            "Total Assets ($M)": _fmt(r["total_assets"], "int"),
            "Total Debt ($M)": _fmt(r["total_debt"], "int"),
            "Net Assets ($M)": _fmt(r["net_assets"], "int"),
            "D/E Ratio": _fmt(r["debt_to_equity"], "ratio"),
            f"_D/E Ratio_class": _color_val(r["debt_to_equity"], (1.15, 1.30)),
            "Asset Coverage %": _fmt(r["asset_coverage_ratio"], "int") + "%",
            f"_Asset Coverage %_class": _color_val(r["asset_coverage_ratio"], (190, 180), reverse=True),
            "Regulatory Limit": _fmt(r["regulatory_leverage_limit"], "ratio"),
            "Headroom to Limit": _fmt(headroom, "ratio"),
            f"_Headroom to Limit_class": _color_val(headroom, (0.7, 0.5), reverse=True),
        }
        rows.append(row)

    total = {
        "Ticker": "TOTAL / AVG",
        "Investments FV ($M)": _fmt(df["total_investments_fv"].sum(), "int"),
        "Total Assets ($M)": _fmt(df["total_assets"].sum(), "int"),
        "Total Debt ($M)": _fmt(df["total_debt"].sum(), "int"),
        "Net Assets ($M)": _fmt(df["net_assets"].sum(), "int"),
        "D/E Ratio": _fmt(df["debt_to_equity"].mean(), "ratio"),
        "Asset Coverage %": _fmt(df["asset_coverage_ratio"].mean(), "int") + "%",
        "Regulatory Limit": "2.00x",
        "Headroom to Limit": _fmt(2.0 - df["debt_to_equity"].mean(), "ratio"),
        "_class": "total-row",
    }
    rows.append(total)
    _render_html_table(headers, rows)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 3: PORTFOLIO COMPOSITION
# ═══════════════════════════════════════════════════════════════════════════════

if view_mode in ["Full Report"]:
    st.subheader("3. Portfolio Composition — Seniority & Rate Mix")

    headers = [
        "Ticker", "1st Lien %", "2nd Lien %", "Sub Debt %", "Equity %",
        "Other %", "Floating Rate %", "Fixed Rate %",
    ]
    rows = []
    for _, r in df.iterrows():
        row = {
            "Ticker": r["ticker"],
            "1st Lien %": _fmt(r["first_lien_pct"], "pct", 0),
            "2nd Lien %": _fmt(r["second_lien_pct"], "pct", 0),
            f"_2nd Lien %_class": _color_val(r["second_lien_pct"], (10, 15)),
            "Sub Debt %": _fmt(r["subordinated_pct"], "pct", 0),
            f"_Sub Debt %_class": _color_val(r["subordinated_pct"], (5, 10)),
            "Equity %": _fmt(r["equity_pct"], "pct", 0),
            f"_Equity %_class": _color_val(r["equity_pct"], (8, 15)),
            "Other %": _fmt(r["other_pct"], "pct", 0),
            "Floating Rate %": _fmt(r["floating_rate_investments_pct"], "pct", 0),
            "Fixed Rate %": _fmt(r["fixed_rate_investments_pct"], "pct", 0),
        }
        rows.append(row)

    total = {
        "Ticker": "AVERAGE",
        "1st Lien %": _fmt(df["first_lien_pct"].mean(), "pct", 0),
        "2nd Lien %": _fmt(df["second_lien_pct"].mean(), "pct", 0),
        "Sub Debt %": _fmt(df["subordinated_pct"].mean(), "pct", 0),
        "Equity %": _fmt(df["equity_pct"].mean(), "pct", 0),
        "Other %": _fmt(df["other_pct"].mean(), "pct", 0),
        "Floating Rate %": _fmt(df["floating_rate_investments_pct"].mean(), "pct", 0),
        "Fixed Rate %": _fmt(df["fixed_rate_investments_pct"].mean(), "pct", 0),
        "_class": "total-row",
    }
    rows.append(total)
    _render_html_table(headers, rows)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 4: INCOME & DIVIDENDS
# ═══════════════════════════════════════════════════════════════════════════════

if view_mode in ["Full Report"]:
    st.subheader("4. Income & Dividends")

    headers = [
        "Ticker", "Total Inv. Income ($M)", "NII ($M)",
        "NII/Share", "Div/Share (Q)", "Special Div",
        "NII Coverage", "Realized G/L ($M)",
    ]
    rows = []
    for _, r in df.iterrows():
        nii_coverage = None
        if pd.notna(r["nii_per_share"]) and pd.notna(r["dividend_per_share_quarterly"]) and r["dividend_per_share_quarterly"] > 0:
            nii_coverage = r["nii_per_share"] / r["dividend_per_share_quarterly"]

        row = {
            "Ticker": r["ticker"],
            "Total Inv. Income ($M)": _fmt(r["total_investment_income"], "int"),
            "NII ($M)": _fmt(r["net_investment_income"], "int"),
            "NII/Share": f"${r['nii_per_share']:.2f}" if pd.notna(r["nii_per_share"]) else "N/A",
            "Div/Share (Q)": f"${r['dividend_per_share_quarterly']:.2f}" if pd.notna(r["dividend_per_share_quarterly"]) else "N/A",
            "Special Div": f"${r['special_dividend']:.2f}" if pd.notna(r["special_dividend"]) and r["special_dividend"] > 0 else "—",
            "NII Coverage": f"{nii_coverage:.2f}x" if nii_coverage else "N/A",
            f"_NII Coverage_class": _color_val(nii_coverage, (1.05, 0.95), reverse=True) if nii_coverage else "",
            "Realized G/L ($M)": _fmt(r["realized_gains_losses"], "int"),
            f"_Realized G/L ($M)_class": "alert-high" if pd.notna(r["realized_gains_losses"]) and r["realized_gains_losses"] < -50 else (
                "alert-medium" if pd.notna(r["realized_gains_losses"]) and r["realized_gains_losses"] < 0 else "alert-low"
            ),
        }
        rows.append(row)

    total = {
        "Ticker": "TOTAL / AVG",
        "Total Inv. Income ($M)": _fmt(df["total_investment_income"].sum(), "int"),
        "NII ($M)": _fmt(df["net_investment_income"].sum(), "int"),
        "NII/Share": "—",
        "Div/Share (Q)": "—",
        "Special Div": "—",
        "NII Coverage": "—",
        "Realized G/L ($M)": _fmt(df["realized_gains_losses"].sum(), "int"),
        "_class": "total-row",
    }
    rows.append(total)
    _render_html_table(headers, rows)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 5: STRESS INDICATORS — PIK, NON-ACCRUALS, NAV EROSION
# ═══════════════════════════════════════════════════════════════════════════════

st.divider()
st.subheader("5. Stress Indicators — PIK Income, Non-Accruals & NAV Erosion")

st.markdown(
    '<div class="section-note">'
    "<b>Why this matters:</b> Rising PIK (Payment-in-Kind) income means borrowers are paying interest with "
    "more debt instead of cash — a classic sign of distress. Non-accrual rates above 3% signal material "
    "credit deterioration. Sustained NAV declines suggest unrealized losses are building. The combination "
    "of all three is the hallmark of a stressed BDC portfolio."
    "</div>",
    unsafe_allow_html=True,
)

# Stress summary metrics
stress_cols = st.columns(4)
high_pik = len(df[df["pik_pct_of_income"] > 15])
high_nonaccrual = len(df[df["non_accrual_pct"] > 3])
nav_declining = len(df[df["nav_change_yoy_pct"] < -3])
stress_metrics = [
    (f"{high_pik} / {len(df)}", "BDCs w/ PIK > 15%", "alert" if high_pik > len(df) * 0.3 else "warn"),
    (f"{high_nonaccrual} / {len(df)}", "BDCs w/ Non-Accrual > 3%", "alert" if high_nonaccrual > len(df) * 0.3 else "warn"),
    (f"{nav_declining} / {len(df)}", "BDCs w/ NAV Down >3% YoY", "alert" if nav_declining > len(df) * 0.3 else "warn"),
    (f"${df['non_accrual_fv'].sum()/1000:.1f}B", "Total Non-Accrual FV", "alert"),
]
for col, (val, label, cls) in zip(stress_cols, stress_metrics):
    col.markdown(
        f'<div class="metric-card {cls}"><div class="value">{val}</div>'
        f'<div class="label">{label}</div></div>',
        unsafe_allow_html=True,
    )

st.markdown("")

# Stress table
headers = [
    "Ticker", "Type", "PIK Income ($M)", "PIK % of Income",
    "Non-Accrual FV ($M)", "Non-Accrual %",
    "NAV/Share", "NAV YoY %", "Stress Score",
]
rows = []
for _, r in df.iterrows():
    # Composite stress score: weighted sum of normalized indicators
    pik_score = min(r["pik_pct_of_income"] / 30 * 10, 10)  # 30% = max score
    na_score = min(r["non_accrual_pct"] / 8 * 10, 10)       # 8% = max score
    nav_score = min(abs(min(r["nav_change_yoy_pct"], 0)) / 10 * 10, 10)  # -10% = max score
    stress_score = (pik_score * 0.35 + na_score * 0.40 + nav_score * 0.25)

    row = {
        "Ticker": r["ticker"],
        "Type": r["type"],
        "PIK Income ($M)": _fmt(r["pik_income"], "int"),
        "PIK % of Income": _fmt(r["pik_pct_of_income"], "pct"),
        f"_PIK % of Income_class": _color_val(r["pik_pct_of_income"], (10, 20)),
        "Non-Accrual FV ($M)": _fmt(r["non_accrual_fv"], "int"),
        "Non-Accrual %": _fmt(r["non_accrual_pct"], "pct"),
        f"_Non-Accrual %_class": _color_val(r["non_accrual_pct"], (2, 4)),
        "NAV/Share": f"${r['nav_per_share']:.2f}",
        "NAV YoY %": _fmt(r["nav_change_yoy_pct"], "pct"),
        f"_NAV YoY %_class": _color_val(r["nav_change_yoy_pct"], (-2, -5)),
        "Stress Score": f"{stress_score:.1f} / 10",
        f"_Stress Score_class": _color_val(stress_score, (3.5, 6)),
    }
    rows.append(row)

# Sort by stress score descending for visibility
rows.sort(key=lambda x: float(x["Stress Score"].split("/")[0]), reverse=True)

total = {
    "Ticker": "TOTAL / AVG",
    "Type": "",
    "PIK Income ($M)": _fmt(df["pik_income"].sum(), "int"),
    "PIK % of Income": _fmt(df["pik_pct_of_income"].mean(), "pct"),
    "Non-Accrual FV ($M)": _fmt(df["non_accrual_fv"].sum(), "int"),
    "Non-Accrual %": _fmt(df["non_accrual_pct"].mean(), "pct"),
    "NAV/Share": "—",
    "NAV YoY %": _fmt(df["nav_change_yoy_pct"].mean(), "pct"),
    "Stress Score": "—",
    "_class": "total-row",
}
rows.append(total)
_render_html_table(headers, rows)


# ── PIK Trend Table ────────────────────────────────────────────────────────
if not pik_data.empty:
    st.markdown("**PIK Income as % of Total Investment Income — Quarterly Trend**")
    pik_pivot = pik_data.pivot(index="ticker", columns="period", values="pik_pct_of_income")
    pik_pivot = pik_pivot.sort_index()

    # Calculate change
    if pik_pivot.shape[1] >= 2:
        first_col = pik_pivot.columns[0]
        last_col = pik_pivot.columns[-1]
        pik_pivot["Change (bps)"] = ((pik_pivot[last_col] - pik_pivot[first_col]) * 100).round(0)

    headers_pik = ["Ticker"] + pik_pivot.columns.tolist()
    rows_pik = []
    for ticker in pik_pivot.index:
        row = {"Ticker": ticker}
        for col in pik_pivot.columns:
            val = pik_pivot.loc[ticker, col]
            if col == "Change (bps)":
                row[col] = f"+{val:.0f}" if val > 0 else f"{val:.0f}"
                row[f"_{col}_class"] = "alert-high" if val > 300 else ("alert-medium" if val > 150 else "")
            else:
                row[col] = _fmt(val, "pct") if pd.notna(val) else "—"
                row[f"_{col}_class"] = _color_val(val, (10, 20)) if pd.notna(val) else ""
        rows_pik.append(row)
    _render_html_table(headers_pik, rows_pik)


# ── NAV Trend Table ────────────────────────────────────────────────────────
if not nav_hist.empty:
    st.markdown("**NAV per Share — Quarterly Trend**")
    nav_pivot = nav_hist.pivot(index="ticker", columns="period", values="nav_per_share")
    nav_pivot = nav_pivot.sort_index()

    if nav_pivot.shape[1] >= 2:
        first_col = nav_pivot.columns[0]
        last_col = nav_pivot.columns[-1]
        nav_pivot["Total Change %"] = (
            (nav_pivot[last_col] / nav_pivot[first_col] - 1) * 100
        ).round(1)

    headers_nav = ["Ticker"] + nav_pivot.columns.tolist()
    rows_nav = []
    for ticker in nav_pivot.index:
        row = {"Ticker": ticker}
        for col in nav_pivot.columns:
            val = nav_pivot.loc[ticker, col]
            if col == "Total Change %":
                row[col] = _fmt(val, "pct")
                row[f"_{col}_class"] = _color_val(val, (-2, -5))
            else:
                row[col] = f"${val:.2f}" if pd.notna(val) else "—"
        rows_nav.append(row)
    _render_html_table(headers_nav, rows_nav)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 6: SOFTWARE / TECH EXPOSURE — UNDERWRITING RISK
# ═══════════════════════════════════════════════════════════════════════════════

st.divider()
st.subheader("6. Sector Exposure — Software/Tech Concentration Risk")

st.markdown(
    '<div class="section-note">'
    "<b>Why this matters:</b> Many BDCs loaded up on software/SaaS lending during 2020-2022 at aggressive "
    "valuations. These borrowers often had high revenue multiples but weak cash flows. As growth slows and "
    "rates stay high, software portfolios face rising defaults. BDCs with >25% software/tech exposure carry "
    "elevated concentration risk. Combined with PIK usage, this signals potential underwriting issues."
    "</div>",
    unsafe_allow_html=True,
)

headers = [
    "Ticker", "Software/Tech %", "Healthcare %", "Business Svcs %",
    "Industrials %", "Consumer %", "Financial Svcs %", "Other %",
]
rows = []
for _, r in df.sort_values("software_tech_pct", ascending=False).iterrows():
    row = {
        "Ticker": r["ticker"],
        "Software/Tech %": _fmt(r["software_tech_pct"], "pct", 0),
        f"_Software/Tech %_class": _color_val(r["software_tech_pct"], (25, 32)),
        "Healthcare %": _fmt(r["healthcare_pct"], "pct", 0),
        "Business Svcs %": _fmt(r["business_services_pct"], "pct", 0),
        "Industrials %": _fmt(r["industrials_pct"], "pct", 0),
        "Consumer %": _fmt(r["consumer_pct"], "pct", 0),
        "Financial Svcs %": _fmt(r["financial_services_pct"], "pct", 0),
        "Other %": _fmt(r["other_sectors_pct"], "pct", 0),
    }
    rows.append(row)

total = {
    "Ticker": "AVERAGE",
    "Software/Tech %": _fmt(df["software_tech_pct"].mean(), "pct", 0),
    "Healthcare %": _fmt(df["healthcare_pct"].mean(), "pct", 0),
    "Business Svcs %": _fmt(df["business_services_pct"].mean(), "pct", 0),
    "Industrials %": _fmt(df["industrials_pct"].mean(), "pct", 0),
    "Consumer %": _fmt(df["consumer_pct"].mean(), "pct", 0),
    "Financial Svcs %": _fmt(df["financial_services_pct"].mean(), "pct", 0),
    "Other %": _fmt(df["other_sectors_pct"].mean(), "pct", 0),
    "_class": "total-row",
}
rows.append(total)
_render_html_table(headers, rows)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 7: LEVERAGE & FIXED-COUPON DEBT REFINANCING RISK
# ═══════════════════════════════════════════════════════════════════════════════

st.divider()
st.subheader("7. Leverage & Fixed-Coupon Debt Refinancing Exposure")

st.markdown(
    '<div class="section-note">'
    "<b>Why this matters:</b> BDCs that issued fixed-rate bonds and notes at 2020-2022 low rates now face "
    "refinancing at materially higher costs. A BDC with 60-70% fixed-rate debt maturing in 2025-2027 could "
    "see its cost of capital jump 150-250bps, compressing NII and threatening dividend coverage. "
    "Combined with leverage near regulatory limits, this creates a potential squeeze."
    "</div>",
    unsafe_allow_html=True,
)

# Refinancing risk metrics
refi_cols = st.columns(4)
total_debt_2025_26 = (df["debt_maturity_2025"].sum() + df["debt_maturity_2026"].sum()) / 1000
avg_fixed = df["fixed_rate_debt_pct"].mean()
high_leverage = len(df[df["debt_to_equity"] > 1.20])
refi_metrics = [
    (f"${total_debt_2025_26:.1f}B", "Debt Maturing 2025-2026", "alert"),
    (f"{avg_fixed:.0f}%", "Avg Fixed-Rate Debt", "warn"),
    (f"{high_leverage} / {len(df)}", "BDCs w/ D/E > 1.20x", "warn"),
    (f"{df['weighted_avg_cost_of_debt'].mean():.1f}%", "Avg Cost of Debt", ""),
]
for col, (val, label, cls) in zip(refi_cols, refi_metrics):
    card_class = f"metric-card {cls}" if cls else "metric-card"
    col.markdown(
        f'<div class="{card_class}"><div class="value">{val}</div>'
        f'<div class="label">{label}</div></div>',
        unsafe_allow_html=True,
    )

st.markdown("")

# Leverage & debt table
headers = [
    "Ticker", "D/E Ratio", "Fixed Debt %", "Floating Debt %",
    "Cost of Debt %", "Avg Maturity (Yrs)",
    "2025 ($M)", "2026 ($M)", "2027 ($M)", "2028 ($M)", "2029+ ($M)",
    "Refi Risk",
]
rows = []
for _, r in df.iterrows():
    near_term = r["debt_maturity_2025"] + r["debt_maturity_2026"]
    near_term_pct = near_term / r["total_debt"] * 100 if r["total_debt"] > 0 else 0
    # Refinancing risk composite: high fixed %, short maturity, high near-term maturities
    refi_score = (r["fixed_rate_debt_pct"] / 100 * 3 +
                  (5 - r["avg_debt_maturity_years"]) / 5 * 3 +
                  near_term_pct / 50 * 4)
    refi_label = "HIGH" if refi_score > 6 else ("MEDIUM" if refi_score > 4 else "LOW")

    row = {
        "Ticker": r["ticker"],
        "D/E Ratio": _fmt(r["debt_to_equity"], "ratio"),
        f"_D/E Ratio_class": _color_val(r["debt_to_equity"], (1.15, 1.30)),
        "Fixed Debt %": _fmt(r["fixed_rate_debt_pct"], "pct", 0),
        f"_Fixed Debt %_class": _color_val(r["fixed_rate_debt_pct"], (55, 65)),
        "Floating Debt %": _fmt(r["floating_rate_debt_pct"], "pct", 0),
        "Cost of Debt %": _fmt(r["weighted_avg_cost_of_debt"], "pct"),
        "Avg Maturity (Yrs)": f"{r['avg_debt_maturity_years']:.1f}",
        f"_Avg Maturity (Yrs)_class": _color_val(r["avg_debt_maturity_years"], (3.5, 3.0), reverse=True),
        "2025 ($M)": _fmt(r["debt_maturity_2025"], "int"),
        "2026 ($M)": _fmt(r["debt_maturity_2026"], "int"),
        "2027 ($M)": _fmt(r["debt_maturity_2027"], "int"),
        "2028 ($M)": _fmt(r["debt_maturity_2028"], "int"),
        "2029+ ($M)": _fmt(r["debt_maturity_2029_plus"], "int"),
        "Refi Risk": refi_label,
        f"_Refi Risk_class": "alert-high" if refi_label == "HIGH" else ("alert-medium" if refi_label == "MEDIUM" else "alert-low"),
    }
    rows.append(row)

total = {
    "Ticker": "TOTAL / AVG",
    "D/E Ratio": _fmt(df["debt_to_equity"].mean(), "ratio"),
    "Fixed Debt %": _fmt(df["fixed_rate_debt_pct"].mean(), "pct", 0),
    "Floating Debt %": _fmt(df["floating_rate_debt_pct"].mean(), "pct", 0),
    "Cost of Debt %": _fmt(df["weighted_avg_cost_of_debt"].mean(), "pct"),
    "Avg Maturity (Yrs)": f"{df['avg_debt_maturity_years'].mean():.1f}",
    "2025 ($M)": _fmt(df["debt_maturity_2025"].sum(), "int"),
    "2026 ($M)": _fmt(df["debt_maturity_2026"].sum(), "int"),
    "2027 ($M)": _fmt(df["debt_maturity_2027"].sum(), "int"),
    "2028 ($M)": _fmt(df["debt_maturity_2028"].sum(), "int"),
    "2029+ ($M)": _fmt(df["debt_maturity_2029_plus"].sum(), "int"),
    "Refi Risk": "—",
    "_class": "total-row",
}
rows.append(total)
_render_html_table(headers, rows)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 8: NON-TRADED BDC REDEMPTIONS
# ═══════════════════════════════════════════════════════════════════════════════

st.divider()
st.subheader("8. Non-Traded BDC — Redemption Pressure & Liquidity")

non_traded_df = df[df["type"] == "Non-Traded"].copy()

if non_traded_df.empty:
    st.info("No non-traded BDCs in current filter. Adjust the Type Filter in the sidebar.")
else:
    st.markdown(
        '<div class="section-note">'
        "<b>Why this matters:</b> Non-traded BDCs face structural liquidity mismatches — they invest in "
        "illiquid private credit but offer periodic redemptions (typically quarterly with 5% gates). "
        "When redemption requests exceed gates, queues build up, creating a confidence crisis. "
        "The gap between requests and fulfillment is a key stress indicator. "
        "Net flows (subscriptions minus redemptions) turning negative signals trouble."
        "</div>",
        unsafe_allow_html=True,
    )

    # Redemption summary metrics
    red_cols = st.columns(4)
    total_queue = non_traded_df["redemption_queue_total"].sum()
    avg_fulfillment = non_traded_df["redemption_fulfillment_pct"].mean()
    net_negative = len(non_traded_df[non_traded_df["net_flows_q4"] < 0])
    red_metrics = [
        (f"${total_queue/1000:.1f}B", "Total Redemption Queue", "alert"),
        (f"{avg_fulfillment:.0f}%", "Avg Fulfillment Rate", "warn"),
        (f"{net_negative} / {len(non_traded_df)}", "Negative Net Flows (Q4)", "alert" if net_negative > len(non_traded_df) * 0.5 else "warn"),
        (f"5%", "Standard Quarterly Gate", ""),
    ]
    for col, (val, label, cls) in zip(red_cols, red_metrics):
        card_class = f"metric-card {cls}" if cls else "metric-card"
        col.markdown(
            f'<div class="{card_class}"><div class="value">{val}</div>'
            f'<div class="label">{label}</div></div>',
            unsafe_allow_html=True,
        )

    st.markdown("")

    headers = [
        "Ticker", "Name", "Net Assets ($M)",
        "Redemption Requests Q4 ($M)", "Fulfilled Q4 ($M)", "Fulfillment %",
        "Queue Total ($M)", "Gate %",
        "Subscriptions Q4 ($M)", "Net Flows Q4 ($M)",
    ]
    rows = []
    for _, r in non_traded_df.iterrows():
        row = {
            "Ticker": r["ticker"],
            "Name": r["name"],
            "Net Assets ($M)": _fmt(r["net_assets"], "int"),
            "Redemption Requests Q4 ($M)": _fmt(r["redemption_requests_q4"], "int"),
            "Fulfilled Q4 ($M)": _fmt(r["redemptions_fulfilled_q4"], "int"),
            "Fulfillment %": _fmt(r["redemption_fulfillment_pct"], "pct"),
            f"_Fulfillment %_class": _color_val(r["redemption_fulfillment_pct"], (60, 40), reverse=True),
            "Queue Total ($M)": _fmt(r["redemption_queue_total"], "int"),
            f"_Queue Total ($M)_class": _color_val(r["redemption_queue_total"], (500, 1500)),
            "Gate %": _fmt(r["quarterly_repurchase_limit_pct"], "pct"),
            "Subscriptions Q4 ($M)": _fmt(r["subscription_inflows_q4"], "int"),
            "Net Flows Q4 ($M)": _fmt(r["net_flows_q4"], "int"),
            f"_Net Flows Q4 ($M)_class": "alert-high" if r["net_flows_q4"] < -500 else (
                "alert-medium" if r["net_flows_q4"] < 0 else "alert-low"
            ),
        }
        rows.append(row)

    total = {
        "Ticker": "TOTAL",
        "Name": "",
        "Net Assets ($M)": _fmt(non_traded_df["net_assets"].sum(), "int"),
        "Redemption Requests Q4 ($M)": _fmt(non_traded_df["redemption_requests_q4"].sum(), "int"),
        "Fulfilled Q4 ($M)": _fmt(non_traded_df["redemptions_fulfilled_q4"].sum(), "int"),
        "Fulfillment %": _fmt(non_traded_df["redemption_fulfillment_pct"].mean(), "pct"),
        "Queue Total ($M)": _fmt(non_traded_df["redemption_queue_total"].sum(), "int"),
        "Gate %": "5.0%",
        "Subscriptions Q4 ($M)": _fmt(non_traded_df["subscription_inflows_q4"].sum(), "int"),
        "Net Flows Q4 ($M)": _fmt(non_traded_df["net_flows_q4"].sum(), "int"),
        "_class": "total-row",
    }
    rows.append(total)
    _render_html_table(headers, rows)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 9: COMPREHENSIVE RISK HEATMAP
# ═══════════════════════════════════════════════════════════════════════════════

st.divider()
st.subheader("9. Comprehensive Risk Heatmap")

st.markdown(
    '<div class="section-note">'
    "<b>Combined view:</b> This table ranks each BDC across multiple risk dimensions. "
    "Green = low risk, orange = moderate, red = elevated. "
    "The composite score weights: Credit Quality (30%), Leverage (20%), Refinancing (15%), "
    "PIK/Income Quality (20%), Concentration (15%)."
    "</div>",
    unsafe_allow_html=True,
)

headers = [
    "Ticker", "Type", "Non-Accrual %", "PIK %", "NAV Chg %",
    "D/E", "Software %", "Fixed Debt %", "Avg Mat (Yrs)",
    "Composite Risk",
]
rows = []
for _, r in df.iterrows():
    # Composite risk score (0-10 scale, higher = more risk)
    credit_score = (
        min(r["non_accrual_pct"] / 8, 1) * 5 +
        min(abs(min(r["nav_change_yoy_pct"], 0)) / 10, 1) * 5
    )
    leverage_score = min(r["debt_to_equity"] / 1.5, 1) * 10
    refi_score = (
        min(r["fixed_rate_debt_pct"] / 80, 1) * 5 +
        min((5 - r["avg_debt_maturity_years"]) / 3, 1) * 5
    )
    pik_score = min(r["pik_pct_of_income"] / 30, 1) * 10
    concentration_score = min(r["software_tech_pct"] / 40, 1) * 10

    composite = (
        credit_score * 0.30 +
        leverage_score * 0.20 +
        refi_score * 0.15 +
        pik_score * 0.20 +
        concentration_score * 0.15
    )

    risk_label = f"{composite:.1f} / 10"

    row = {
        "Ticker": r["ticker"],
        "Type": r["type"][:1],
        "Non-Accrual %": _fmt(r["non_accrual_pct"], "pct"),
        f"_Non-Accrual %_class": _color_val(r["non_accrual_pct"], (2, 4)),
        "PIK %": _fmt(r["pik_pct_of_income"], "pct"),
        f"_PIK %_class": _color_val(r["pik_pct_of_income"], (10, 20)),
        "NAV Chg %": _fmt(r["nav_change_yoy_pct"], "pct"),
        f"_NAV Chg %_class": _color_val(r["nav_change_yoy_pct"], (-2, -5)),
        "D/E": _fmt(r["debt_to_equity"], "ratio"),
        f"_D/E_class": _color_val(r["debt_to_equity"], (1.15, 1.30)),
        "Software %": _fmt(r["software_tech_pct"], "pct", 0),
        f"_Software %_class": _color_val(r["software_tech_pct"], (25, 32)),
        "Fixed Debt %": _fmt(r["fixed_rate_debt_pct"], "pct", 0),
        f"_Fixed Debt %_class": _color_val(r["fixed_rate_debt_pct"], (55, 65)),
        "Avg Mat (Yrs)": f"{r['avg_debt_maturity_years']:.1f}",
        f"_Avg Mat (Yrs)_class": _color_val(r["avg_debt_maturity_years"], (3.5, 3.0), reverse=True),
        "Composite Risk": risk_label,
        f"_Composite Risk_class": _color_val(composite, (3.5, 5.5)),
        "_sort_key": composite,
    }
    rows.append(row)

rows.sort(key=lambda x: x.get("_sort_key", 0), reverse=True)
_render_html_table(headers, rows)


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 10: INDIVIDUAL BDC DEEP DIVE
# ═══════════════════════════════════════════════════════════════════════════════

if view_mode == "Individual BDC":
    st.divider()
    st.subheader("10. Individual BDC — Deep Dive")

    selected_bdc = st.selectbox("Select BDC", options=df["ticker"].tolist(), index=0)
    bdc = df[df["ticker"] == selected_bdc].iloc[0]

    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown(f"**{bdc['name']}** ({bdc['ticker']})")
        st.markdown(f"Manager: {bdc['manager']}")
        st.markdown(f"Type: {bdc['type']}")
        st.markdown(f"Portfolio: {int(bdc['num_portfolio_companies'])} companies")

    with col2:
        st.metric("Total Assets", f"${bdc['total_assets']:,.0f}M")
        st.metric("Net Assets", f"${bdc['net_assets']:,.0f}M")
        st.metric("NAV / Share", f"${bdc['nav_per_share']:.2f}", f"{bdc['nav_change_yoy_pct']:+.1f}% YoY")

    with col3:
        st.metric("Debt/Equity", f"{bdc['debt_to_equity']:.2f}x")
        st.metric("PIK % of Income", f"{bdc['pik_pct_of_income']:.1f}%")
        st.metric("Non-Accrual %", f"{bdc['non_accrual_pct']:.1f}%")

    st.markdown("---")

    # NAV history for selected BDC
    bdc_nav = nav_hist[nav_hist["ticker"] == selected_bdc]
    if not bdc_nav.empty:
        st.markdown(f"**NAV per Share Trend — {selected_bdc}**")
        nav_chart = bdc_nav.set_index("period")["nav_per_share"]
        st.line_chart(nav_chart, use_container_width=True, height=250)

    # PIK trend for selected BDC
    bdc_pik = pik_data[pik_data["ticker"] == selected_bdc]
    if not bdc_pik.empty:
        st.markdown(f"**PIK % of Income Trend — {selected_bdc}**")
        pik_chart = bdc_pik.set_index("period")["pik_pct_of_income"]
        st.bar_chart(pik_chart, use_container_width=True, height=250)

    # Portfolio breakdown
    st.markdown(f"**Portfolio Breakdown — {selected_bdc}**")
    breakdown_col1, breakdown_col2 = st.columns(2)

    with breakdown_col1:
        st.markdown("**Seniority Mix**")
        seniority = pd.DataFrame({
            "Category": ["1st Lien", "2nd Lien", "Subordinated", "Equity", "Other"],
            "Allocation %": [
                bdc["first_lien_pct"], bdc["second_lien_pct"],
                bdc["subordinated_pct"], bdc["equity_pct"], bdc["other_pct"],
            ],
        }).set_index("Category")
        st.bar_chart(seniority, use_container_width=True, height=200)

    with breakdown_col2:
        st.markdown("**Sector Exposure**")
        sectors = pd.DataFrame({
            "Sector": ["Software/Tech", "Healthcare", "Business Svcs", "Industrials",
                       "Consumer", "Financial Svcs", "Other"],
            "Allocation %": [
                bdc["software_tech_pct"], bdc["healthcare_pct"],
                bdc["business_services_pct"], bdc["industrials_pct"],
                bdc["consumer_pct"], bdc["financial_services_pct"],
                bdc["other_sectors_pct"],
            ],
        }).set_index("Sector")
        st.bar_chart(sectors, use_container_width=True, height=200)

    # Debt maturity profile
    st.markdown(f"**Debt Maturity Profile — {selected_bdc}**")
    maturity = pd.DataFrame({
        "Year": ["2025", "2026", "2027", "2028", "2029+"],
        "Amount ($M)": [
            bdc["debt_maturity_2025"], bdc["debt_maturity_2026"],
            bdc["debt_maturity_2027"], bdc["debt_maturity_2028"],
            bdc["debt_maturity_2029_plus"],
        ],
    }).set_index("Year")
    st.bar_chart(maturity, use_container_width=True, height=200)


# ═══════════════════════════════════════════════════════════════════════════════
# DOWNLOAD & FOOTER
# ═══════════════════════════════════════════════════════════════════════════════

st.divider()

# Prepare download data
download_cols = [
    "ticker", "name", "manager", "type",
    "total_investments_fv", "total_assets", "total_debt", "net_assets",
    "nav_per_share", "nav_change_yoy_pct",
    "total_investment_income", "net_investment_income",
    "pik_income", "pik_pct_of_income",
    "non_accrual_fv", "non_accrual_pct",
    "debt_to_equity", "asset_coverage_ratio",
    "fixed_rate_debt_pct", "weighted_avg_cost_of_debt", "avg_debt_maturity_years",
    "software_tech_pct", "weighted_avg_yield",
    "first_lien_pct", "second_lien_pct",
    "debt_maturity_2025", "debt_maturity_2026", "debt_maturity_2027",
    "debt_maturity_2028", "debt_maturity_2029_plus",
]
export_cols = [c for c in download_cols if c in df.columns]
csv = df[export_cols].to_csv(index=False).encode("utf-8")

st.download_button(
    "Download BDC Data (CSV)",
    csv,
    "bdc_industry_monitor.csv",
    "text/csv",
)

st.caption(
    "Data sourced from SEC EDGAR filings (10-K/10-Q), investor presentations, and press releases. "
    "All figures are approximate and based on latest available quarterly reports. "
    "This dashboard is for informational purposes only and does not constitute investment advice."
)
