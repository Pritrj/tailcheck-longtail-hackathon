"""One-line progress narration on stderr, so a run can be watched live.

Set TAILCHECK_QUIET=1 to silence it. The report itself is unaffected: this is
only the human-readable trace of what the agent is doing while it works.
"""
from __future__ import annotations

import os
import sys
import time

_T0 = time.time()
_ENABLED = os.environ.get("TAILCHECK_QUIET", "") in ("", "0", "false")


def say(kind: str, msg: str) -> None:
    if not _ENABLED:
        return
    sys.stderr.write("[%5.1fs] %-6s %s\n" % (time.time() - _T0, kind, msg))
    sys.stderr.flush()


def short(url: str, width: int = 88) -> str:
    u = url.split("://", 1)[-1]
    return u if len(u) <= width else u[: width - 1] + "…"
