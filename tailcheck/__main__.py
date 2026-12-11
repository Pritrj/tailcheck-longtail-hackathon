"""Tailcheck: a due-diligence agent for long-tail Solana tokens.

Plan -> act -> observe -> decide -> write a memo where every figure carries
the request that produced it. Run:  python -m tailcheck <ticker-or-mint> [--days 30]
"""
from __future__ import annotations

import argparse
import os
import re
import time

from . import policy, render, solana
from .progress import say
from .cg import CoinGecko
from .http import HttpClient, Trace

ADDRESS_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


def iso_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def drawdown(prices):
    peak, worst = 0.0, 0.0
    for _, price in prices:
        peak = max(peak, price)
        if peak > 0:
            worst = max(worst, (peak - price) / peak)
    return worst or None


def main() -> int:
    ap = argparse.ArgumentParser(prog="tailcheck")
    ap.add_argument("token", help="Solana token symbol (BONK) or mint address")
    ap.add_argument("--days", type=int, default=30, help="price history window")
    ap.add_argument("--out", default="reports", help="output directory")
    args = ap.parse_args()

    trace = Trace()
    http = HttpClient(trace)
    cg = CoinGecko(http)
    plan = []
    coverage = []
    cite_of = {}

    query = args.token.strip()
    say("plan", "resolve '%s' to a Solana token, then probe what decides whether it is safe to touch" % query)
    plan.append(f"Resolve input '{query}' to a Solana token.")
    if ADDRESS_RE.match(query):
        data = cg.coin_by_contract(query)
        cite_of["coingecko"] = trace.rows[-1]["n"]
        address = query
        coin_id = data.get("id")
        plan.append(f"Input was a mint address; read metadata and market data for coin id '{coin_id}'.")
    else:
        search = cg.search(query)
        found = search.get("coins", [])
        exact = [c for c in found if c.get("symbol", "").upper() == query.upper()]
        candidates = exact + [c for c in found if c not in exact]
        if not candidates:
            raise SystemExit(f"No CoinGecko coin matched '{query}'.")
        # CoinGecko keeps superseded duplicates around, marked "[OLD]" in the name
        # (SLERF is a live example). Prefer the listing that is still current, and
        # among those the better-ranked one; say so when a listing is skipped.
        def superseded(c):
            name = (c.get("name") or "").lower()
            return "[old]" in name or "(old)" in name

        fresh = [c for c in candidates if not superseded(c)]
        skipped = [c for c in candidates if superseded(c)]
        if skipped and fresh:
            plan.append("Skipped superseded listing(s) CoinGecko marks [OLD]: "
                        + ", ".join(c["id"] for c in skipped) + ".")
            say("plan", "skipping superseded listing(s): " + ", ".join(c["id"] for c in skipped))
        candidates = fresh or candidates
        candidates.sort(key=lambda c: (c.get("market_cap_rank") is None, c.get("market_cap_rank") or 10 ** 9))
        data, address, coin_id = None, None, None
        for cand in candidates[:4]:
            detail = cg.coin(cand["id"])
            address = (detail.get("platforms") or {}).get("solana")
            if address:
                data, coin_id = detail, cand["id"]
                plan.append(f"Search matched '{coin_id}' on Solana at {address}.")
                say("plan", "matched %s on Solana at %s" % (coin_id, address))
                break
        if not data:
            raise SystemExit(f"'{query}' matched coins but none of them is on Solana.")
        cite_of["coingecko"] = trace.rows[-1]["n"]

    md = data.get("market_data") or {}
    snapshot = [
        dict(label="Name / symbol", value=f"{data.get('name')} ({str(data.get('symbol','')).upper()})", cite=cite_of["coingecko"]),
        dict(label="Mint address", value=address, cite=cite_of["coingecko"]),
        dict(label="Price (USD)", value=render.money((md.get("current_price") or {}).get("usd")), cite=cite_of["coingecko"]),
        dict(label="Market cap", value=render.money((md.get("market_cap") or {}).get("usd")), cite=cite_of["coingecko"]),
        dict(label="24h volume", value=render.money((md.get("total_volume") or {}).get("usd")), cite=cite_of["coingecko"]),
        dict(label="Circulating supply", value=f"{(md.get('circulating_supply') or 0):,.0f}", cite=cite_of["coingecko"]),
    ]

    dd = None
    history_points = None
    say("probe", "price history, %d days" % args.days)
    try:
        chart = cg.market_chart(coin_id, args.days)
        cite_of["coingecko_chart"] = trace.rows[-1]["n"]
        prices = chart.get("prices") or []
        change = None
        if len(prices) > 1 and prices[0][1]:
            change = (prices[-1][1] - prices[0][1]) / prices[0][1]
        dd = drawdown(prices)
        history_points = len(prices)
        snapshot.append(dict(label=f"{args.days}d price change", value=f"{change*100:+.1f}%" if change is not None else "n/a", cite=cite_of["coingecko_chart"]))
        snapshot.append(dict(label=f"{args.days}d peak-to-trough", value=f"{dd*100:.1f}%" if dd is not None else "n/a", cite=cite_of["coingecko_chart"]))
        coverage.append(dict(check="price history", status="ok", note=f"{len(prices)} daily points from CoinGecko market_chart"))
        say("obs", "%d daily points, %dd change %s, peak-to-trough %s"
            % (len(prices), args.days,
               ("%+.1f%%" % (change * 100)) if change is not None else "n/a",
               ("%.1f%%" % (dd * 100)) if dd is not None else "n/a"))
    except Exception as exc:
        coverage.append(dict(check="price history", status="unavailable", note=str(exc)[:120]))

    mint, top10, largest = {}, None, None
    say("probe", "mint and freeze authority on the mint account")
    try:
        mint = solana.mint_info(address, trace)
        cite_of["solana"] = trace.rows[-1]["n"]
        snapshot.append(dict(label="Mint authority", value=mint.get("mint_authority") or "renounced (none)", cite=cite_of["solana"]))
        snapshot.append(dict(label="Freeze authority", value=mint.get("freeze_authority") or "renounced (none)", cite=cite_of["solana"]))
        coverage.append(dict(check="mint authorities", status="ok", note="getAccountInfo jsonParsed on the mint account"))
        say("obs", "mint authority %s, freeze authority %s"
            % (mint.get("mint_authority") or "renounced", mint.get("freeze_authority") or "renounced"))
    except Exception as exc:
        coverage.append(dict(check="mint authorities", status="unavailable", note=str(exc)[:120]))
    say("probe", "holder concentration, largest holders against total supply")
    holders_done = False
    holder_source = "wallet"
    try:
        th = cg.top_holders(address)
        rows = ((th.get("data") or {}).get("attributes") or {}).get("holders") or []
        shares = [float(r.get("percentage") or 0) / 100.0 for r in rows if r.get("percentage") is not None]
        if shares:
            top10 = sum(shares[:10])
            largest = shares[0]
            cite_of["holders"] = trace.rows[-1]["n"]
            snapshot.append(dict(label="Top 10 holders hold", value=f"{top10*100:.2f}% of supply", cite=cite_of["holders"]))
            snapshot.append(dict(label="Largest holder holds", value=f"{largest*100:.2f}% of supply", cite=cite_of["holders"]))
            coverage.append(dict(check="holder concentration", status="ok",
                                 note=f"CoinGecko onchain top_holders endpoint, {len(shares)} holders ranked"))
            say("obs", "top 10 holders hold %.2f%%, largest %.2f%%" % (top10 * 100, largest * 100))
            holders_done = True
    except Exception as exc:
        say("retry", "CoinGecko top_holders unavailable (%s), falling back to Solana RPC" % str(exc)[:60])
    if not holders_done:
        try:
            holders = solana.largest_holders(address, trace)
            total = float(mint["supply"]) / (10 ** int(mint["decimals"] or 0)) if mint.get("supply") else solana.supply(address, trace)
            amounts = [h["amount"] for h in holders["holders"]]
            top10 = sum(amounts[:10]) / total if total else None
            largest = amounts[0] / total if total else None
            cite_of["solana_holders"] = trace.rows[-1]["n"]
            snapshot.append(dict(label="Top 10 accounts hold", value=f"{top10*100:.2f}% of supply" if top10 is not None else "n/a", cite=cite_of["solana_holders"]))
            snapshot.append(dict(label="Largest account holds", value=f"{largest*100:.2f}% of supply" if largest is not None else "n/a", cite=cite_of["solana_holders"]))
            coverage.append(dict(check="holder concentration", status="ok", note="getTokenLargestAccounts against getTokenSupply"))
            holder_source = "token account"
            say("obs", "top 10 accounts hold %s, largest %s"
                % (("%.2f%%" % (top10 * 100)) if top10 is not None else "n/a",
                   ("%.2f%%" % (largest * 100)) if largest is not None else "n/a"))
        except Exception as exc:
            coverage.append(dict(check="holder concentration", status="unavailable", note=str(exc)[:120]))
            say("skip", "holder concentration unavailable (%s) - recorded as uncovered, not guessed" % str(exc)[:70])

    liq = {}
    say("probe", "pool liquidity on the onchain tokens endpoint")
    try:
        oc = cg.onchain_token(address)
        attrs = ((oc.get("data") or {}).get("attributes") or {})
        reserve = attrs.get("total_reserve_in_usd")
        if reserve is not None:
            liq = {"reserve_in_usd": float(reserve)}
            cite_of["onchain"] = trace.rows[-1]["n"]
            snapshot.append(dict(label="Pool liquidity", value=render.money(liq["reserve_in_usd"]), cite=cite_of["onchain"]))
            coverage.append(dict(check="pool liquidity", status="ok", note="CoinGecko onchain tokens endpoint (total_reserve_in_usd)"))
            say("obs", "pool liquidity %s" % render.money(liq["reserve_in_usd"]))
        else:
            coverage.append(dict(check="pool liquidity", status="empty", note="onchain endpoint returned no reserve figure"))
    except Exception as exc:
        coverage.append(dict(check="pool liquidity", status="unavailable",
                             note="onchain endpoint needs a CoinGecko Analyst key: " + str(exc)[:90]))

    snap = {
        "solana": mint,
        "market_data": {
            "market_cap_usd": (md.get("market_cap") or {}).get("usd"),
            "volume_24h_usd": (md.get("total_volume") or {}).get("usd"),
            "circulating_supply": md.get("circulating_supply"),
            "ath_change_pct": (md.get("ath_change_percentage") or {}).get("usd"),
        },
        "concentration": {"top10_share": top10, "largest_share": largest, "unit": holder_source},
        "liquidity": liq,
        "drawdown_30d": dd,
        "history_points": history_points,
        "days": args.days,
    }

    fired = policy.evaluate(snap)
    verdict, reason = policy.verdict(fired)
    say("decide", "%d rule(s) fired, verdict %s" % (len(fired), verdict))
    probes = policy.next_probes(snap)
    plan.append(f"Ran {len(fired)} rules against the snapshot; verdict {verdict}.")
    if probes:
        plan.append("Second-pass probes requested by the policy: " + ", ".join(probes) + ".")
    if not cite_of.get("onchain"):
        plan.append("Liquidity probe uncovered: the onchain endpoint refused without a key, so depth is reported as uncovered rather than assumed.")

    rep = dict(
        token=dict(name=data.get("name"), symbol=str(data.get("symbol", "")).upper(), address=address, coingecko_id=coin_id),
        generated_at=iso_now(),
        verdict=verdict,
        verdict_reason=reason,
        snapshot=snapshot,
        fired=fired,
        plan=plan,
        coverage=coverage,
        sources=[dict(n=r["n"], what=("Solana RPC " + r.get("method", "")) if r.get("method") else "CoinGecko API", url=r["url"], at=r["at"]) for r in trace.rows],
        cite_of=cite_of,
    )

    os.makedirs(args.out, exist_ok=True)
    stem = os.path.join(args.out, f"{coin_id}-{time.strftime('%Y%m%d-%H%M')}")
    with open(stem + ".md", "w", encoding="utf-8") as fh:
        fh.write(render.markdown(rep))
    with open(stem + ".html", "w", encoding="utf-8") as fh:
        fh.write(render.page(rep))
    trace.write(stem + ".trace.json")

    say("write", "memo, html and call trace in %s/" % args.out)
    print(f"verdict: {verdict} ({reason})")
    print(f"report: {stem}.md")
    print(f"html:   {stem}.html")
    print(f"trace:  {stem}.trace.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
