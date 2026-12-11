"""Minimal Solana JSON-RPC client: mint authorities, supply, largest holders."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

from .progress import say

RPC_URL = os.environ.get("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")


def rpc(method: str, params: list, trace=None, attempts: int = 3):
    """JSON-RPC call with backoff; the public endpoint rate-limits aggressively."""
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    delay = 2.0
    last = ""
    for attempt in range(1, attempts + 1):
        if attempt == 1:
            say("rpc", "%s on the public endpoint" % method)
        req = urllib.request.Request(
            RPC_URL, data=payload, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                body = json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            last = f"HTTP {exc.code}"
            say("retry", "HTTP %d on attempt %d/%d, backing off %.0fs" % (exc.code, attempt, attempts, delay))
            if trace is not None:
                trace.add(url=RPC_URL, method=method, status=exc.code, cached=False, attempt=attempt)
            time.sleep(delay)
            delay *= 2
            continue
        if trace is not None:
            trace.add(url=RPC_URL, method=method, params=params, status=200, cached=False, attempt=attempt)
        say("ok", "%s returned" % method)
        if "error" in body:
            raise RuntimeError(f"{method}: {body['error']}")
        return body["result"]
    raise RuntimeError(f"{method} failed after {attempts} attempts ({last})")


def mint_info(address: str, trace=None) -> dict:
    res = rpc("getAccountInfo", [address, {"encoding": "jsonParsed"}], trace)
    value = res.get("value") or {}
    data = value.get("data") or {}
    info = (data.get("parsed") or {}).get("info") or {}
    return {
        "mint_authority": info.get("mintAuthority"),
        "freeze_authority": info.get("freezeAuthority"),
        "supply": info.get("supply"),
        "decimals": info.get("decimals"),
        "owner_program": value.get("owner"),
    }


def largest_holders(address: str, trace=None) -> dict:
    res = rpc("getTokenLargestAccounts", [address], trace)
    rows = []
    for item in res.get("value", []) or []:
        rows.append({"address": item.get("address"), "amount": float(item.get("uiAmountString") or 0)})
    rows.sort(key=lambda r: r["amount"], reverse=True)
    return {"holders": rows}


def supply(address: str, trace=None) -> float:
    res = rpc("getTokenSupply", [address], trace)
    return float((res.get("value") or {}).get("uiAmountString") or 0)
