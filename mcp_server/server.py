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

from mcp.server import MCPServer
from mcp.types import Tool

from mcp_server.tools import MCP_TOOLS, TOOL_HANDLERS


# Create MCP server (using MCP 2.3.0 API)
server = MCPServer(
    name="farm-ez-advisory",
    version="1.0.0",
    description="Farm EZ Agricultural Advisory MCP Server",
    instructions=(
        "This server provides tools for agricultural fertilizer advisory. "
        "Use the tools to get weather data, compute nutrient deficiencies, "
        "select fertilizers, calculate quantities, and generate advisories."
    )
)


# Add all tools using add_tool - handlers now accept **kwargs directly
for tool_def in MCP_TOOLS:
    tool_name = tool_def.name
    handler = TOOL_HANDLERS.get(tool_name)

    if handler:
        server.add_tool(
            handler,
            name=tool_def.name,
            title=tool_def.title if hasattr(tool_def, 'title') else tool_def.name,
            description=tool_def.description,
        )


def main():
    """Run the MCP server over stdio."""
    # MCP 2.3.0 uses run() with transport parameter
    server.run(transport="stdio")


if __name__ == "__main__":
    main()