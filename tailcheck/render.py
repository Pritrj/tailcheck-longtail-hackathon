"""Render the memo as Markdown and as a self-contained HTML page."""
from __future__ import annotations

import html as _html


def money(v):
    if v is None:
        return "n/a"
    if v >= 1_000_000_000:
        return f"${v/1_000_000_000:,.2f}B"
    if v >= 1_000_000:
        return f"${v/1_000_000:,.2f}M"
    if v >= 1_000:
        return f"${v:,.0f}"
    if v >= 0.01:
        return f"${v:,.4f}"
    return f"${v:.8f}"


def markdown(rep: dict) -> str:
    out = []
    t = rep["token"]
    out.append(f"# Tailcheck memo: {t['name']} ({t['symbol']}) on Solana")
    out.append("")
    out.append(f"Generated {rep['generated_at']} by Tailcheck, a due-diligence agent that cites the call behind every figure.")
    out.append("")
    out.append(f"**Verdict: {rep['verdict']}** — {rep['verdict_reason']}")
    out.append("")
    out.append("## Snapshot")
    out.append("")
    out.append("| Field | Value | Source |")
    out.append("| --- | --- | --- |")
    for row in rep["snapshot"]:
        out.append(f"| {row['label']} | {row['value']} | [{row['cite']}] |")
    out.append("")
    out.append("## Rules that fired")
    out.append("")
    out.append("| Rule | Severity | Observed | Source |")
    out.append("| --- | --- | --- | --- |")
    for f in rep["fired"]:
        out.append(f"| {f['rule']} | {f['severity']} | {f['observed']} | [{rep['cite_of'].get(f['source'], '?')}] |")
    out.append("")
    out.append("## What the agent did")
    out.append("")
    for step in rep["plan"]:
        out.append(f"- {step}")
    out.append("")
    out.append("## Coverage")
    out.append("")
    out.append("| Check | Status | Note |")
    out.append("| --- | --- | --- |")
    for c in rep["coverage"]:
        out.append(f"| {c['check']} | {c['status']} | {c['note']} |")
    out.append("")
    out.append("## Sources")
    out.append("")
    out.append("| # | What | Request | Fetched |")
    out.append("| --- | --- | --- | --- |")
    for s in rep["sources"]:
        out.append(f"| {s['n']} | {s['what']} | `{s['url']}` | {s['at']} |")
    out.append("")
    out.append("_Every figure above comes from one of these requests. Nothing in this memo is estimated._")
    out.append("")
    return "\n".join(out)


CSS = """
body{font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;margin:0;background:#0d1117;color:#e6edf3}
main{max-width:860px;margin:0 auto;padding:48px 24px 96px}
h1{font-size:28px;margin:0 0 6px}
h2{font-size:18px;margin:36px 0 10px;border-bottom:1px solid #21262d;padding-bottom:6px}
.sub{color:#8b949e;font-size:14px}
.badge{display:inline-block;padding:6px 14px;border-radius:999px;font-weight:700;letter-spacing:.04em;margin:18px 0 4px}
.PASS{background:#0f3d24;color:#3fb950}.CAUTION{background:#3d310f;color:#d29922}.AVOID{background:#4a1113;color:#f85149}
table{width:100%;border-collapse:collapse;margin:8px 0 4px;font-size:14px}
th,td{text-align:left;padding:7px 10px;border-bottom:1px solid #21262d;vertical-align:top}
th{color:#8b949e;font-weight:600}
code{background:#161b22;padding:1px 5px;border-radius:4px;font-size:12px;word-break:break-all}
.high{color:#f85149;font-weight:600}.medium{color:#d29922;font-weight:600}.info{color:#8b949e}
a{color:#58a6ff;text-decoration:none}
footer{margin-top:40px;color:#8b949e;font-size:13px}
"""


def page(rep: dict) -> str:
    t = rep["token"]
    esc = _html.escape
    parts = [f"<!doctype html><html><head><meta charset='utf-8'><title>Tailcheck: {esc(t['symbol'])}</title><style>{CSS}</style></head><body><main>"]
    parts.append(f"<h1>Tailcheck memo: {esc(t['name'])} ({esc(t['symbol'])})</h1>")
    parts.append(f"<div class='sub'>Solana token {esc(t['address'])} · generated {esc(rep['generated_at'])} · every figure cites the call behind it</div>")
    parts.append(f"<div class='badge {rep['verdict']}'>{rep['verdict']}</div>")
    parts.append(f"<div class='sub'>{esc(rep['verdict_reason'])}</div>")

    parts.append("<h2>Snapshot</h2><table><tr><th>Field</th><th>Value</th><th>Source</th></tr>")
    for row in rep["snapshot"]:
        parts.append(f"<tr><td>{esc(row['label'])}</td><td>{esc(row['value'])}</td><td><a href='#{row['cite']}'>[{row['cite']}]</a></td></tr>")
    parts.append("</table>")

    parts.append("<h2>Rules that fired</h2><table><tr><th>Rule</th><th>Severity</th><th>Observed</th><th>Source</th></tr>")
    for f in rep["fired"]:
        parts.append(
            f"<tr><td>{esc(f['rule'])}</td><td class='{f['severity']}'>{f['severity']}</td>"
            f"<td>{esc(f['observed'])}</td><td><a href='#{rep['cite_of'].get(f['source'], '')}'>[{rep['cite_of'].get(f['source'], '?')}]</a></td></tr>"
        )
    parts.append("</table>")

    parts.append("<h2>What the agent did</h2><ul>")
    for step in rep["plan"]:
        parts.append(f"<li>{esc(step)}</li>")
    parts.append("</ul>")

    parts.append("<h2>Coverage</h2><table><tr><th>Check</th><th>Status</th><th>Note</th></tr>")
    for c in rep["coverage"]:
        parts.append(f"<tr><td>{esc(c['check'])}</td><td>{esc(c['status'])}</td><td>{esc(c['note'])}</td></tr>")
    parts.append("</table>")

    parts.append("<h2>Sources</h2><table><tr><th>#</th><th>What</th><th>Request</th><th>Fetched</th></tr>")
    for s in rep["sources"]:
        parts.append(f"<tr id='{s['n']}'><td>{s['n']}</td><td>{esc(s['what'])}</td><td><code>{esc(s['url'])}</code></td><td>{esc(s['at'])}</td></tr>")
    parts.append("</table>")
    parts.append("<footer>Nothing in this memo is estimated. Figures come from CoinGecko API and Solana RPC responses listed above; data by CoinGecko API.</footer>")
    parts.append("</main></body></html>")
    return "".join(parts)
