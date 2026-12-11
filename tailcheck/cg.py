"""CoinGecko API client (public demo endpoint by default, Pro/Analyst when a key is set)."""
from __future__ import annotations

import os

from .http import HttpClient

PUBLIC = "https://api.coingecko.com/api/v3"
PRO = "https://pro-api.coingecko.com/api/v3"

COMMON = "localization=false&tickers=false&market_data=true&community_data=false&developer_data=false&sparkline=false"


class CoinGecko:
    def __init__(self, http: HttpClient, api_key: str | None = None):
        self.http = http
        self.key = api_key or os.environ.get("COINGECKO_API_KEY") or None
        self.base = PRO if self.key else PUBLIC
        self.plan = "Analyst (key)" if self.key else "public demo endpoint (no key)"

    def _headers(self) -> dict:
        if not self.key:
            return {}
        header = "x-cg-pro-api-key" if self.base == PRO else "x-cg-demo-api-key"
        return {header: self.key}

    def search(self, query: str) -> dict:
        return self.http.get_json(f"{self.base}/search?query={query}", self._headers())

    def coin_by_contract(self, address: str, platform: str = "solana") -> dict:
        url = f"{self.base}/coins/{platform}/contract/{address}?{COMMON}"
        return self.http.get_json(url, self._headers())

    def coin(self, coin_id: str) -> dict:
        return self.http.get_json(f"{self.base}/coins/{coin_id}?{COMMON}", self._headers())

    def market_chart(self, coin_id: str, days: int = 30) -> dict:
        url = f"{self.base}/coins/{coin_id}/market_chart?vs_currency=usd&days={days}&interval=daily"
        return self.http.get_json(url, self._headers())

    def top_holders(self, address: str) -> dict:
        """Top token accounts by holding. Analyst plan only; callers fall back to Solana RPC."""
        url = f"{self.base}/onchain/networks/solana/tokens/{address}/top_holders"
        return self.http.get_json(url, self._headers(), attempts=2)

    def onchain_token(self, address: str) -> dict:
        """Onchain pool/liquidity data. Analyst plan only; callers treat failure as no coverage."""
        url = f"{self.base}/onchain/networks/solana/tokens/{address}"
        return self.http.get_json(url, self._headers(), attempts=2)
