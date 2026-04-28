#!/usr/bin/env python3
"""
fetch_acwi_history.py

Downloads August 31 (fiscal year-end) holdings snapshots of the
iShares MSCI ACWI ETF from SEC EDGAR.

  - 2019 onwards: NPORT-P (structured XML), period_of_report = YYYY-08-31
  - 2010-2018:    N-CSR (annual report, HTML), period_of_report = YYYY-08-31

Output: data/acwi/YYYY-08.csv (one file per year)

Usage:
    SEC_USER_AGENT="Your Name your.email@example.com" \\
        python scripts/fetch_acwi_history.py --from 2010 --to 2025

The SEC requires a User-Agent with a real contact email. The script will
refuse to run unless SEC_USER_AGENT is set or --user-agent is passed.

Rate limit: 10 req/s (script sleeps 0.11s between calls).
"""
import argparse
import csv
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

import requests

EDGAR_SEARCH = "https://efts.sec.gov/LATEST/search-index"
EDGAR_BASE = "https://www.sec.gov"

ENTITY_NAME = "iShares MSCI ACWI ETF"
TRUST_CIK = "1100663"
NS = {"n": "http://www.sec.gov/edgar/nport"}


def make_session(user_agent: str) -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "User-Agent": user_agent,
        "Accept-Encoding": "gzip, deflate",
        "Host": None,
    })
    return s


def get(session: requests.Session, url: str, *, json: bool = False, params: dict | None = None):
    time.sleep(0.11)
    r = session.get(url, params=params, timeout=60)
    r.raise_for_status()
    return r.json() if json else r


def search_filings(session, form: str, year: int) -> list[dict]:
    """Use EDGAR full-text search to find filings of `form` for the ACWI ETF
    in a date window covering period-end YYYY-08-31."""
    # Filings are submitted up to ~120 days after period end. Window generously.
    start = f"{year}-09-01"
    end = f"{year + 1}-03-31"
    params = {
        "q": f'"{ENTITY_NAME}"',
        "forms": form,
        "dateRange": "custom",
        "startdt": start,
        "enddt": end,
    }
    j = get(session, EDGAR_SEARCH, json=True, params=params)
    return j.get("hits", {}).get("hits", [])


def find_filing(session, year: int) -> tuple[str, dict] | None:
    """Return (form, hit) for the August snapshot of given year, or None."""
    target_period = f"{year}-08-31"
    # Try NPORT-P first (2019+)
    if year >= 2019:
        for hit in search_filings(session, "NPORT-P", year):
            src = hit.get("_source", {})
            if src.get("period_of_report") == target_period:
                return ("NPORT-P", hit)
    # Fall back to N-CSR (annual, fiscal year-end Aug 31)
    for hit in search_filings(session, "N-CSR", year):
        src = hit.get("_source", {})
        if src.get("period_of_report") == target_period:
            return ("N-CSR", hit)
    # Some early years may use NSAR-B or similar — not covered yet
    return None


def filing_url(hit: dict) -> tuple[str, str]:
    """Return (accession, primary_doc_url) for a search hit."""
    # _id format: "ACCESSION:FILENAME"
    _id = hit["_id"]
    accession, filename = _id.split(":", 1)
    cik = hit["_source"]["ciks"][0].lstrip("0")
    accession_clean = accession.replace("-", "")
    url = f"{EDGAR_BASE}/Archives/edgar/data/{cik}/{accession_clean}/{filename}"
    return accession, url


def parse_nport_p(xml_text: str) -> list[dict]:
    """Extract holdings from NPORT-P primary_doc.xml."""
    root = ET.fromstring(xml_text)
    rows = []
    for inv in root.findall(".//n:invstOrSec", NS):
        def t(tag: str) -> str:
            el = inv.find(f"n:{tag}", NS)
            return (el.text or "").strip() if el is not None else ""
        identifiers = inv.find("n:identifiers", NS)
        ticker = isin = ""
        if identifiers is not None:
            tk = identifiers.find("n:ticker", NS)
            if tk is not None:
                ticker = tk.attrib.get("value", "") or (tk.text or "")
            isn = identifiers.find("n:isin", NS)
            if isn is not None:
                isin = isn.attrib.get("value", "") or (isn.text or "")
        rows.append({
            "name": t("name"),
            "ticker": ticker.strip(),
            "isin": isin.strip(),
            "cusip": t("cusip"),
            "lei": t("lei"),
            "country": t("invCountry"),
            "asset_cat": t("assetCat"),
            "issuer_cat": t("issuerCat"),
            "shares": t("balance"),
            "value_usd": t("valUSD"),
            "weight_pct": t("pctVal"),
            "currency": t("curCd"),
        })
    return rows


def parse_ncsr_html(html_text: str) -> list[dict]:
    """Parse holdings from an N-CSR HTML schedule of investments. Best effort.

    iShares Trust N-CSR is a single mega-document covering ~50 ETFs. We need
    to locate the section for "iShares MSCI ACWI ETF" and extract its
    Schedule of Investments table.
    """
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        print("  ! N-CSR parsing requires beautifulsoup4 (pip install beautifulsoup4)")
        return []

    soup = BeautifulSoup(html_text, "html.parser")
    text = soup.get_text("\n", strip=True)

    # Locate ACWI section
    idx = text.lower().find("ishares msci acwi etf")
    if idx == -1:
        print("  ! could not locate 'iShares MSCI ACWI ETF' section in N-CSR")
        return []

    # PARSING N-CSR HTML reliably is hard — schedule of investments tables vary.
    # This stub returns empty; populate manually or extend as needed.
    print("  ! N-CSR HTML parsing not yet implemented (schedule formats vary)")
    print(f"    Section found at char {idx}; total doc length {len(text):,}")
    print("    TODO: implement table extraction for iShares MSCI ACWI ETF section")
    return []


def write_csv(rows: list[dict], out_path: Path) -> None:
    if not rows:
        return
    fieldnames = list(rows[0].keys())
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="year_from", type=int, default=2010)
    ap.add_argument("--to", dest="year_to", type=int, default=datetime.now().year - 1)
    ap.add_argument("--out", default="data/acwi", help="Output directory")
    ap.add_argument("--user-agent", default=os.environ.get("SEC_USER_AGENT"),
                    help="SEC requires a User-Agent with contact email. "
                         "Set SEC_USER_AGENT env var or pass --user-agent.")
    ap.add_argument("--overwrite", action="store_true",
                    help="Re-download even if output CSV already exists")
    args = ap.parse_args()

    if not args.user_agent or "@" not in args.user_agent:
        print("ERROR: SEC requires a User-Agent with a contact email.", file=sys.stderr)
        print("  Example: SEC_USER_AGENT='Jane Doe jane@example.com' python ...", file=sys.stderr)
        sys.exit(2)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    session = make_session(args.user_agent)

    print(f"iShares MSCI ACWI ETF — August year-end snapshots from SEC EDGAR")
    print(f"Range: {args.year_from} → {args.year_to}")
    print(f"Output: {out_dir.resolve()}\n")

    summary = []
    for year in range(args.year_from, args.year_to + 1):
        out_path = out_dir / f"{year}-08.csv"
        if out_path.exists() and not args.overwrite:
            print(f"[{year}] skip (exists: {out_path.name})")
            summary.append((year, "skip", str(out_path)))
            continue

        print(f"[{year}] searching SEC EDGAR for August {year} snapshot...")
        try:
            found = find_filing(session, year)
        except requests.HTTPError as e:
            print(f"  ! HTTP error: {e}")
            summary.append((year, "error", str(e)))
            continue

        if not found:
            print(f"  ! no filing found with period_of_report = {year}-08-31")
            summary.append((year, "missing", ""))
            continue

        form, hit = found
        accession, url = filing_url(hit)
        print(f"  found {form} (accession {accession})")
        print(f"  fetching {url}")
        try:
            content = get(session, url).text
        except requests.HTTPError as e:
            print(f"  ! download failed: {e}")
            summary.append((year, "error", str(e)))
            continue

        if form == "NPORT-P":
            rows = parse_nport_p(content)
        else:
            rows = parse_ncsr_html(content)

        if not rows:
            print(f"  ! no holdings parsed")
            summary.append((year, "parse-failed", form))
            continue

        write_csv(rows, out_path)
        print(f"  → wrote {out_path} ({len(rows)} holdings)")
        summary.append((year, "ok", f"{form} {len(rows)} rows"))

    # Final summary
    print("\n" + "=" * 60)
    print(f"{'Year':<6}{'Status':<14}{'Detail'}")
    print("-" * 60)
    for year, status, detail in summary:
        print(f"{year:<6}{status:<14}{detail}")
    n_ok = sum(1 for _, s, _ in summary if s == "ok")
    print("-" * 60)
    print(f"{n_ok}/{len(summary)} years downloaded successfully.")


if __name__ == "__main__":
    main()
