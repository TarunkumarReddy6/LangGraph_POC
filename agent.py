import os
import re
import uuid
import json
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from langgraph.graph.message import MessagesState

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_groq import ChatGroq

from tools.property_views_tool import get_property_views
from tools.property_details_tool import get_property_details
from tools.property_visitors_tool import get_property_visitors

# Groq LLM
llm = ChatGroq(
    model="llama-3.1-8b-instant",
    temperature=0.3,
    api_key=os.getenv("GROQ_API_KEY")
)

tools = [
    get_property_views,
    get_property_details,
    get_property_visitors
]

llm_with_tools = llm.bind_tools(tools)


STATE_CODES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR",
    "california": "CA", "colorado": "CO", "connecticut": "CT", "delaware": "DE",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID",
    "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS",
    "kentucky": "KY", "louisiana": "LA", "maine": "ME", "maryland": "MD",
    "massachusetts": "MA", "michigan": "MI", "minnesota": "MN", "mississippi": "MS",
    "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
    "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK",
    "oregon": "OR", "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC",
    "south dakota": "SD", "tennessee": "TN", "texas": "TX", "utah": "UT",
    "vermont": "VT", "virginia": "VA", "washington": "WA", "west virginia": "WV",
    "wisconsin": "WI", "wyoming": "WY", "district of columbia": "DC",
}

# Keep only recent messages to avoid token limit
def trim_messages(messages, max_messages=10):
    """Keep only the most recent messages"""
    if len(messages) > max_messages:
        return messages[-max_messages:]
    return messages


def _normalize_state(value: str) -> str:
    cleaned = value.strip().lower().replace(".", "")
    if len(cleaned) == 2:
        return cleaned.upper()
    return STATE_CODES.get(cleaned, value.strip().upper())


def _extract_city_state(text: str):
    match = re.search(r"\bin\s+([a-zA-Z .'-]+?)\s*,\s*([a-zA-Z]{2}|[a-zA-Z .'-]+)\b", text, re.IGNORECASE)
    if match:
        return match.group(1).strip().title(), _normalize_state(match.group(2))

    match = re.search(r"\b([a-zA-Z .'-]+?)\s*,\s*([a-zA-Z]{2})\b", text, re.IGNORECASE)
    if match:
        return match.group(1).strip().title(), _normalize_state(match.group(2))

    return None, None


def _extract_number(pattern: str, text: str):
    match = re.search(pattern, text, re.IGNORECASE)
    return int(match.group(1)) if match else None


def _extract_price(text: str, label: str):
    match = re.search(rf"{label}\s*\$?\s*([\d,]+)", text, re.IGNORECASE)
    if not match:
        return None
    return int(match.group(1).replace(",", ""))


def _extract_named_value(text: str, field_name: str):
    match = re.search(rf"\b{field_name}\s+([a-zA-Z0-9_-]+)\b", text, re.IGNORECASE)
    return match.group(1) if match else None


def _filter_visitor_output(human_msg: str, tool_output: str) -> str:
    """Refine visitor tool output based on user request"""
    try:
        if tool_output.startswith("Error"):
            return tool_output
        data = json.loads(tool_output)
    except Exception:
        return tool_output

    if not data or (isinstance(data, list) and len(data) == 0):
        return "No visitor data found."

    if not isinstance(data, list):
        return str(data)

    lowered_msg = human_msg.lower()

    # Handle explicit exclusion request (e.g. "no need to show ID")
    exclude_match = re.search(r"no need to show\s+([a-zA-Z0-9_-]+)", lowered_msg)
    exclude_id = exclude_match.group(1) if exclude_match else None

    # Determine limit and uniqueness
    limit_match = re.search(r"(\d+)", lowered_msg)
    limit = int(limit_match.group(1)) if limit_match else 10
    unique_requested = "unique" in lowered_msg or "distinct" in lowered_msg

    # Optimization: if user just wants a count
    if any(kw in lowered_msg for kw in ["count", "how many", "total number"]):
        return f"Found {len(data)} visitors."

    summary = []
    seen = set()
    for v in data:
        uid = v.get("user_id") or v.get("user_alias_id", "")
        if exclude_id and exclude_id in uid:
            continue
        
        email = v.get("user_email", "No Email")
        address = v.get("property_address") or v.get("address", "N/A")
        
        # Check uniqueness if requested
        if unique_requested:
            # Unique based on email and address combination
            key = (email, address)
            if key in seen:
                continue
            seen.add(key)
        
        # Timestamp conversion
        ts = v.get("timestamp") or v.get("created_at_utc")
        time_str = "N/A"
        if ts:
            try:
                dt = datetime.fromtimestamp(float(ts) / 1000)
                time_str = dt.strftime('%Y-%m-%d %H:%M:%S')
            except:
                time_str = str(ts)
        
        summary.append(f"- Email: {email}\n  Address: {address}\n  Time: {time_str}")
        
        if len(summary) >= limit:
            break

    if not summary:
        return "No visitors to display after filtering."

    title = "Unique Visitor Information" if unique_requested else "Visitor Information"
    return f"{title}:\n" + "\n".join(summary)


def _build_direct_tool_call(message_text: str):
    text = message_text.strip()
    lowered = text.lower()

    if any(keyword in lowered for keyword in ["view count", "views", "property views", "visitor", "visitors", "lead", "leads"]):
        property_id_match = re.search(r"\b([A-Z]{2,}\d+|[A-Z]+[_-]\w+|\w+MLS[_-]\w+)\b", text)
        address_match = re.search(r"(?:for|of)\s+([^,]+(?:,\s*[A-Z]{2})?)", text, re.IGNORECASE)
        
        args = {}
        tenant = _extract_named_value(text, "tenant")
        
        # Visitor/lead specific handling
        if any(keyword in lowered for keyword in ["visitor", "visitors", "lead", "leads"]):
            # For visitors, we want property_address if available
            if property_id_match:
                # If they gave an ID, maybe the tool should support it? 
                # For now, put it in address or ignore if tool doesn't support it.
                # Actually, most users might use address.
                args["property_address"] = property_id_match.group(1)
            elif address_match:
                args["property_address"] = address_match.group(1).strip()
            
            if tenant:
                args["tenant_name"] = tenant
            
            # Look for a number before the word visitors (e.g. "10 visitors")
            size_match = re.search(r"(\d+)\s+visitors?", lowered)
            if size_match:
                args["page_size"] = int(size_match.group(1))
            
            return {
                "name": "get_property_visitors",
                "args": args,
                "id": f"call_{uuid.uuid4().hex[:12]}",
                "type": "tool_call",
            }

        # Otherwise, default to views/details logic
        if property_id_match:
            args["property_id"] = property_id_match.group(1)
        elif address_match:
            args["property_address"] = address_match.group(1).strip()

        if tenant:
            args["tenant"] = tenant
        stage = _extract_named_value(text, "stage")
        if stage:
            args["stage"] = stage

        if args:
            return {
                "name": "get_property_views",
                "args": args,
                "id": f"call_{uuid.uuid4().hex[:12]}",
                "type": "tool_call",
            }

    if any(keyword in lowered for keyword in ["property", "properties", "beds", "bedrooms", "baths", "bathrooms", "price"]):
        city, state = _extract_city_state(text)
        if city and state:
            args = {"city": city, "state": state}

            bedrooms = _extract_number(r"(\d+)\s*(?:bed|beds|bedroom|bedrooms)\b", text)
            bathrooms = _extract_number(r"(\d+)\s*(?:bath|baths|bathroom|bathrooms)\b", text)
            min_price = _extract_price(text, "min price|minimum price|above|over")
            max_price = _extract_price(text, "max price|maximum price|under|below")
            size = _extract_number(r"\b(?:top|show|size|limit)\s*(\d+)\b", text)

            if bedrooms is not None:
                args["bedrooms"] = bedrooms
            if bathrooms is not None:
                args["bathrooms"] = bathrooms
            if min_price is not None:
                args["min_price"] = min_price
            if max_price is not None:
                args["max_price"] = max_price
            if size is not None:
                args["size"] = size

            return {
                "name": "get_property_details",
                "args": args,
                "id": f"call_{uuid.uuid4().hex[:12]}",
                "type": "tool_call",
            }

    return None

# Agent Node
def agent(state: MessagesState):
    messages = trim_messages(state["messages"])
    last_message = messages[-1]

    if isinstance(last_message, ToolMessage):
        # Find the most recent HumanMessage to understand what the user asked for
        human_msg = ""
        for m in reversed(state["messages"]):
            if isinstance(m, HumanMessage):
                human_msg = m.content
                break
        filtered = _filter_visitor_output(human_msg, str(last_message.content))
        return {"messages": [AIMessage(content=filtered)]}

    if isinstance(last_message, HumanMessage):
        direct_tool_call = _build_direct_tool_call(last_message.content)
        if direct_tool_call:
            return {
                "messages": [
                    AIMessage(
                        content="",
                        tool_calls=[direct_tool_call],
                    )
                ]
            }

    response = llm_with_tools.invoke(messages)
    return {"messages": [response]}

# Tool Node
tool_node = ToolNode(tools)

# Routing Logic
def should_continue(state: MessagesState):
    last_message = state["messages"][-1]

    if isinstance(last_message, AIMessage) and last_message.tool_calls:
        return "tools"
    return END

# Build Graph
builder = StateGraph(MessagesState)

builder.add_node("agent", agent)
builder.add_node("tools", tool_node)

builder.set_entry_point("agent")

builder.add_conditional_edges(
    "agent",
    should_continue,
    {
        "tools": "tools",
        END: END
    }
)

builder.add_edge("tools", "agent")

graph = builder.compile()
