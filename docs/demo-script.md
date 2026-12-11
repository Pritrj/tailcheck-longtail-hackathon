# Demo video (recorded: docs/tailcheck-demo.mp4, 1 min 50 s)

Aim: a judge should believe one real run before they run it themselves.

1. **0:00-0:20 - the problem.** One line: long-tail tokens are where a live mint authority or a 60% holder hurts you, and dashboards don't say which figure came from where. Show the empty `reports/` folder.
2. **0:20-0:40 - the input.** Terminal: `./run.sh BONK`. Show the token resolving to a mint address.
3. **0:40-1:20 - the checks.** Scroll the run output: market data, price history, mint authorities from Solana RPC, holder concentration. Point at the coverage table: what was checked, and the one check that was refused without a key.
4. **1:20-2:00 - the memo.** Open `reports/<coin>-<ts>.html`. Verdict badge, snapshot table, and the footnote numbers. Click a footnote: it lands on the exact URL and fetch time. That is the whole thesis.
5. **2:00-2:30 - the rules.** Open `tailcheck/policy.py`, show that a threshold and its severity are one line each, and that the verdict is derived, not asserted.
6. **2:30-3:00 - the contrast.** Run a riskier token (one with a live mint authority or heavy concentration) and show AVOID with the rule that fired. Close on the coverage table again: the agent says what it did not check.

Recording notes: terminal at 14pt, no face, no voice-over needed (captions), 1080p. Keep the CLI's real latency in shot: the retries are part of the story about honest coverage.
