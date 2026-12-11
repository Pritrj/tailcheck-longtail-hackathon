"""The agent's decision policy: which checks to run, and what the numbers mean.

Rules are explicit and threshold-based so a reader can see exactly why a
verdict fired. Nothing here invents a value: every rule reads a figure that
came from a traced API call.
"""
from __future__ import annotations

HIGH, MEDIUM = "high", "medium"


def pct(x):
    return None if x is None else round(x * 100, 2)


def evaluate(snapshot: dict) -> list[dict]:
    """Return the rules that fired, each with the observed value and its source key."""
    fired = []
    sol = snapshot.get("solana") or {}
    md = snapshot.get("market_data") or {}
    conc = snapshot.get("concentration") or {}
    liq = snapshot.get("liquidity") or {}

    if sol.get("mint_authority"):
        fired.append(dict(rule="mint-authority-live", severity=HIGH,
                          observed=f"mint authority {sol['mint_authority']} can still mint new supply",
                          source="solana"))
    else:
        fired.append(dict(rule="mint-authority-renounced", severity="info",
                          observed="no mint authority on the mint account",
                          source="solana"))

    if sol.get("freeze_authority"):
        fired.append(dict(rule="freeze-authority-live", severity=MEDIUM,
                          observed=f"freeze authority {sol['freeze_authority']} can freeze holder accounts",
                          source="solana"))

    top10 = conc.get("top10_share")
    if top10 is not None:
        # On Solana the ten largest token accounts normally include pools and
        # exchange hot wallets, so a low bar here would fire on every token and
        # tell a reader nothing. 50% is where a handful of accounts can move the
        # market; 70% is where they are the market.
        sev = HIGH if top10 >= 0.7 else (MEDIUM if top10 >= 0.5 else "info")
        unit = (conc.get("unit") or "holder") + "s"
        fired.append(dict(rule="holder-concentration", severity=sev,
                          observed=f"top 10 {unit} hold {pct(top10)}% of supply",
                          source="solana"))

    biggest = conc.get("largest_share")
    if biggest is not None and biggest >= 0.25:
        fired.append(dict(rule="single-holder", severity=HIGH,
                          observed=f"largest single {(conc.get('unit') or 'holder')} holds {pct(biggest)}% of supply",
                          source="solana"))

    reserve = liq.get("reserve_in_usd")
    if reserve is not None:
        sev = HIGH if reserve < 50_000 else (MEDIUM if reserve < 250_000 else "info")
        fired.append(dict(rule="liquidity-depth", severity=sev,
                          observed=f"${reserve:,.0f} of pool liquidity",
                          source="onchain"))

    mcap = md.get("market_cap_usd")
    vol = md.get("volume_24h_usd")
    if mcap and vol is not None:
        ratio = vol / mcap
        sev = MEDIUM if ratio < 0.01 else "info"
        fired.append(dict(rule="trading-turnover", severity=sev,
                          observed=f"24h volume is {pct(ratio)}% of market cap",
                          source="coingecko"))

    supply = md.get("circulating_supply")
    if not supply:
        fired.append(dict(rule="supply-data-missing", severity=MEDIUM,
                          observed="CoinGecko reports no circulating supply, so float and concentration cannot be judged",
                          source="coingecko"))

    points = snapshot.get("history_points")
    if points is not None and points < 7:
        fired.append(dict(rule="price-history-thin", severity=MEDIUM,
                          observed=f"only {points} daily price points available in the window",
                          source="coingecko_chart"))

    if mcap and reserve:
        ratio = mcap / reserve
        sev = HIGH if ratio >= 250 else (MEDIUM if ratio >= 50 else "info")
        fired.append(dict(rule="market-cap-to-liquidity", severity=sev,
                          observed=f"market cap is {ratio:,.0f}x the ${reserve:,.0f} of pool liquidity",
                          source="onchain"))

    if vol is not None and vol < 1_000:
        fired.append(dict(rule="dead-market", severity=MEDIUM,
                          observed=f"${vol:,.0f} of 24h volume: effectively untradeable",
                          source="coingecko"))

    ath_chg = md.get("ath_change_pct")
    if ath_chg is not None and ath_chg <= -99:
        fired.append(dict(rule="ath-drawdown", severity=MEDIUM,
                          observed=f"trading {abs(ath_chg):.1f}% below its all-time high",
                          source="coingecko"))

    dd = snapshot.get("drawdown_30d")
    if dd is not None and dd >= 0.6:
        fired.append(dict(rule="price-drawdown-30d", severity=MEDIUM,
                          observed=f"peak-to-trough fall of {pct(dd)}% over {snapshot.get('days', 30)} days",
                          source="coingecko"))
    return fired


def verdict(fired: list[dict]) -> tuple[str, str]:
    highs = [f for f in fired if f["severity"] == HIGH]
    mediums = [f for f in fired if f["severity"] == MEDIUM]
    if highs:
        return "AVOID", f"{len(highs)} high-severity rule(s) fired: " + ", ".join(f["rule"] for f in highs)
    if len(mediums) >= 2:
        return "CAUTION", f"{len(mediums)} medium-severity rules fired: " + ", ".join(f["rule"] for f in mediums)
    return "PASS", "no high-severity rule fired and fewer than two medium ones"


def next_probes(snapshot: dict) -> list[str]:
    """Second-pass checks the agent adds after seeing the first snapshot."""
    probes = []
    if not snapshot.get("liquidity"):
        probes.append("onchain-pools")
    if ((snapshot.get("concentration") or {}).get("top10_share") or 0) >= 0.3:
        probes.append("holder-account-audit")
    return probes
