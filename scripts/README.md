# scripts/

## fetch_acwi_history.py

Downloads August 31 (fiscal year-end) holdings snapshots of the **iShares MSCI ACWI ETF** from SEC EDGAR and saves one CSV per year under `data/acwi/`.

### Why August?

The iShares MSCI ACWI ETF has fiscal year ending **August 31**. SEC filings (N-CSR, NPORT-P) align with that date, so August snapshots are the most consistent series across all years.

### Coverage

| Years | Form | Format | Status |
|------|------|--------|--------|
| 2019 → present | **NPORT-P** | structured XML | ✅ working |
| 2010 → 2018 | **N-CSR** | HTML (multi-fund mega-doc) | ⚠️ stub — needs custom parser |

The N-CSR for older years is a single ~5,000-page HTML document covering all ~50 iShares Trust ETFs at once. Locating the ACWI Schedule of Investments and parsing the table is non-trivial; the script flags these and writes nothing for now (TODO in source).

### Setup

```bash
pip install -r ../requirements.txt
```

The SEC requires a User-Agent with a real contact email:

```bash
export SEC_USER_AGENT="Your Name your@email.com"
```

### Usage

```bash
# All years (2010-2024 by default)
python scripts/fetch_acwi_history.py

# Subset
python scripts/fetch_acwi_history.py --from 2019 --to 2024

# Force re-download
python scripts/fetch_acwi_history.py --overwrite
```

### Output

```
data/acwi/
  2019-08.csv
  2020-08.csv
  2021-08.csv
  ...
```

CSV columns:

| Column | Description |
|--------|-------------|
| `name` | Issuer / security name |
| `ticker` | Listed ticker (when available) |
| `isin` | ISIN |
| `cusip` | CUSIP |
| `lei` | Legal Entity Identifier |
| `country` | Country of investment (`invCountry` field, ISO-2) |
| `asset_cat` | NPORT asset category code (e.g., `EC` = equity-common) |
| `issuer_cat` | NPORT issuer category code (e.g., `CORP`) |
| `shares` | Position size (units / shares held) |
| `value_usd` | USD market value of position |
| `weight_pct` | % of portfolio |
| `currency` | Local currency code |

> **Sectors are NOT included.** NPORT-P does not carry GICS classification.
> Sector enrichment is a separate step (TODO: build `enrich_sectors.py` using
> a licensed/free source).

### Rate limiting

Script sleeps 0.11s between requests to stay within SEC's 10 req/s limit. Total runtime: ~2-3 minutes for all years.
