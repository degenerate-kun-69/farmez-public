#!/usr/bin/env python3
"""Test script for MCP server tool integration (MCP 2.3.0 compatible)."""

import asyncio
import sys
import json

sys.path.insert(0, "/home/kokonut/Documents/Projects/final-year-proj")

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def test_mcp():
    """Test all MCP tools are accessible and functional."""
    server_params = StdioServerParameters(
        command="python",
        args=["-m", "mcp_server.server"]
    )

    results = {
        "tools_available": 0,
        "tools_successful": 0,
        "tool_details": {}
    }

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # List all available tools
            tools_result = await session.list_tools()
            tools = tools_result.tools
            results["tools_available"] = len(tools)
            print(f"\n=== MCP Server Tools Test ===")
            print(f"Total tools available: {len(tools)}")
            print("\nAvailable tools:")

            for tool in tools:
                results["tool_details"][tool.name] = {
                    "description": tool.description,
                    "input_schema": str(tool.input_schema)[:80] if hasattr(tool, 'input_schema') else 'N/A'
                }
                print(f"  - {tool.name}: {tool.description}")

            # Test each tool with appropriate arguments
            print("\n\n=== Testing Tool Calls ===")

            # 1. get_weather_data
            print("\n1. Testing get_weather_data...")
            try:
                result = await session.call_tool(name="get_weather_data", arguments={"city": "Delhi"})
                results["tools_successful"] += 1
                # MCP 2.3.0 returns CallToolResult with .content or .text
                if hasattr(result, 'text'):
                    data = json.loads(result.text)
                elif hasattr(result, 'content') and result.content:
                    data = json.loads(result.content[0].text)
                else:
                    data = json.loads(result[0].text)
                print(f"  ✓ Success: {type(data)} returned, keys: {list(data.keys()) if isinstance(data, dict) else 'N/A'}")
            except Exception as e:
                results["tool_details"]["get_weather_data"]["error"] = str(e)[:100]
                print(f"  ✗ Failed: {str(e)[:80]}")

            # 2. build_sensor_context
            print("\n2. Testing build_sensor_context...")
            try:
                result = await session.call_tool(name="build_sensor_context", arguments={
                    "crop": "wheat",
                    "stage": "vegetative",
                    "soil_type": "loam",
                    "N": 50,
                    "P": 30,
                    "K": 40,
                    "pH": 6.5,
                    "city": "Delhi"
                })
                results["tools_successful"] += 1
                # MCP 2.3.0 returns CallToolResult with .content or .text
                if hasattr(result, 'text'):
                    data = json.loads(result.text)
                elif hasattr(result, 'content') and result.content:
                    data = json.loads(result.content[0].text)
                else:
                    data = json.loads(result[0].text)
                print(f"  ✓ Success: sensor_context built")
                print(f"    - crop: {data.get('sensor_context', {}).get('crop')}")
                print(f"    - stage: {data.get('sensor_context', {}).get('stage')}")
            except Exception as e:
                results["tool_details"]["build_sensor_context"]["error"] = str(e)[:100]
                print(f"  ✗ Failed: {str(e)[:80]}")

            # 3. get_crop_requirement
            print("\n3. Testing get_crop_requirement...")
            try:
                result = await session.call_tool(name="get_crop_requirement", arguments={
                    "crop": "wheat",
                    "stage": "vegetative"
                })
                results["tools_successful"] += 1
                # MCP 2.3.0 returns CallToolResult with .content or .text
                if hasattr(result, 'text'):
                    data = json.loads(result.text)
                elif hasattr(result, 'content') and result.content:
                    data = json.loads(result.content[0].text)
                else:
                    data = json.loads(result[0].text)
                print(f"  ✓ Success: crop requirement retrieved")
            except Exception as e:
                results["tool_details"]["get_crop_requirement"]["error"] = str(e)[:100]
                print(f"  ✗ Failed: {str(e)[:80]}")

            # 4. compute_deficiency
            print("\n4. Testing compute_deficiency...")
            try:
                result = await session.call_tool(name="compute_deficiency", arguments={
                    "soil_N": 50,
                    "soil_P": 30,
                    "soil_K": 40,
                    "crop": "wheat",
                    "stage": "vegetative"
                })
                results["tools_successful"] += 1
                # MCP 2.3.0 returns CallToolResult with .content or .text
                if hasattr(result, 'text'):
                    data = json.loads(result.text)
                elif hasattr(result, 'content') and result.content:
                    data = json.loads(result.content[0].text)
                else:
                    data = json.loads(result[0].text)
                print(f"  ✓ Success: deficiency computed")
                print(f"    - N level: {data.get('N', {}).get('level')}")
                print(f"    - P level: {data.get('P', {}).get('level')}")
                print(f"    - K level: {data.get('K', {}).get('level')}")
            except Exception as e:
                results["tool_details"]["compute_deficiency"]["error"] = str(e)[:100]
                print(f"  ✗ Failed: {str(e)[:80]}")

            # 5. select_top_fertilizers
            print("\n5. Testing select_top_fertilizers...")
            try:
                result = await session.call_tool(name="select_top_fertilizers", arguments={
                    "deficiency_summary": {
                        "N": {"level": "high", "deficiency_kg_per_ha": 25.0},
                        "P": {"level": "medium", "deficiency_kg_per_ha": 10.0},
                        "K": {"level": "low", "deficiency_kg_per_ha": 5.0}
                    },
                    "soil_type": "loam",
                    "stage": "vegetative",
                    "crop": "wheat",
                    "ph": 6.5
                })
                results["tools_successful"] += 1
                # MCP 2.3.0 returns CallToolResult with .content or .text
                if hasattr(result, 'text'):
                    data = json.loads(result.text)
                elif hasattr(result, 'content') and result.content:
                    data = json.loads(result.content[0].text)
                else:
                    data = json.loads(result[0].text)
                print(f"  ✓ Success: fertilizers selected")
                print(f"    - Top fertilizers: {len(data.get('fertilizer_candidates', []))}")
            except Exception as e:
                results["tool_details"]["select_top_fertilizers"]["error"] = str(e)[:100]
                print(f"  ✗ Failed: {str(e)[:80]}")

            # 6. compute_fertilizer_quantity
            print("\n6. Testing compute_fertilizer_quantity...")
            try:
                result = await session.call_tool(name="compute_fertilizer_quantity", arguments={
                    "fertilizer_key": "npk_20_20_0",
                    "deficiency_summary": {
                        "N": {"level": "high", "deficiency_kg_per_ha": 25.0},
                        "P": {"level": "medium", "deficiency_kg_per_ha": 10.0},
                        "K": {"level": "low", "deficiency_kg_per_ha": 5.0}
                    },
                    "soil_type": "loam",
                    "stage": "vegetative",
                    "rainfall_24h": 10.0,
                    "crop": "wheat"
                })
                results["tools_successful"] += 1
                # MCP 2.3.0 returns CallToolResult with .content or .text
                if hasattr(result, 'text'):
                    data = json.loads(result.text)
                elif hasattr(result, 'content') and result.content:
                    data = json.loads(result.content[0].text)
                else:
                    data = json.loads(result[0].text)
                print(f"  ✓ Success: quantity computed")
                print(f"    - kg_per_ha: {data.get('kg_per_ha')}")
                print(f"    - priority_nutrient: {data.get('priority_nutrient')}")
            except Exception as e:
                results["tool_details"]["compute_fertilizer_quantity"]["error"] = str(e)[:100]
                print(f"  ✗ Failed: {str(e)[:80]}")

            # 7. get_timing_advice
            print("\n7. Testing get_timing_advice...")
            try:
                result = await session.call_tool(name="get_timing_advice", arguments={
                    "fertilizer_recommendations": [
                        {"fertilizer": "npk_20_20_0", "kg_per_ha": 200.0, "priority_nutrient": "N", "delay": False},
                        {"fertilizer": "fym", "kg_per_ha": 8000.0, "priority_nutrient": "N", "delay": False}
                    ],
                    "rainfall_24h": 10.0,
                    "temp": 28.0,
                    "humidity": 65.0
                })
                results["tools_successful"] += 1
                data = json.loads(result[0].text)
                print(f"  ✓ Success: timing advice generated")
                for adv in data.get('timing_advice', []):
                    print(f"    - {adv.get('fertilizer')}: {adv.get('action')} - {adv.get('message')[:50]}")
            except Exception as e:
                results["tool_details"]["get_timing_advice"]["error"] = str(e)[:100]
                print(f"  ✗ Failed: {str(e)[:80]}")

            # 8. build_advisory
            print("\n8. Testing build_advisory...")
            try:
                result = await session.call_tool(name="build_advisory", arguments={
                    "crop": "wheat",
                    "stage": "vegetative",
                    "soil_type": "loam",
                    "pH": 6.5,
                    "deficiency_summary": {
                        "N": {"level": "high", "deficiency_kg_per_ha": 25.0, "deficiency_pct": 20.0},
                        "P": {"level": "medium", "deficiency_kg_per_ha": 10.0, "deficiency_pct": 10.0},
                        "K": {"level": "low", "deficiency_kg_per_ha": 5.0, "deficiency_pct": 5.0}
                    },
                    "fertilizer_recommendations": [
                        {"fertilizer": "npk_20_20_0", "kg_per_ha": 200.0, "priority_nutrient": "N", "delay": False, "is_maintenance": False},
                        {"fertilizer": "fym", "kg_per_ha": 8000.0, "priority_nutrient": "N", "delay": False, "is_maintenance": True}
                    ],
                    "timing_advice": [
                        {"fertilizer": "npk_20_20_0", "action": "apply", "message": "Apply during early morning"},
                        {"fertilizer": "fym", "action": "apply", "message": "Apply after rainfall"}
                    ]
                })
                results["tools_successful"] += 1
                advisory_text = result[0].text
                print(f"  ✓ Success: Advisory generated")
                print(f"    - Advisory length: {len(advisory_text)} chars")
                print(f"    - Preview: {advisory_text[:100]}...")
            except Exception as e:
                results["tool_details"]["build_advisory"]["error"] = str(e)[:100]
                print(f"  ✗ Failed: {str(e)[:80]}")

    # Summary
    print("\n\n=== Test Summary ===")
    print(f"Tools available: {results['tools_available']}")
    print(f"Tools successful: {results['tools_successful']}/{results['tools_available']}")
    success_rate = (results["tools_successful"] / results["tools_available"] * 100) if results["tools_available"] > 0 else 0
    print(f"Success rate: {success_rate:.1f}%")

    if results["tools_successful"] == results["tools_available"]:
        print("\n✓ All MCP tools are working correctly!")
    else:
        print(f"\n✗ {results['tools_available'] - results['tools_successful']} tool(s) had issues")
        for name, details in results["tool_details"].items():
            if "error" in details:
                print(f"  - {name}: {details['error']}")

    return results["tools_successful"] == results["tools_available"]


if __name__ == "__main__":
    success = asyncio.run(test_mcp())
    sys.exit(0 if success else 1)