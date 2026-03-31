import requests
import os
import json
from langchain.tools import tool

@tool
def get_property_views(
    property_address: str = "",
    property_id: str = "",
    tenant: str = "",
    stage: str = "",
):
    """
    Get property view counts by address or property ID.
    Optional tenant and stage override the environment defaults.
    """

    url = os.getenv("PROPERTY_VIEWS_URL")
    if not url:
        return "Error: PROPERTY_VIEWS_URL environment variable not set"

    # Properly format as MCP JSON-RPC 2.0 request
    mcp_request = {
        "jsonrpc": "2.0",
        "method": "tools/call",
        "params": {
            "name": "track_property_views",
            "arguments": {
                "tenant": tenant or os.getenv("TENANT", "shopprop"),
                "stage": stage or os.getenv("STAGE", "prod"),
            }
        },
        "id": 1
    }

    # Add optional parameters
    if property_address:
        mcp_request["params"]["arguments"]["property_address"] = property_address
    if property_id:
        mcp_request["params"]["arguments"]["property_id"] = property_id

    try:
        res = requests.post(url, json=mcp_request, timeout=60)
        response_data = res.json()
        
        # Extract content from MCP response
        if "result" in response_data and "content" in response_data["result"]:
            content = response_data["result"]["content"]
            if isinstance(content, list) and len(content) > 0:
                return content[0].get("text", str(content))
        
        return json.dumps(response_data, indent=2)
    except Exception as e:
        return f"Error calling property views MCP: {str(e)}"
