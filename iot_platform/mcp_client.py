import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from .contracts import Request
from .service import analyze
from .tools import TOOLS


async def exchange():
    params = StdioServerParameters(command=sys.executable, args=["-m", "iot_platform.mcp_server"])
    async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as session:
        init = await session.initialize()
        listed = await session.list_tools()
        names = sorted(t.name for t in listed.tools)
        if names != sorted(TOOLS):
            raise ValueError("Unexpected tools")
        transcript = {
            "transport": "MCP stdio",
            "initialize": {"server": init.serverInfo.name, "protocol": init.protocolVersion},
            "list_tools": names,
            "calls": [],
        }

        async def call(name, args):
            inputs = {"request": args.model_dump(mode="json")}
            reply = await session.call_tool(name, inputs)
            if reply.isError:
                raise RuntimeError("Rejected")
            result = TOOLS[name].__annotations__["return"].model_validate(reply.structuredContent)
            records = next(iter(dict(result).values()))
            ids = [r.event_id if hasattr(r, "event_id") else r.id for r in records]
            transcript["calls"].append(dict(tool=name, arguments=inputs, ids=ids, validated=True))
            return result

        run = await analyze(Request(), client=call)
        invalid = await session.call_tool(
            "get_device_window", {"request": {"device": "P-099", "hours": 900}}
        )
        transcript["invalid_rejected"] = invalid.isError
        transcript["priority"] = run.decision.priority
        return run, transcript


if __name__ == "__main__":
    print(json.dumps(asyncio.run(exchange())[1], indent=2))
