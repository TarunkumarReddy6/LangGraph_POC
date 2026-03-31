"""
Minimal Lead Tracking MCP Server
Queries Athena to return property views grouped by property
"""

import json
import os
import time
import boto3
import re

# ----------------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------------
DEFAULT_TENANT = os.environ.get("TENANT", "shopprop")
DEFAULT_STAGE = os.environ.get("STAGE", "prod")
ATHENA_REGION = os.environ.get("ATHENA_REGION" , "us-east-1")

ATHENA_DATABASE_TEMPLATE = os.environ.get("ATHENA_DATABASE", "{stage}_kinesis_service_api_database")
ATHENA_TABLE_TEMPLATE = os.environ.get("ATHENA_TABLE" , "{stage}_kinesis_service_table")
ATHENA_OUTPUT_BUCKET_TEMPLATE = os.environ.get("ATHENA_BUCKET" , "s3://{stage}-athena-result-bucket")

athena = boto3.client("athena", region_name=ATHENA_REGION)

# ----------------------------------------------------------------------------
# MCP Helpers
# ----------------------------------------------------------------------------
def create_mcp_response(request_id, result):
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def create_error_response(request_id, code, message):
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": code, "message": message},
    }


def handle_initialize(_):
    return {
        "protocolVersion": "2024-11-05",
        "capabilities": {"tools": {}},
        "serverInfo": {
            "name": "lead-tracking-athena-mcp",
            "version": "1.0.0",
        },
    }


def handle_tools_list():
    return {
        "tools": [
            {
                "name": "track_property_views",
                "description": (
                    "Query Athena to get property views count grouped by property."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "tenant": {
                            "type": "string",
                            "default": DEFAULT_TENANT,
                        },
                        "stage": {
                            "type": "string",
                            "default": DEFAULT_STAGE,
                        },
                        "property_address": {
                            "type": "string",
                            "description": "Full property address",
                        },
                        "property_id": {
                            "type": "string",
                            "description": "MLS / internal property ID",
                        },
                    },
                    "required": ["tenant", "stage"],
                },
            }
        ]
    }

# ----------------------------------------------------------------------------
# Athena Query Logic (MINIMAL)
# ----------------------------------------------------------------------------
def run_athena_query(query, stage):
    database = ATHENA_DATABASE_TEMPLATE.format(stage=stage)
    output = ATHENA_OUTPUT_BUCKET_TEMPLATE.format(stage=stage)

    execution = athena.start_query_execution(
        QueryString=query,
        QueryExecutionContext={"Database": database},
        ResultConfiguration={"OutputLocation": output},
    )

    qid = execution["QueryExecutionId"]

    while True:
        status = athena.get_query_execution(
            QueryExecutionId=qid
        )["QueryExecution"]["Status"]["State"]

        if status == "SUCCEEDED":
            break
        if status in ("FAILED", "CANCELLED"):
            raise Exception(f"Athena query {status}")
        time.sleep(2)

    results = athena.get_query_results(QueryExecutionId=qid)
    rows = results["ResultSet"]["Rows"]

    if len(rows) <= 1:
        return []

    headers = [c["VarCharValue"] for c in rows[0]["Data"]]

    data = []
    for row in rows[1:]:
        values = [
            col.get("VarCharValue", "") for col in row["Data"]
        ]
        data.append(dict(zip(headers, values)))

    return data


def track_property_views(params):
    tenant = params.get("tenant", DEFAULT_TENANT)
    stage = params.get("stage", DEFAULT_STAGE)
    property_address = params.get("property_address")
    property_id = params.get("property_id")

    if not property_address and not property_id:
        return {
            "success": False,
            "error": "Either property_address or property_id is required",
        }

    where = [f"tenant = '{tenant}'"]

    if property_address:
        safe_address = property_address.replace("'", "''")
        where.append(f"property_address = '{safe_address}'")
    if property_id:
        safe_property_id = property_id.replace("'", "''")
        normalized_property_id = re.sub(r"[^A-Za-z0-9]", "", property_id).upper()
        where.append(
            "("
            f"UPPER(property_id) = UPPER('{safe_property_id}') "
            f"OR REGEXP_REPLACE(UPPER(property_id), '[^A-Z0-9]', '') = '{normalized_property_id}' "
            f"OR REGEXP_REPLACE(UPPER(property_id), '[^A-Z0-9]', '') LIKE '%{normalized_property_id}%'"
            ")"
        )

    where_clause = " AND ".join(where)

    query = f"""
        SELECT
            property_address,
            property_id,
            COUNT(*) AS property_views
        FROM "{stage}_kinesis_service_api_database"."{stage}_kinesis_service_table"
        WHERE {where_clause}
        GROUP BY property_address, property_id
        ORDER BY property_views DESC;
    """
    print("query", query)

    try:
        rows = run_athena_query(query, stage)
        return {
            "success": True,
            "data": rows,
            "count": len(rows),
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }


def format_results(result):
    if not result["success"]:
        return [{
            "type": "text",
            "text": f"❌ Error: {result['error']}",
        }]

    if not result["data"]:
        return [{
            "type": "text",
            "text": "ℹ️ No property views found.",
        }]

    text = "## 📊 Property Views\n\n"

    for i, row in enumerate(result["data"], 1):
        text += f"### {i}. {row.get('property_address', 'N/A')}\n"
        text += f"- **Property ID**: {row.get('property_id', 'N/A')}\n"
        text += f"- **Views**: {row.get('property_views', '0')}\n\n"

    return [{"type": "text", "text": text}]


def handle_tool_call(tool_name, arguments):
    if tool_name == "track_property_views":
        result = track_property_views(arguments)
        return format_results(result)

    return [{"type": "text", "text": f"❌ Unknown tool: {tool_name}"}]

# ----------------------------------------------------------------------------
# Lambda Handler
# ----------------------------------------------------------------------------
def lambda_handler(event, context):
    try:
        print("event", event)
        body = json.loads(event["body"]) if isinstance(event.get("body"), str) else event.get("body", {})
        method = body.get("method")
        params = body.get("params", {})
        request_id = body.get("id", 1)
        print("params", params)

        if method == "initialize":
            response = create_mcp_response(request_id, handle_initialize(params))

        elif method == "tools/list":
            response = create_mcp_response(request_id, handle_tools_list())

        elif method == "tools/call":
            name = params.get("name")
            args = params.get("arguments", {})
            content = handle_tool_call(name, args)
            response = create_mcp_response(request_id, {"content": content})

        else:
            response = create_error_response(request_id, -32601, "Method not found")

        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(response),
        }

    except Exception as e:
        return {
            "statusCode": 500,
            "body": json.dumps(
                create_error_response(1, -32603, f"Internal error: {str(e)}")
            ),
        }
