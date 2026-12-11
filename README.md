# Tailcheck

**A due-diligence agent for long-tail Solana tokens, where every number in the memo carries the request that produced it.**

Long Tail hackathon (CoinGecko API x Superteam), AI Agents track. Built from scratch starting 11 December 2026.

Long-tail tokens are where people get hurt: a live mint authority, a wallet holding 60% of supply, or a pool so thin that a $2k sell moves the price. Public dashboards show some of this, but they rarely tell you which figure came from where, and they go silent when a source fails. Tailcheck runs a fixed set of checks, applies explicit thresholds, and writes a memo that footnotes every figure to the exact API call behind it, plus a coverage table that says what it could not check and why.

## How it works

```
plan  -> resolve the token (ticker or mint address) to a Solana mint
act   -> call CoinGecko and Solana RPC through a traced, cached client
observe -> assemble a snapshot: market data, price history, mint authorities, holder concentration, liquidity
decide -> apply threshold rules, each returning a severity and the figure that fired it
write -> Markdown + standalone HTML memo, verdict, rule table, coverage table, sources table
```

The trace is not a log bolted on afterwards: the report's footnote numbers *are* trace rows, so a reader can jump from a claim to the URL and fetch time that produced it.

Rules that can fire: `mint-authority-live`, `freeze-authority-live`, `holder-concentration`, `single-holder`, `liquidity-depth`, `market-cap-to-liquidity`, `trading-turnover`, `dead-market`, `ath-drawdown`, `price-drawdown-30d`, `price-history-thin`, `supply-data-missing`. Any high-severity rule gives AVOID; two or more medium rules give CAUTION; otherwise PASS. Thresholds live in `tailcheck/policy.py` and are readable in one screen.

Two thresholds are worth explaining, because they are the ones a reader is most likely to argue with. Holder concentration turns medium at 50% in the top ten and high at 70%: on Solana those ten accounts normally include pools and exchange hot wallets, so a lower bar fires on almost every token and tells nobody anything. Market cap to pool depth turns medium at 50x and high at 250x: past that, a modest sell moves the price against you.

## Setup

Python 3.10+. No third-party packages.

```bash
git clone <repo>            # or unzip
cd longtail-dd
cp .env.example .env        # add COINGECKO_API_KEY (leave blank to use the public endpoint)
./run.sh BONK               # or a mint address
```

Outputs land in `reports/`: `<coin>-<timestamp>.md`, `.html` and `.trace.json`.

## How CoinGecko API is used

- `GET /search?query=` to resolve a ticker to a coin id, then `GET /coins/{id}` to confirm the coin has a Solana platform and get the mint address. CoinGecko keeps superseded duplicates around (SLERF has a live listing and an `[OLD]` one with a stale price), so the resolver skips listings marked `[OLD]` and prefers the better-ranked of the rest, and says in the memo that it did.
- `GET /coins/{platform}/contract/{address}` for metadata and market data (price, market cap, 24h volume, supply).
- `GET /coins/{id}/market_chart?days=30` for the price series behind the 30-day change and peak-to-trough drawdown.
- `GET /onchain/networks/solana/tokens/{address}` (Analyst plan) for pool liquidity, `total_reserve_in_usd`, which feeds the `liquidity-depth` and `market-cap-to-liquidity` rules.
- `GET /onchain/networks/solana/tokens/{address}/top_holders` (Analyst plan) for the ranked holders and their share of supply, which feeds `holder-concentration` and `single-holder`.

The client picks the Pro base URL and `x-cg-pro-api-key` header when `COINGECKO_API_KEY` is set, otherwise the public demo endpoint. Responses are cached on disk for 30 minutes and retried with exponential backoff on 429/5xx; every attempt, including cached hits, is a trace row. CoinGecko data is attributed in the report footer and in every source row.

## How Solana is used

Direct JSON-RPC against a Solana endpoint (`SOLANA_RPC_URL`, default public mainnet):

- `getAccountInfo` (jsonParsed) on the mint: `mintAuthority`, `freezeAuthority`, supply, decimals, owner program.
- `getTokenLargestAccounts`: the 10 largest token accounts, used for concentration when the CoinGecko holder call is unavailable.
- `getTokenSupply`: the denominator for concentration shares on that fallback path.

That is the on-chain evidence: who can still mint, who can freeze holders, and how concentrated the supply is right now. No wallet, no signing, no transactions.

## What was built during the hackathon

All of it, from 11 December 2026: the traced HTTP client, the CoinGecko and Solana clients, the policy, the renderer, the CLI and the README. No pre-existing project was extended.

## Demo

- `docs/tailcheck-demo.mp4`: 1 min 50 s, built from two real runs (`./run.sh BONK`, `./run.sh SLERF`) and the two HTML memos those runs wrote. Silences are compressed 4x where marked; nothing else is staged. No voice-over, captions carry it.
- `docs/screenshot-report.png`: the generated HTML memo for BONK (real run, 11 Dec 2026).
- `docs/screenshot-caution.png`: the same memo for SLERF, where liquidity-depth and trading-turnover fire and the verdict is CAUTION.
- `docs/screenshot-run.png`: the CLI narrating a real run, including the holder-concentration retries and the honest skip line.
- `docs/demo-script.md`: the shot list the video follows.

While a run is in progress the CLI narrates what it is doing on stderr (`plan`, `call`, `ok`, `obs`, `retry`, `skip`, `decide`), so you can watch it work instead of staring at a blank terminal. Set `TAILCHECK_QUIET=1` to silence it; the report is unaffected.

## Limits, stated plainly

- The public CoinGecko endpoint throttles hard; without an Analyst key the memo marks pool liquidity as uncovered instead of estimating it.
- Holder concentration comes from CoinGecko's onchain top_holders endpoint. If that call fails, the tool falls back to `getTokenLargestAccounts` on the Solana RPC, which the free public endpoint rate-limits hard; if both fail the coverage table says "unavailable", the concentration rules stay silent, and the memo says so. It never guesses.
- The holder figures are wallets, not people: one owner with several wallets is counted as several. The report calls them wallets rather than whales for that reason.
- No social, team or contract-audit checks. A PASS means "no rule fired on the data that was checked", not "this token is safe".

## Licence

MIT, for this hackathon entry only. See `LICENSE`.
