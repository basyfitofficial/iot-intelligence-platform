import asyncio
import json
import os

from iot_platform.contracts import DATA, Request
from iot_platform.mcp_client import exchange
from iot_platform.service import assess
from iot_platform.tools import TOOLS


def test_stdio():
    run, trace = asyncio.run(exchange())
    assert trace["initialize"]["protocol"]
    assert trace["invalid_rejected"]
    assert sorted(t["tool"] for t in trace["calls"]) == sorted(TOOLS)
    assert run.decision == assess(Request()).decision
    assert all(e.validated for e in run.trace if e.tool)
    if os.getenv("RECORD_MCP") == "1":
        (DATA / "mcp.json").write_text(json.dumps(trace, indent=2) + "\n")
