import requests
import os
import json
from langchain.tools import tool

@tool
def get_property_details(city: str = "", state: str = "", min_price: int = None, max_price: int = None, bedrooms: int = None, bathrooms: int = None, size: int = 10):
    """
    Search for properties by city/state with optional filters (price, beds, baths)
    """

    url = os.getenv("PROPERTY_DETAILS_URL")
    if not url:
        return "Error: PROPERTY_DETAILS_URL environment variable not set"

    if not city or not state:
        return "Error: Both city and state are required for property search"

    # Properly format as MCP JSON-RPC 2.0 request
    mcp_request = {
        "jsonrpc": "2.0",
        "method": "tools/call",
        "params": {
            "name": "search_properties",
            "arguments": {
                "city": city,
                "state": state,
                "size": size
            }
        },
        "id": 1
    }

    # Add optional filters
    if min_price is not None:
        mcp_request["params"]["arguments"]["min_price"] = min_price
    if max_price is not None:
        mcp_request["params"]["arguments"]["max_price"] = max_price
    if bedrooms is not None:
        mcp_request["params"]["arguments"]["bedrooms"] = bedrooms
    if bathrooms is not None:
        mcp_request["params"]["arguments"]["bathrooms"] = bathrooms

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
        return f"Error calling property details MCP: {str(e)}"