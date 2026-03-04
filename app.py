import streamlit as st
import pandas as pd
import requests
import zipfile
import io
from datetime import date

st.set_page_config(
    page_title="Brazil Asset Managers - AUM Dashboard",
    page_icon="📊",
    layout="wide",
)

CVM_BASE = "https://dados.cvm.gov.br/dados/FI/DOC/INF_DIARIO/DADOS"
CAD_OLD_URL = "https://dados.cvm.gov.br/dados/FI/CAD/DADOS/cad_fi.csv"
CAD_NEW_URL = "https://dados.cvm.gov.br/dados/FI/CAD/DADOS/registro_fundo_classe.zip"

PRESET_MANAGERS = [
    "DYNAMO ADMINISTRAÇÃO DE RECURSOS LTDA",
    "ATMOS CAPITAL GESTÃO DE RECURSOS LTDA",
    "SQUADRA INVESTIMENTOS - GESTÃO DE RECURSOS LTDA.",
    "OCEANA INVESTIMENTOS ADMINISTRADORA DE CARTEIRA DE VALORES MOBILIÁRIOS LTDA",
    "SHARP CAPITAL GESTORA DE RECURSOS LTDA",
    "ABSOLUTO PARTNERS GESTÃO DE RECURSOS LTDA.",
    "RADAR GESTORA DE RECURSOS LTDA.",
    "INVESTIDOR PROFISSIONAL GESTÃO DE RECURSOS LTDA",
    "TB CAPITAL GESTÃO DE RECURSOS LTDA.",
]


def normalize_cnpj(cnpj: str) -> str:
    if pd.isna(cnpj):
        return ""
    raw = cnpj.replace(".", "").replace("/", "").replace("-", "").strip()
    if raw == "":
        return ""
    return raw.zfill(14)  # pad to 14 digits so 9412648000140 → 09412648000140


def format_cnpj(raw: str) -> str:
    if len(raw) != 14:
        return raw
    return f"{raw[:2]}.{raw[2:5]}.{raw[5:8]}/{raw[8:12]}-{raw[12:14]}"


def guess_is_feeder(nome: str, classe_cotas: str) -> bool:
    if str(classe_cotas).upper() == "S":
        return True
    if pd.isna(nome):
        return False
    u = nome.upper()
    if "EM COTAS DE FUNDO" in u:
        return True
    if " FIC " in u or u.startswith("FIC "):
        return True
    if "FI EM COTAS" in u:
        return True
    if "FIF CIC" in u or "FIF DA CLASSE DE INVESTIMENTO EM COTAS" in u:
        return True
    return False


def short_name(full: str) -> str:
    if pd.isna(full):
        return "Unknown"
    stopwords = {"GESTAO", "GESTÃO", "DE", "RECURSOS", "LTDA", "LTDA.", "S.A.", "SA",
                 "INVESTIMENTOS", "ADMINISTRACAO", "ADMINISTRAÇÃO", "ASSET", "MANAGEMENT",
                 "PARTNERS", "CAPITAL", "GESTORA", "INVEST", "S/A"}
    parts = full.split()
    kept = []
    for p in parts:
        if p.upper() in stopwords and len(kept) >= 1:
            continue
        kept.append(p.title())
        if len(kept) == 2:
            break
    return " ".join(kept) if kept else full.title()


# ── Load CVM cadastral data ─────────────────────────────────────────────
@st.cache_data(ttl=86400, show_spinner="Loading CVM fund registries...")
def load_cadastral() -> pd.DataFrame:
    frames = []
    fee_lookup = {}  # CNPJ → (adm, perf) from old registry

    # ── Old registry — get fees + fund data ──────────────────────────────
    try:
        resp = requests.get(CAD_OLD_URL, timeout=120)
        resp.raise_for_status()
        old = pd.read_csv(
            io.StringIO(resp.text), sep=";", dtype=str, encoding="latin-1",
            usecols=["CNPJ_FUNDO", "DENOM_SOCIAL", "GESTOR", "FUNDO_COTAS",
                     "TP_FUNDO", "CLASSE", "TAXA_ADM", "TAXA_PERFM",
                     "INF_TAXA_ADM", "FUNDO_EXCLUSIVO", "VL_PATRIM_LIQ", "SIT"],
        )
        old["CNPJ"] = old["CNPJ_FUNDO"].apply(normalize_cnpj)
        old["Is_Feeder"] = old.apply(lambda r: guess_is_feeder(r["DENOM_SOCIAL"], r["FUNDO_COTAS"]), axis=1)
        old["Fund_Type"] = old["TP_FUNDO"].fillna("")
        old["Fund_Class"] = old["CLASSE"].fillna("")
        # Fee: use TAXA_ADM, fallback to INF_TAXA_ADM
        old["Taxa_Adm"] = old["TAXA_ADM"].fillna(old["INF_TAXA_ADM"]).fillna("")
        old["Taxa_Perf"] = old["TAXA_PERFM"].fillna("")
        old["Exclusive"] = old["FUNDO_EXCLUSIVO"].fillna("")
        old["Last_AUM"] = pd.to_numeric(old["VL_PATRIM_LIQ"], errors="coerce")
        old["Active"] = old["SIT"].str.contains("FUNCIONAMENTO NORMAL", na=False, case=False)
        old = old.rename(columns={"DENOM_SOCIAL": "Nome", "GESTOR": "Gestor"})
        frames.append(old[["CNPJ", "Gestor", "Nome", "Is_Feeder", "Fund_Type",
                           "Fund_Class", "Taxa_Adm", "Taxa_Perf", "Active",
                           "Exclusive", "Last_AUM"]])
        # Build fee lookup
        for _, r in old[old["Taxa_Adm"] != ""].iterrows():
            fee_lookup[r["CNPJ"]] = (r["Taxa_Adm"], r["Taxa_Perf"])
    except Exception:
        pass

    # ── New registry (authoritative) ─────────────────────────────────────
    try:
        resp = requests.get(CAD_NEW_URL, timeout=120)
        resp.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            with zf.open("registro_fundo.csv") as f:
                fundo = pd.read_csv(f, sep=";", dtype=str, encoding="latin-1",
                                    usecols=["ID_Registro_Fundo", "CNPJ_Fundo",
                                             "Gestor", "Tipo_Fundo"])
            with zf.open("registro_classe.csv") as f:
                classe = pd.read_csv(f, sep=";", dtype=str, encoding="latin-1",
                                     usecols=["ID_Registro_Fundo", "CNPJ_Classe",
                                              "Denominacao_Social", "Classe_Cotas",
                                              "Classificacao", "Situacao",
                                              "Exclusivo", "Patrimonio_Liquido"])
        new = classe.merge(
            fundo[["ID_Registro_Fundo", "Gestor", "Tipo_Fundo"]],
            on="ID_Registro_Fundo", how="left",
        )
        new["CNPJ"] = new["CNPJ_Classe"].apply(normalize_cnpj)
        new["Is_Feeder"] = new.apply(lambda r: guess_is_feeder(r["Denominacao_Social"], r["Classe_Cotas"]), axis=1)
        new["Fund_Type"] = new["Tipo_Fundo"].fillna("")
        new["Fund_Class"] = new["Classificacao"].fillna("")
        new["Exclusive"] = new["Exclusivo"].fillna("")
        new["Last_AUM"] = pd.to_numeric(new["Patrimonio_Liquido"], errors="coerce")
        new["Active"] = new["Situacao"].str.contains("Funcionamento", na=False, case=False)
        # Get fees from lookup
        new["Taxa_Adm"] = new["CNPJ"].map(lambda c: fee_lookup.get(c, ("", ""))[0])
        new["Taxa_Perf"] = new["CNPJ"].map(lambda c: fee_lookup.get(c, ("", ""))[1])
        new = new.rename(columns={"Denominacao_Social": "Nome"})
        frames.append(new[["CNPJ", "Gestor", "Nome", "Is_Feeder", "Fund_Type",
                           "Fund_Class", "Taxa_Adm", "Taxa_Perf", "Active",
                           "Exclusive", "Last_AUM"]])
    except Exception:
        pass

    if not frames:
        return pd.DataFrame()

    cad = pd.concat(frames, ignore_index=True)
    # New registry appended last → keep last for CNPJ dedup (prefers new)
    cad = cad.drop_duplicates(subset=["CNPJ"], keep="last")
    cad = cad[cad["CNPJ"] != ""]
    return cad


# ── Build download list ──────────────────────────────────────────────────
def _build_download_list(start_year, end_year, start_month, end_month):
    seen, urls = set(), []
    for y in range(start_year, end_year + 1):
        if y < 2021:
            url = f"{CVM_BASE}/HIST/inf_diario_fi_{y}.zip"
            if url not in seen:
                seen.add(url)
                urls.append((url, str(y)))
        else:
            ms = start_month if y == start_year else 1
            me = end_month if y == end_year else 12
            for m in range(ms, me + 1):
                url = f"{CVM_BASE}/inf_diario_fi_{y}{m:02d}.zip"
                if url not in seen:
                    seen.add(url)
                    urls.append((url, f"{y}-{m:02d}"))
    return urls


# ── Load daily data ──────────────────────────────────────────────────────
@st.cache_data(ttl=3600, show_spinner=False)
def load_daily_data(cnpjs: tuple, start: str, end: str) -> pd.DataFrame:
    start_dt, end_dt = pd.Timestamp(start), pd.Timestamp(end)
    cnpj_set = set(cnpjs)
    urls = _build_download_list(start_dt.year, end_dt.year, start_dt.month, end_dt.month)

    OLD_COLS = ["CNPJ_FUNDO", "DT_COMPTC", "VL_PATRIM_LIQ", "VL_QUOTA", "NR_COTST", "CAPTC_DIA", "RESG_DIA"]
    NEW_COLS = ["CNPJ_FUNDO_CLASSE", "DT_COMPTC", "VL_PATRIM_LIQ", "VL_QUOTA", "NR_COTST", "CAPTC_DIA", "RESG_DIA"]

    frames = []
    progress = st.progress(0, text="Downloading CVM data...")
    total = len(urls)

    for idx, (url, label) in enumerate(urls):
        progress.progress(idx / total, text=f"Downloading {label} ({idx+1}/{total})…")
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
                        header_line = f.readline().decode("latin-1").strip()
                        f.seek(0)
                        cols_in_file = header_line.split(";")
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

    progress.progress(1.0, text="Processing…")
    if not frames:
        progress.empty()
        return pd.DataFrame()

    data = pd.concat(frames, ignore_index=True)
    data = data[(data["DT_COMPTC"] >= start_dt) & (data["DT_COMPTC"] <= end_dt)]
    data.sort_values("DT_COMPTC", inplace=True)
    data.drop_duplicates(subset=["CNPJ", "DT_COMPTC"], keep="last", inplace=True)
    progress.empty()
    return data


# ══════════════════════════════════════════════════════════════════════════
# SIDEBAR
# ══════════════════════════════════════════════════════════════════════════
st.sidebar.title("🇧🇷 Asset Managers AUM")
st.sidebar.markdown("Data: [CVM Dados Abertos](https://dados.cvm.gov.br/)")

cad = load_cadastral()
if cad.empty:
    st.error("Could not load CVM registries.")
    st.stop()

all_managers = sorted(cad["Gestor"].dropna().unique())

st.sidebar.header("1. Select Asset Managers")
selected_managers = st.sidebar.multiselect(
    "Managers (gestoras)",
    options=all_managers,
    default=[m for m in PRESET_MANAGERS if m in all_managers],
)

custom_managers_raw = st.sidebar.text_area(
    "Search managers (type part of name)",
    placeholder="e.g. ATMOS",
)
if custom_managers_raw.strip():
    for term in custom_managers_raw.splitlines():
        term = term.strip()
        if not term:
            continue
        matches = [m for m in all_managers if term.upper() in m.upper()]
        if matches:
            st.sidebar.caption(f"Matches: {', '.join(matches[:5])}")

st.sidebar.header("2. Date Range")
col1, col2 = st.sidebar.columns(2)
start_date = col1.date_input("Start", value=date(2021, 12, 1), min_value=date(2005, 1, 1))
end_date = col2.date_input("End", value=date.today())

if start_date >= end_date:
    st.sidebar.error("Start date must be before end date.")
    st.stop()


# ══════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════
st.title("📊 Brazilian Asset Managers — AUM Dashboard")

if not selected_managers:
    st.info("Select at least one asset manager from the sidebar.")
    st.stop()

manager_short = {m: short_name(m) for m in selected_managers}

# ── Fund selection per manager ───────────────────────────────────────────
st.subheader("Select Funds to Include per Manager")
st.caption(
    "Funds detected as feeders are **unchecked by default**. "
    "Uncheck partner/internal funds or duplicates (e.g. non-master FIFs). "
    "**Last AUM** column helps identify fund size."
)

selected_cnpjs = []

for manager in sorted(selected_managers, key=lambda m: manager_short[m]):
    short = manager_short[manager]
    mgr_funds = cad[cad["Gestor"] == manager].copy()
    mgr_funds = mgr_funds.sort_values(["Is_Feeder", "Last_AUM"], ascending=[True, False])

    if mgr_funds.empty:
        continue

    n_non_feeder = len(mgr_funds[~mgr_funds["Is_Feeder"]])

    with st.expander(f"**{short}** — {len(mgr_funds)} funds ({n_non_feeder} non-feeder)", expanded=False):
        display = mgr_funds.copy().reset_index(drop=True)
        display.insert(0, "Include", ~display["Is_Feeder"])
        display["CNPJ_fmt"] = display["CNPJ"].apply(format_cnpj)
        display["Feeder?"] = display["Is_Feeder"].map({True: "🔗 Yes", False: ""})
        display["Last AUM (R$ mi)"] = (display["Last_AUM"] / 1e6).round(0)
        display["Adm %"] = display["Taxa_Adm"]
        display["Perf %"] = display["Taxa_Perf"]
        display["Status"] = display["Active"].map({True: "✅", False: "❌"})
        display["Excl."] = display["Exclusive"].map(
            lambda x: "🔒" if str(x).upper() in ("S", "SIM") else "")

        edited = st.data_editor(
            display[["Include", "CNPJ_fmt", "Nome", "Feeder?", "Fund_Class",
                      "Last AUM (R$ mi)", "Adm %", "Perf %", "Status", "Excl."]],
            column_config={
                "Include": st.column_config.CheckboxColumn("✓", default=False, width="small"),
                "CNPJ_fmt": st.column_config.TextColumn("CNPJ", width="medium"),
                "Nome": st.column_config.TextColumn("Fund Name", width="large"),
                "Feeder?": st.column_config.TextColumn("Feeder", width="small"),
                "Fund_Class": st.column_config.TextColumn("Class", width="small"),
                "Last AUM (R$ mi)": st.column_config.NumberColumn("Last AUM (R$ mi)", format="%,.0f", width="small"),
                "Adm %": st.column_config.TextColumn("Adm %", width="small"),
                "Perf %": st.column_config.TextColumn("Perf %", width="small"),
                "Status": st.column_config.TextColumn("Active", width="small"),
                "Excl.": st.column_config.TextColumn("Excl.", width="small"),
            },
            disabled=["CNPJ_fmt", "Nome", "Feeder?", "Fund_Class",
                       "Last AUM (R$ mi)", "Adm %", "Perf %", "Status", "Excl."],
            hide_index=True,
            use_container_width=True,
            key=f"funds_{manager}",
        )

        included_mask = edited["Include"].values
        included_cnpjs = mgr_funds.reset_index(drop=True)["CNPJ"].values[included_mask]
        selected_cnpjs.extend(included_cnpjs.tolist())

        n_sel = int(included_mask.sum())
        sel_aum = display.loc[included_mask, "Last AUM (R$ mi)"].sum()
        st.caption(f"✅ {n_sel} funds selected — ~R$ {sel_aum:,.0f} mi combined last AUM")

selected_cnpjs = list(set(selected_cnpjs))

st.sidebar.markdown("---")
st.sidebar.metric("Funds selected", len(selected_cnpjs))

if not selected_cnpjs:
    st.warning("No funds selected. Check at least one fund per manager above.")
    st.stop()

st.divider()

# ── Map selected CNPJs → managers ────────────────────────────────────────
cnpj_to_manager = dict(zip(cad["CNPJ"], cad["Gestor"]))
fund_to_manager = {c: cnpj_to_manager.get(c, "Unknown") for c in selected_cnpjs}

# ── Load daily data ──────────────────────────────────────────────────────
data = load_daily_data(tuple(sorted(selected_cnpjs)), start_date.isoformat(), end_date.isoformat())

if data.empty:
    st.warning("No data returned. Try a different date range.")
    st.stop()

data["Manager"] = data["CNPJ"].map(fund_to_manager)
data = data[data["Manager"].isin(selected_managers)]
data["Manager_Short"] = data["Manager"].map(manager_short)

# ── Aggregate AUM by manager per day ─────────────────────────────────────
daily_aum = (
    data.groupby(["Manager_Short", "DT_COMPTC"])
    .agg(AUM=("VL_PATRIM_LIQ", "sum"), Funds=("CNPJ", "nunique"))
    .reset_index()
)

# ── Compute net flows at fund level ──────────────────────────────────────
flows = data.copy()
flows.sort_values(["CNPJ", "DT_COMPTC"], inplace=True)

has_captc = "CAPTC_DIA" in flows.columns and flows["CAPTC_DIA"].notna().any()
if has_captc:
    flows["CAPTC_DIA"] = pd.to_numeric(flows["CAPTC_DIA"], errors="coerce").fillna(0)
    flows["RESG_DIA"] = pd.to_numeric(flows["RESG_DIA"], errors="coerce").fillna(0)
    flows["Direct_Flow"] = flows["CAPTC_DIA"] - flows["RESG_DIA"]

flows["AUM_prev"] = flows.groupby("CNPJ")["VL_PATRIM_LIQ"].shift(1)
flows["Quota_prev"] = flows.groupby("CNPJ")["VL_QUOTA"].shift(1)
flows["Perf"] = (flows["VL_QUOTA"] / flows["Quota_prev"] - 1) * flows["AUM_prev"]
flows["Est_Flow"] = (flows["VL_PATRIM_LIQ"] - flows["AUM_prev"]) - flows["Perf"]

if has_captc:
    flows["Net_Flow"] = flows["Direct_Flow"].where(
        flows["Direct_Flow"].notna() & (flows["Direct_Flow"] != 0), flows["Est_Flow"])
else:
    flows["Net_Flow"] = flows["Est_Flow"]

flows.dropna(subset=["Net_Flow"], inplace=True)
flows["Year"] = flows["DT_COMPTC"].dt.year
current_year = date.today().year

# ── Yearly aggregation ───────────────────────────────────────────────────
yearly_aum = (
    daily_aum.assign(Year=daily_aum["DT_COMPTC"].dt.year)
    .sort_values("DT_COMPTC")
    .groupby(["Manager_Short", "Year"]).last()
    .reset_index()[["Manager_Short", "Year", "AUM", "Funds"]]
)

yearly_flows = flows.groupby(["Manager_Short", "Year"])["Net_Flow"].sum().reset_index()
yearly = yearly_aum.merge(yearly_flows, on=["Manager_Short", "Year"], how="left")
yearly["Net_Flow"] = yearly["Net_Flow"].fillna(0)


# ══════════════════════════════════════════════════════════════════════════
# TABLES — rows = years, columns = managers
# ══════════════════════════════════════════════════════════════════════════

def _render_table(df: pd.DataFrame, title: str):
    """Render a pivot table as styled HTML — clean monospaced look."""

    css = """
    <style>
    .pivot-wrap { overflow-x: auto; }
    .pivot-wrap table {
        width: 100%;
        border-collapse: collapse;
        font-family: 'SF Mono', 'Fira Code', 'Consolas', 'Monaco', monospace;
        font-size: 0.8rem;
        table-layout: fixed;
        background: #fff;
        color: #000;
    }
    .pivot-wrap th, .pivot-wrap td {
        padding: 5px 8px;
        text-align: right;
        border: 1px solid #ccc;
        word-wrap: break-word;
        overflow-wrap: break-word;
        white-space: normal;
    }
    .pivot-wrap th:first-child, .pivot-wrap td:first-child {
        text-align: left;
        font-weight: 600;
        width: 10%;
        min-width: 70px;
    }
    .pivot-wrap thead th {
        background: #000;
        color: #fff;
        font-weight: 700;
        border-bottom: 2px solid #000;
    }
    .pivot-wrap .total-row td {
        background: #e0e0e0 !important;
        font-weight: 700;
        border-top: 2px solid #999;
    }
    .pivot-wrap .total-col {
        background: #f0f0f0 !important;
        font-weight: 600;
    }
    .pivot-wrap .total-row .total-col {
        background: #d5d5d5 !important;
        font-weight: 700;
    }
    </style>
    """

    # Build header
    headers = "".join(f"<th>{c}</th>" for c in df.columns)
    html = f'{css}<div class="pivot-wrap"><table><thead><tr><th></th>{headers}</tr></thead><tbody>'

    for idx_label in df.index:
        is_total_row = idx_label == "Total"
        row_class = ' class="total-row"' if is_total_row else ""
        cells = f"<td>{idx_label}</td>"
        for col in df.columns:
            val = df.loc[idx_label, col]
            is_total_col = col == "Total"
            td_class = ' class="total-col"' if is_total_col else ""
            if pd.isna(val):
                cells += f"<td{td_class}>—</td>"
            else:
                cells += f"<td{td_class}>{val:,.0f}</td>"

        html += f"<tr{row_class}>{cells}</tr>"

    html += "</tbody></table></div>"
    st.markdown(html, unsafe_allow_html=True)


# ── Year-End AUM table ───────────────────────────────────────────────────
st.subheader("Year-End AUM (R$ millions)")

pivot_aum = yearly.pivot_table(
    index="Year", columns="Manager_Short", values="AUM", aggfunc="last",
) / 1e6
pivot_aum = pivot_aum.sort_index()
pivot_aum.index = [f"{int(y)} YTD" if y == current_year else str(int(y)) for y in pivot_aum.index]

# Sort columns by latest (last row) AUM descending — used for all 3 tables
col_order = pivot_aum.iloc[-1].sort_values(ascending=False).index.tolist()
pivot_aum = pivot_aum[col_order]

# Total column & row
pivot_aum["Total"] = pivot_aum.sum(axis=1)
total_row_aum = pd.DataFrame(
    [pivot_aum.iloc[-1]], columns=pivot_aum.columns, index=["Total"]
)
pivot_aum = pd.concat([pivot_aum, total_row_aum])

_render_table(pivot_aum.round(0), "Year-End AUM")

# ── Net Subscriptions / Redemptions table ────────────────────────────────
st.subheader("Net Subscriptions / Redemptions (R$ millions)")

pivot_flows = yearly.pivot_table(
    index="Year", columns="Manager_Short", values="Net_Flow", aggfunc="sum",
) / 1e6
pivot_flows = pivot_flows.sort_index()
pivot_flows.index = [f"{int(y)} YTD" if y == current_year else str(int(y)) for y in pivot_flows.index]
pivot_flows = pivot_flows.reindex(columns=[c for c in col_order if c in pivot_flows.columns])

pivot_flows["Total"] = pivot_flows.sum(axis=1)
total_row_flows = pd.DataFrame(
    [pivot_flows.sum(axis=0)], columns=pivot_flows.columns, index=["Total"]
)
pivot_flows = pd.concat([pivot_flows, total_row_flows])

_render_table(pivot_flows.round(0), "Net Flows")

# ── Monthly Net Flows — last 12 months ───────────────────────────────────
st.subheader("Net Subscriptions / Redemptions — Last 12 Months (R$ millions)")

flows["YM"] = flows["DT_COMPTC"].dt.to_period("M")
cutoff = pd.Timestamp.today() - pd.DateOffset(months=12)
recent = flows[flows["DT_COMPTC"] >= cutoff]

monthly_flows = recent.groupby(["Manager_Short", "YM"])["Net_Flow"].sum().reset_index()
pivot_monthly = monthly_flows.pivot_table(
    index="YM", columns="Manager_Short", values="Net_Flow", aggfunc="sum",
) / 1e6
pivot_monthly = pivot_monthly.sort_index()
pivot_monthly.index = [str(p) for p in pivot_monthly.index]  # "2025-03" format
pivot_monthly = pivot_monthly.reindex(columns=[c for c in col_order if c in pivot_monthly.columns])

# Total column & row
pivot_monthly["Total"] = pivot_monthly.sum(axis=1)
total_row_monthly = pd.DataFrame(
    [pivot_monthly.sum(axis=0)], columns=pivot_monthly.columns, index=["Total"]
)
pivot_monthly = pd.concat([pivot_monthly, total_row_monthly])

_render_table(pivot_monthly.round(0), "Monthly Net Flows")

# ── Download ─────────────────────────────────────────────────────────────
st.divider()
csv = yearly.to_csv(index=False).encode("utf-8")
st.download_button("📥 Download yearly summary CSV", csv, "managers_yearly_summary.csv", "text/csv")

st.caption("Data sourced from CVM (Comissão de Valores Mobiliários) — dados.cvm.gov.br")
