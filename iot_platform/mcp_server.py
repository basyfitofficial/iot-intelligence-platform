"""Local stdio only. Each registered function returns a typed envelope."""

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from .tools import TOOLS

server = FastMCP("Basin replay", log_level="ERROR")
for name, fn in TOOLS.items():
    server.add_tool(
        fn,
        name=name,
        annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False, destructiveHint=False),
        structured_output=True,
    )

if __name__ == "__main__":
    server.run(transport="stdio")
