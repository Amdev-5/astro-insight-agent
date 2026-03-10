"""MCP (Model Context Protocol) Server — exposes Astro Agent as tools for Claude Desktop / other MCP clients.

This allows any MCP-compatible AI client to use the astro agent as a tool:
  - astro_chat: Send a message to the astro agent
  - astro_profile: Get computed birth chart profile
  - astro_session: Get session history and analytics
  - astro_knowledge: Query the astrology knowledge base directly

Run: python -m src.astro.mcp_server
"""

import asyncio
import json
import logging
import sys
from datetime import datetime

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# MCP protocol constants
JSONRPC_VERSION = "2.0"
MCP_PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "astro_chat",
        "description": "Send a message to the Astro Conversational Insight Agent. Provides personalized Vedic and Western astrology advice based on birth details. Supports multi-turn conversations with memory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "Session ID for conversation continuity"},
                "message": {"type": "string", "description": "User's astrology question"},
                "name": {"type": "string", "description": "User's name"},
                "birth_date": {"type": "string", "description": "Birth date in YYYY-MM-DD format"},
                "birth_time": {"type": "string", "description": "Birth time in HH:MM format (optional)"},
                "birth_place": {"type": "string", "description": "Birth place (optional)"},
                "language": {"type": "string", "enum": ["en", "hi"], "description": "Response language (en/hi)"},
            },
            "required": ["session_id", "message", "name", "birth_date"],
        },
    },
    {
        "name": "astro_profile",
        "description": "Compute astrological profile from birth details — sun sign, moon sign (Vedic via kerykeion), ascendant, and planetary positions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "birth_date": {"type": "string", "description": "YYYY-MM-DD"},
                "birth_time": {"type": "string", "description": "HH:MM (optional)"},
                "birth_place": {"type": "string", "description": "City, Country (optional)"},
            },
            "required": ["birth_date"],
        },
    },
    {
        "name": "astro_knowledge",
        "description": "Query the astrology knowledge base directly. Retrieves relevant information about zodiac signs, planets, career guidance, love guidance, and spiritual guidance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query (e.g., 'Venus love Leo')"},
                "zodiac_filter": {"type": "string", "description": "Filter by zodiac sign (optional)"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "astro_session_analytics",
        "description": "Get analytics for a conversation session — turn count, topics covered, cost, latency, quality scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "Session ID to get analytics for"},
            },
            "required": ["session_id"],
        },
    },
]


async def handle_tool_call(name: str, arguments: dict) -> str:
    """Handle incoming MCP tool calls."""

    if name == "astro_chat":
        from .graph import process_chat
        from .models import ChatRequest, UserProfile

        request = ChatRequest(
            session_id=arguments["session_id"],
            message=arguments["message"],
            user_profile=UserProfile(
                name=arguments["name"],
                birth_date=arguments["birth_date"],
                birth_time=arguments.get("birth_time"),
                birth_place=arguments.get("birth_place"),
                preferred_language=arguments.get("language", "en"),
            ),
        )
        result = await process_chat(request)
        return json.dumps(result.model_dump(), ensure_ascii=False)

    elif name == "astro_profile":
        from .profile import build_enriched_profile

        profile = build_enriched_profile({
            "name": "MCP User",
            "birth_date": arguments["birth_date"],
            "birth_time": arguments.get("birth_time"),
            "birth_place": arguments.get("birth_place"),
        })
        return json.dumps(profile, ensure_ascii=False, default=str)

    elif name == "astro_knowledge":
        from .retrieval import retrieve, format_context
        from .ingest import ingest_all, get_collection

        collection = get_collection()
        if collection.count() == 0:
            ingest_all()

        chunks = retrieve(
            query=arguments["query"],
            zodiac_sign=arguments.get("zodiac_filter"),
        )
        context, topics = format_context(chunks)
        return json.dumps({
            "results": len(chunks),
            "topics": topics,
            "content": context[:2000],
            "scores": [c["score"] for c in chunks],
        })

    elif name == "astro_session_analytics":
        from .observability import get_session_analytics
        analytics = get_session_analytics(arguments["session_id"])
        return json.dumps(analytics.to_dict(), default=str)

    return json.dumps({"error": f"Unknown tool: {name}"})


async def run_mcp_server():
    """Run the MCP server using stdio transport."""
    logger.info("Starting Astro MCP Server (stdio)")

    reader = asyncio.StreamReader()
    protocol = asyncio.StreamReaderProtocol(reader)
    await asyncio.get_event_loop().connect_read_pipe(lambda: protocol, sys.stdin)

    writer_transport, writer_protocol = await asyncio.get_event_loop().connect_write_pipe(
        asyncio.streams.FlowControlMixin, sys.stdout
    )
    writer = asyncio.StreamWriter(writer_transport, writer_protocol, None, asyncio.get_event_loop())

    async def send_response(response: dict):
        data = json.dumps(response)
        message = f"Content-Length: {len(data)}\r\n\r\n{data}"
        writer.write(message.encode())
        await writer.drain()

    buffer = ""
    content_length = 0

    while True:
        line = await reader.readline()
        if not line:
            break

        line = line.decode()

        if line.startswith("Content-Length:"):
            content_length = int(line.split(":")[1].strip())
            continue
        elif line.strip() == "" and content_length > 0:
            body = await reader.readexactly(content_length)
            request = json.loads(body.decode())
            content_length = 0

            method = request.get("method", "")
            req_id = request.get("id")

            if method == "initialize":
                await send_response({
                    "jsonrpc": JSONRPC_VERSION,
                    "id": req_id,
                    "result": {
                        "protocolVersion": MCP_PROTOCOL_VERSION,
                        "capabilities": {"tools": {}},
                        "serverInfo": {
                            "name": "astro-insight-agent",
                            "version": "1.0.0",
                        },
                    },
                })

            elif method == "notifications/initialized":
                pass  # Client acknowledgment

            elif method == "tools/list":
                await send_response({
                    "jsonrpc": JSONRPC_VERSION,
                    "id": req_id,
                    "result": {"tools": TOOLS},
                })

            elif method == "tools/call":
                params = request.get("params", {})
                tool_name = params.get("name", "")
                arguments = params.get("arguments", {})

                try:
                    result = await handle_tool_call(tool_name, arguments)
                    await send_response({
                        "jsonrpc": JSONRPC_VERSION,
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": result}],
                        },
                    })
                except Exception as e:
                    await send_response({
                        "jsonrpc": JSONRPC_VERSION,
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": f"Error: {str(e)}"}],
                            "isError": True,
                        },
                    })


if __name__ == "__main__":
    asyncio.run(run_mcp_server())
