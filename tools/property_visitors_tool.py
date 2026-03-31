import requests
import time
import json
import os
from langchain.tools import tool

@tool
def get_property_visitors(
    property_address: str = "",
    tenant_name: str = "testshopprop",
    page_size: int = 50
) -> str:
    """Fetch visitor data for a tenant.

    If ``property_address`` is provided it will be sent as a query parameter;
    otherwise the API returns visitor data for the whole tenant.
    """
    # Current UTC time in milliseconds
    current_time_ms = int(time.time() * 1000)

    # Fixed parameters as required
    category_name = "sales"
    category_type = "property_link"
    # page_size now comes from argument

    # ... (rest of configuration for endpoint)
    url = f"{os.getenv('PROPERTY_VISITORS_URL')}{tenant_name}"

    # Request a larger buffer from the API because we filter out placeholders locally.
    api_page_size = max(page_size * 3, 50)  # buffer to ensure we get enough valid records
    
    # Query parameters
    params = {
        "date_max_utc": current_time_ms,
        "page_size": api_page_size,
        "category_name": category_name,
        "category_type": category_type,
    }
    if property_address:
        params["property_address"] = property_address

    # Authentication headers (same as other tools)
    api_key = os.getenv("PROPERTY_VISITORS_API_KEY")
    headers = {
        "apikey": api_key,
        "x-api-key": api_key,
        "company": tenant_name,
        "tenant": tenant_name,
        "Content-Type": "application/json",
        "user": "mcp-lambda-user",
        "reader_agent": os.getenv("PROPERTY_VISITORS_READER_AGENT"),
        "origin": os.getenv("PROPERTY_VISITORS_ORIGIN"),
    }

    # Retry logic for 503/transient errors
    max_retries = 3
    retry_delay = 1  # starting delay in seconds

    for attempt in range(max_retries):
        try:
            response = requests.get(url, params=params, headers=headers, timeout=30)
            
            if response.status_code == 503 and attempt < max_retries - 1:
                time.sleep(retry_delay)
                retry_delay *= 2  # Exponential backoff
                continue

            if response.status_code == 401:
                return f"Error: Unauthorized (401). API response: {response.text}"
            
            response.raise_for_status()
            data = response.json()
            break  # Success!
        except requests.exceptions.RequestException as e:
            if attempt < max_retries - 1:
                time.sleep(retry_delay)
                retry_delay *= 2
                continue
            return f"Error fetching property visitors (after {max_retries} attempts): {str(e)}"
    
    try:
        # ------------------------------------------------------------
        # ------------------------------------------------------------
        # Post‑process the payload:
        #   • Decode Base‑64 fields (user_alias_id, user_email, etc.)
        #   • Remove entries with the placeholder email "unknown_user@shopprop.com"
        #   • Preserve the full record structure returned by the API
        # ------------------------------------------------------------
        import base64

        def _try_decode(value: str) -> str:
            try:
                if len(value) > 8 and all(c.isalnum() or c in '+/=' for c in value):
                    return base64.b64decode(value).decode('utf-8')
            except Exception:
                pass
            return value

        def _decode_record(rec: dict) -> dict:
            for k, v in rec.items():
                if isinstance(v, str):
                    rec[k] = _try_decode(v)
            return rec

        # Decode records
        if isinstance(data, list):
            data = [_decode_record(item) for item in data]
        elif isinstance(data, dict):
            data = _decode_record(data)

        # Filter out placeholder email entries
        def _is_valid(entry: dict) -> bool:
            email = entry.get('user_email', '').lower()
            return email and email != 'unknown_user@shopprop.com'

        if isinstance(data, list):
            data = [e for e in data if _is_valid(e)]
        elif isinstance(data, dict):
            if not _is_valid(data):
                data = []

        # Ensure we only return up to the requested page_size items
        if isinstance(data, list):
            data = data[:page_size]
        elif isinstance(data, dict):
            for key in ("visitors", "results", "items"):
                if isinstance(data.get(key), list):
                    data[key] = data[key][:page_size]
                    break
        return json.dumps(data, indent=2)
    except Exception as e:
        return f"Error fetching property visitors: {str(e)}"
