"""
ANBIMA Feed API client — OAuth2 authentication + Fund endpoints (RCVM 175 v2).

Setup:
  1. Register at https://developers.anbima.com.br
  2. Create an APP to get client_id and client_secret
  3. Set environment variables:
       export ANBIMA_CLIENT_ID="your_client_id"
       export ANBIMA_CLIENT_SECRET="your_client_secret"
  4. (Optional) For sandbox testing:
       export ANBIMA_SANDBOX="1"
"""

import os
import time
import base64
import requests

PROD_BASE = "https://api.anbima.com.br"
SANDBOX_BASE = "https://api-sandbox.anbima.com.br"

TOKEN_PATH = "/oauth/access-token"
FUNDS_V2_PATH = "/feed/fundos/v2/fundos"


class AnbimaClient:
    def __init__(self, client_id=None, client_secret=None, sandbox=None):
        self.client_id = client_id or os.environ.get("ANBIMA_CLIENT_ID", "")
        self.client_secret = client_secret or os.environ.get("ANBIMA_CLIENT_SECRET", "")
        if sandbox is None:
            sandbox = os.environ.get("ANBIMA_SANDBOX", "0") == "1"
        self.base_url = SANDBOX_BASE if sandbox else PROD_BASE
        self._token = None
        self._token_expires = 0

    # ── Authentication ──────────────────────────────────────────────────
    def _authenticate(self):
        """Exchange client credentials for an OAuth2 access token."""
        creds = base64.b64encode(
            f"{self.client_id}:{self.client_secret}".encode()
        ).decode()
        resp = requests.post(
            f"{self.base_url}{TOKEN_PATH}",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Basic {creds}",
            },
            json={"grant_type": "client_credentials"},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        self._token = data["access_token"]
        # Token typically expires in 3600s; refresh a bit early
        expires_in = int(data.get("expires_in", 3600))
        self._token_expires = time.time() + expires_in - 60

    def _get_token(self):
        if not self._token or time.time() >= self._token_expires:
            self._authenticate()
        return self._token

    def _headers(self):
        return {"Authorization": f"Bearer {self._get_token()}"}

    # ── Fund list ───────────────────────────────────────────────────────
    def list_funds(self, page=1, size=1000):
        """List funds (paginated, max 1000 per page)."""
        resp = requests.get(
            f"{self.base_url}{FUNDS_V2_PATH}",
            headers=self._headers(),
            params={"page": page, "size": size},
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    # ── Fund detail ─────────────────────────────────────────────────────
    def get_fund(self, code):
        """Get full details of a fund/class/subclass by its ANBIMA code."""
        resp = requests.get(
            f"{self.base_url}{FUNDS_V2_PATH}/{code}",
            headers=self._headers(),
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    # ── Historical series (PL + cota) ───────────────────────────────────
    def get_history(self, code, start_date=None, end_date=None):
        """
        Get historical series (PL and cota) for a fund class/subclass.

        Params:
            code: ANBIMA class or subclass code
            start_date: 'YYYY-MM-DD' (optional, default: 5 years ago)
            end_date: 'YYYY-MM-DD' (optional, default: today)

        Note: max period per query is 5 years (60 months).
        """
        params = {}
        if start_date:
            params["data_inicio"] = start_date
        if end_date:
            params["data_fim"] = end_date
        resp = requests.get(
            f"{self.base_url}{FUNDS_V2_PATH}/{code}/serie-historica",
            headers=self._headers(),
            params=params,
            timeout=60,
        )
        resp.raise_for_status()
        return resp.json()

    # ── Fund change history ─────────────────────────────────────────────
    def get_changes(self, code):
        """Get cadastral change history of a fund."""
        resp = requests.get(
            f"{self.base_url}{FUNDS_V2_PATH}/{code}/historico-alteracoes",
            headers=self._headers(),
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    # ── Search by CNPJ ──────────────────────────────────────────────────
    def search_by_cnpj(self, cnpj):
        """
        Search for a fund by its CNPJ.
        The ANBIMA API uses its own internal codes, so we list funds
        and filter by CNPJ to find the matching code.
        """
        cnpj_clean = cnpj.replace(".", "").replace("/", "").replace("-", "").strip()
        page = 1
        while True:
            data = self.list_funds(page=page)
            funds = data.get("fundos", data.get("content", []))
            if not funds:
                break
            for fund in funds:
                fund_cnpj = str(fund.get("cnpj_classe", fund.get("cnpj", ""))).replace(".", "").replace("/", "").replace("-", "")
                if fund_cnpj == cnpj_clean:
                    return fund
            total = data.get("total", data.get("totalElements", 0))
            if page * 1000 >= total:
                break
            page += 1
        return None
