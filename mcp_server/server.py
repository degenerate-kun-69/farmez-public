"""
MCP Server for Farm EZ Agricultural Advisory
=============================================
Exposes all fertilizer advisory tools via Model Context Protocol.
Run with: python -m mcp_server.server
"""
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from mcp.server.fastmcp import FastMCP

from mcp_server.tools import MCP_TOOLS, TOOL_HANDLERS


# Create MCP server using FastMCP (MCP 1.30.0 API)
mcp = FastMCP(
    name="farm-ez-advisory",
    instructions=(
        "This server provides tools for agricultural fertilizer advisory. "
        "Use the tools to get weather data, compute nutrient deficiencies, "
        "select fertilizers, calculate quantities, and generate advisories."
    )
)


# Add all tools using @mcp.tool() decorator
for tool_def in MCP_TOOLS:
    tool_name = tool_def.name
    handler = TOOL_HANDLERS.get(tool_name)

    if handler:
        # Create a wrapper that matches the tool's input schema
        mcp.add_tool(
            handler,
            name=tool_name,
            description=tool_def.description,
        )


def main():
    """Run the MCP server over stdio."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()