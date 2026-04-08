"""
Individual Fund Detail Page — similar to etf1.com.br/fundo-investimento/{cnpj}

Supports two data sources:
  1. ANBIMA Feed API (if credentials are configured)
  2. CVM open data (fallback, always available)
"""

import streamlit as st
import pandas as pd
import requests
import zipfile
import io
import os
from datetime import date, timedelta

# Reuse helpers from brazil_managers
from pages.brazil_managers import (
    normalize_cnpj, format_cnpj, guess_is_feeder,
    load_cadastral, CVM_BASE,
)

# ── Data source detection ───────────────────────────────────────────────
def _anbima_available():
    return bool(os.environ.get("ANBIMA_CLIENT_ID"))


def _get_anbima_client():
    from anbima_client import AnbimaClient
    return AnbimaClient()


# ── CVM data loading for a single fund ──────────────────────────────────
@st.cache_data(ttl=3600, show_spinner=False)
def load_fund_daily_cvm(cnpj: str, start: str, end: str) -> pd.DataFrame:
    """Load daily data from CVM for a single fund."""
    start_dt, end_dt = pd.Timestamp(start), pd.Timestamp(end)
    cnpj_set = {cnpj}

    urls = []
    for y in range(start_dt.year, end_dt.year + 1):
        if y < 2021:
            urls.append(f"{CVM_BASE}/HIST/inf_diario_fi_{y}.zip")
        else:
            ms = start_dt.month if y == start_dt.year else 1
            me = end_dt.month if y == end_dt.year else 12
            for m in range(ms, me + 1):
                urls.append(f"{CVM_BASE}/inf_diario_fi_{y}{m:02d}.zip")

    OLD_COLS = ["CNPJ_FUNDO", "DT_COMPTC", "VL_PATRIM_LIQ", "VL_QUOTA",
                "NR_COTST", "CAPTC_DIA", "RESG_DIA"]
    NEW_COLS = ["CNPJ_FUNDO_CLASSE", "DT_COMPTC", "VL_PATRIM_LIQ", "VL_QUOTA",
                "NR_COTST", "CAPTC_DIA", "RESG_DIA"]

    frames = []
    progress = st.progress(0, text="Loading fund data from CVM...")

    for idx, url in enumerate(urls):
        progress.progress(idx / max(len(urls), 1), text=f"Downloading {idx+1}/{len(urls)}...")
        try:
            resp = requests.get(url, timeout=180)
            resp.raise_for_status()
        except requests.RequestException:
            continue
        try:
            with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
                for name in zf.namelist():
                    if not name.endswith(".csv"):
                        continue
                    with zf.open(name) as f:
                        header = f.readline().decode("latin-1").strip()
                        f.seek(0)
                        cols_in_file = header.split(";")
                        if "CNPJ_FUNDO_CLASSE" in cols_in_file:
                            use = [c for c in NEW_COLS if c in cols_in_file]
                            cnpj_col = "CNPJ_FUNDO_CLASSE"
                        else:
                            use = [c for c in OLD_COLS if c in cols_in_file]
                            cnpj_col = "CNPJ_FUNDO"
                        df = pd.read_csv(f, sep=";", dtype={cnpj_col: str},
                                         usecols=use, parse_dates=["DT_COMPTC"])
                        df.rename(columns={cnpj_col: "CNPJ"}, inplace=True)
                        df["CNPJ"] = df["CNPJ"].apply(normalize_cnpj)
                        df = df[df["CNPJ"].isin(cnpj_set)]
                        if not df.empty:
                            frames.append(df)
        except Exception:
            continue

    progress.progress(1.0, text="Processing...")
    if not frames:
        progress.empty()
        return pd.DataFrame()

    data = pd.concat(frames, ignore_index=True)
    data = data[(data["DT_COMPTC"] >= start_dt) & (data["DT_COMPTC"] <= end_dt)]
    data.sort_values("DT_COMPTC", inplace=True)
    data.drop_duplicates(subset=["CNPJ", "DT_COMPTC"], keep="last", inplace=True)
    progress.empty()
    return data


# ── ANBIMA data loading ─────────────────────────────────────────────────
@st.cache_data(ttl=3600, show_spinner="Loading data from ANBIMA API...")
def load_fund_daily_anbima(code: str, start: str, end: str) -> pd.DataFrame:
    """Load historical series from ANBIMA API."""
    client = _get_anbima_client()
    data = client.get_history(code, start_date=start, end_date=end)
    records = data.get("serie_historica", data.get("content", []))
    if not records:
        return pd.DataFrame()
    df = pd.DataFrame(records)
    # Normalize column names
    col_map = {
        "data_referencia": "DT_COMPTC",
        "patrimonio_liquido": "VL_PATRIM_LIQ",
        "valor_cota": "VL_QUOTA",
        "numero_cotistas": "NR_COTST",
        "captacao": "CAPTC_DIA",
        "resgate": "RESG_DIA",
    }
    df.rename(columns={k: v for k, v in col_map.items() if k in df.columns}, inplace=True)
    if "DT_COMPTC" in df.columns:
        df["DT_COMPTC"] = pd.to_datetime(df["DT_COMPTC"])
    for col in ["VL_PATRIM_LIQ", "VL_QUOTA", "NR_COTST", "CAPTC_DIA", "RESG_DIA"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df.sort_values("DT_COMPTC", inplace=True)
    return df


# ── Performance calculation ─────────────────────────────────────────────
def calc_return(df: pd.DataFrame, days: int) -> float | None:
    """Calculate return over the last N calendar days based on quota values."""
    if df.empty or "VL_QUOTA" not in df.columns:
        return None
    cutoff = df["DT_COMPTC"].max() - pd.Timedelta(days=days)
    past = df[df["DT_COMPTC"] <= cutoff]
    if past.empty:
        return None
    q_start = past.iloc[-1]["VL_QUOTA"]
    q_end = df.iloc[-1]["VL_QUOTA"]
    if q_start == 0 or pd.isna(q_start):
        return None
    return (q_end / q_start - 1) * 100


def calc_return_ytd(df: pd.DataFrame) -> float | None:
    """Year-to-date return."""
    if df.empty:
        return None
    year_start = pd.Timestamp(df["DT_COMPTC"].max().year, 1, 1)
    past = df[df["DT_COMPTC"] <= year_start]
    if past.empty:
        past = df.head(1)
    q_start = past.iloc[-1]["VL_QUOTA"]
    q_end = df.iloc[-1]["VL_QUOTA"]
    if q_start == 0 or pd.isna(q_start):
        return None
    return (q_end / q_start - 1) * 100


def calc_return_since_inception(df: pd.DataFrame) -> float | None:
    """Return since first available data point."""
    if df.empty or len(df) < 2:
        return None
    q_start = df.iloc[0]["VL_QUOTA"]
    q_end = df.iloc[-1]["VL_QUOTA"]
    if q_start == 0 or pd.isna(q_start):
        return None
    return (q_end / q_start - 1) * 100


# ══════════════════════════════════════════════════════════════════════════
# PAGE
# ══════════════════════════════════════════════════════════════════════════
st.title("🔍 Fund Detail")

# ── Sidebar: fund search ────────────────────────────────────────────────
st.sidebar.title("Fund Lookup")

source = "ANBIMA API" if _anbima_available() else "CVM Open Data"
st.sidebar.caption(f"Data source: **{source}**")

cnpj_input = st.sidebar.text_input(
    "CNPJ do Fundo",
    placeholder="e.g. 47.512.697/0001-43 or 47512697000143",
)

# Date range
col1, col2 = st.sidebar.columns(2)
default_start = date.today() - timedelta(days=365 * 3)
start_date = col1.date_input("Start", value=default_start, min_value=date(2005, 1, 1))
end_date = col2.date_input("End", value=date.today())

# Also allow selecting from cadastral data
cad = load_cadastral()
if not cad.empty:
    st.sidebar.markdown("---")
    st.sidebar.header("Or search by name")
    search_term = st.sidebar.text_input("Fund name", placeholder="e.g. DYNAMO")
    if search_term.strip():
        matches = cad[cad["Nome"].str.contains(search_term.strip(), case=False, na=False)].head(20)
        if not matches.empty:
            options = [f"{format_cnpj(r['CNPJ'])} — {r['Nome'][:60]}" for _, r in matches.iterrows()]
            selected = st.sidebar.selectbox("Select fund", options)
            if selected and not cnpj_input.strip():
                cnpj_input = selected.split(" — ")[0]

if not cnpj_input.strip():
    st.info("Enter a CNPJ in the sidebar to view fund details.")
    st.stop()

cnpj = normalize_cnpj(cnpj_input)
if len(cnpj) != 14:
    st.error("Invalid CNPJ. Please enter a valid 14-digit CNPJ.")
    st.stop()

cnpj_fmt = format_cnpj(cnpj)

# ── Load cadastral info ─────────────────────────────────────────────────
fund_info = cad[cad["CNPJ"] == cnpj]

if not fund_info.empty:
    info = fund_info.iloc[0]
    fund_name = info["Nome"]
    gestor = info.get("Gestor", "—")
    fund_class = info.get("Fund_Class", "—")
    fund_type = info.get("Fund_Type", "—")
    is_feeder = info.get("Is_Feeder", False)
    taxa_adm = info.get("Taxa_Adm", "—")
    taxa_perf = info.get("Taxa_Perf", "—")
    active = info.get("Active", False)
    exclusive = info.get("Exclusive", "")
    last_aum = info.get("Last_AUM", None)
else:
    fund_name = f"Fund {cnpj_fmt}"
    gestor = fund_class = fund_type = taxa_adm = taxa_perf = "—"
    is_feeder = False
    active = None
    exclusive = ""
    last_aum = None

# ══════════════════════════════════════════════════════════════════════════
# HEADER
# ══════════════════════════════════════════════════════════════════════════
st.markdown(f"## {fund_name}")

# Status badge
status_color = "#28a745" if active else "#dc3545" if active is False else "#6c757d"
status_text = "Active" if active else "Inactive" if active is False else "Unknown"
feeder_badge = ' <span style="background:#ffc107;color:#000;padding:2px 8px;border-radius:4px;font-size:0.75rem;font-weight:600;">FEEDER (FIC)</span>' if is_feeder else ""

st.markdown(
    f'<span style="background:{status_color};color:#fff;padding:2px 10px;border-radius:4px;'
    f'font-size:0.8rem;font-weight:600;">{status_text}</span>{feeder_badge}',
    unsafe_allow_html=True,
)

st.markdown(f"**CNPJ:** `{cnpj_fmt}`")

# ── Info cards ──────────────────────────────────────────────────────────
c1, c2, c3, c4 = st.columns(4)
c1.metric("Gestor", gestor if gestor != "—" else "N/A")
c2.metric("Classe", fund_class if fund_class != "—" else "N/A")
c3.metric("Taxa Adm", f"{taxa_adm}%" if taxa_adm and taxa_adm != "—" else "N/A")
c4.metric("Taxa Perf", f"{taxa_perf}%" if taxa_perf and taxa_perf != "—" else "N/A")

if exclusive and str(exclusive).upper() in ("S", "SIM"):
    st.caption("⚠️ This is an **exclusive fund** (fundo exclusivo)")

st.divider()

# ══════════════════════════════════════════════════════════════════════════
# LOAD DAILY DATA
# ══════════════════════════════════════════════════════════════════════════
use_anbima = _anbima_available()
data = pd.DataFrame()

if use_anbima:
    try:
        # Try to find ANBIMA code for this CNPJ
        client = _get_anbima_client()
        fund_anbima = client.search_by_cnpj(cnpj)
        if fund_anbima:
            code = fund_anbima.get("codigo_classe", fund_anbima.get("codigo", ""))
            if code:
                data = load_fund_daily_anbima(
                    str(code), start_date.isoformat(), end_date.isoformat()
                )
    except Exception as e:
        st.warning(f"ANBIMA API error: {e}. Falling back to CVM data.")
        use_anbima = False

if data.empty:
    data = load_fund_daily_cvm(cnpj, start_date.isoformat(), end_date.isoformat())

if data.empty:
    st.warning("No daily data found for this fund in the selected date range.")
    st.stop()

# Ensure numeric types
for col in ["VL_PATRIM_LIQ", "VL_QUOTA", "CAPTC_DIA", "RESG_DIA"]:
    if col in data.columns:
        data[col] = pd.to_numeric(data[col], errors="coerce")

if "NR_COTST" in data.columns:
    data["NR_COTST"] = pd.to_numeric(data["NR_COTST"], errors="coerce")

# ══════════════════════════════════════════════════════════════════════════
# KEY METRICS
# ══════════════════════════════════════════════════════════════════════════
st.subheader("Key Metrics")

latest = data.iloc[-1]
pl = latest.get("VL_PATRIM_LIQ", None)
cota = latest.get("VL_QUOTA", None)
cotistas = latest.get("NR_COTST", None)
last_date = latest["DT_COMPTC"]

m1, m2, m3, m4 = st.columns(4)
m1.metric("Patrimônio Líquido", f"R$ {pl:,.2f}" if pd.notna(pl) else "N/A")
m2.metric("Valor da Cota", f"R$ {cota:,.8f}" if pd.notna(cota) else "N/A")
m3.metric("Cotistas", f"{int(cotistas):,}" if pd.notna(cotistas) else "N/A")
m4.metric("Last Update", last_date.strftime("%Y-%m-%d") if pd.notna(last_date) else "N/A")

st.divider()

# ══════════════════════════════════════════════════════════════════════════
# PERFORMANCE TABLE
# ══════════════════════════════════════════════════════════════════════════
st.subheader("Rentabilidade")

ret_1m = calc_return(data, 30)
ret_3m = calc_return(data, 90)
ret_6m = calc_return(data, 180)
ret_12m = calc_return(data, 365)
ret_24m = calc_return(data, 730)
ret_ytd = calc_return_ytd(data)
ret_since = calc_return_since_inception(data)

perf_data = {
    "Period": ["1 Month", "3 Months", "6 Months", "YTD", "12 Months", "24 Months", "Since Inception"],
    "Return (%)": [ret_1m, ret_3m, ret_6m, ret_ytd, ret_12m, ret_24m, ret_since],
}
perf_df = pd.DataFrame(perf_data)

# Style: green positive, red negative
def _color_return(val):
    if pd.isna(val):
        return "color: #999"
    return "color: #28a745" if val >= 0 else "color: #dc3545"

styled = (
    perf_df.style
    .format({"Return (%)": lambda x: f"{x:+.2f}%" if pd.notna(x) else "—"})
    .applymap(_color_return, subset=["Return (%)"])
)

st.dataframe(styled, use_container_width=True, hide_index=True)

st.divider()

# ══════════════════════════════════════════════════════════════════════════
# CHARTS
# ══════════════════════════════════════════════════════════════════════════

# ── Cota Evolution ──────────────────────────────────────────────────────
st.subheader("Evolução da Cota")

chart_cota = data[["DT_COMPTC", "VL_QUOTA"]].dropna().set_index("DT_COMPTC")
st.line_chart(chart_cota, y="VL_QUOTA", use_container_width=True)

# ── Patrimônio Líquido Evolution ────────────────────────────────────────
st.subheader("Evolução do Patrimônio Líquido")

chart_pl = data[["DT_COMPTC", "VL_PATRIM_LIQ"]].dropna().copy()
chart_pl["PL (R$ mi)"] = chart_pl["VL_PATRIM_LIQ"] / 1e6
chart_pl = chart_pl.set_index("DT_COMPTC")
st.area_chart(chart_pl, y="PL (R$ mi)", use_container_width=True)

# ── Cotistas Evolution ──────────────────────────────────────────────────
if "NR_COTST" in data.columns and data["NR_COTST"].notna().any():
    st.subheader("Evolução do Número de Cotistas")
    chart_cot = data[["DT_COMPTC", "NR_COTST"]].dropna().set_index("DT_COMPTC")
    st.line_chart(chart_cot, y="NR_COTST", use_container_width=True)

# ── Net Flows ───────────────────────────────────────────────────────────
has_flows = "CAPTC_DIA" in data.columns and data["CAPTC_DIA"].notna().any()
if has_flows:
    st.subheader("Captação vs Resgate (Diário)")

    flow_df = data[["DT_COMPTC", "CAPTC_DIA", "RESG_DIA"]].dropna().copy()
    flow_df["Captação (R$ mi)"] = flow_df["CAPTC_DIA"] / 1e6
    flow_df["Resgate (R$ mi)"] = -flow_df["RESG_DIA"] / 1e6
    flow_df["Net Flow (R$ mi)"] = (flow_df["CAPTC_DIA"] - flow_df["RESG_DIA"]) / 1e6
    flow_df = flow_df.set_index("DT_COMPTC")
    st.bar_chart(flow_df[["Net Flow (R$ mi)"]], use_container_width=True)

    # Monthly aggregation
    st.subheader("Net Flow Mensal (R$ mi)")
    monthly = data.copy()
    monthly["YM"] = monthly["DT_COMPTC"].dt.to_period("M")
    monthly_flow = monthly.groupby("YM").agg(
        Captação=("CAPTC_DIA", "sum"),
        Resgate=("RESG_DIA", "sum"),
    ).reset_index()
    monthly_flow["Net Flow"] = (monthly_flow["Captação"] - monthly_flow["Resgate"]) / 1e6
    monthly_flow["Month"] = monthly_flow["YM"].astype(str)
    monthly_flow = monthly_flow.set_index("Month")
    st.bar_chart(monthly_flow[["Net Flow"]], use_container_width=True)

st.divider()

# ══════════════════════════════════════════════════════════════════════════
# RAW DATA TABLE
# ══════════════════════════════════════════════════════════════════════════
with st.expander("📊 Raw Daily Data", expanded=False):
    display_df = data.copy()
    display_df["DT_COMPTC"] = display_df["DT_COMPTC"].dt.strftime("%Y-%m-%d")
    cols_order = ["DT_COMPTC", "VL_QUOTA", "VL_PATRIM_LIQ"]
    if "NR_COTST" in display_df.columns:
        cols_order.append("NR_COTST")
    if "CAPTC_DIA" in display_df.columns:
        cols_order.extend(["CAPTC_DIA", "RESG_DIA"])
    available = [c for c in cols_order if c in display_df.columns]
    st.dataframe(
        display_df[available].rename(columns={
            "DT_COMPTC": "Date",
            "VL_QUOTA": "Cota",
            "VL_PATRIM_LIQ": "PL (R$)",
            "NR_COTST": "Cotistas",
            "CAPTC_DIA": "Captação (R$)",
            "RESG_DIA": "Resgate (R$)",
        }),
        use_container_width=True,
        hide_index=True,
    )

    csv = data.to_csv(index=False).encode("utf-8")
    st.download_button("Download CSV", csv, f"fund_{cnpj}.csv", "text/csv")

# ── Footer ──────────────────────────────────────────────────────────────
st.divider()
source_text = "ANBIMA Feed API + CVM" if use_anbima else "CVM (Comissão de Valores Mobiliários) — dados.cvm.gov.br"
st.caption(f"Data source: {source_text}")
