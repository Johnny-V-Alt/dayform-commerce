"""Local stdio MCP; an existing Django browser session is the capability.

No user_id/order_id arguments, no writes to orders, no refund tools. For a
remote transport add a real OAuth resource server; do not expose this stdio
launcher through an unauthenticated HTTP wrapper.
"""
from typing import Any
from importlib import import_module
from django.conf import settings
from django.contrib.auth import get_user
from django.http import HttpRequest
from asgiref.sync import sync_to_async
from .models import CareSession
from . import aftercare_tools as tools


def invoke(session_id, session_key, name, arguments):
    request = HttpRequest()
    request.session = import_module(settings.SESSION_ENGINE).SessionStore(session_key=session_key)
    request.user = get_user(request)
    # SessionStore resets expired/invalid keys on load; force the lookup first.
    request.session.get('_auth_user_id')
    session = CareSession.objects.select_related('owner', 'order').get(pk=session_id)
    tools.check_session(request, session)
    if name == 'search_policy':
        from .aftercare_knowledge import search
        # Local MCP queries cannot incur an unbounded external model bill.
        return search(session, arguments['query'], keyword_only=True)
    if name == 'preview_return':
        # MCP preview is strictly read-only and cannot create an approval.
        payload = tools.validated_payload(session, **arguments)
        policy = tools.current_policy(session)
        return {'payload': payload, 'policy_version': policy.version,
                'source': policy.source, 'next': 'Open the authenticated web assistant to request and confirm a return.'}
    return tools.dispatch(session, None, name, arguments)


def build_server(session_id, session_key):
    from mcp.server.fastmcp import FastMCP
    mcp = FastMCP('DAYFORM read-only aftercare')

    @mcp.tool(structured_output=True)
    async def get_order_summary() -> dict[str, Any]:
        """Read the order bound to the authenticated Django session."""
        return await sync_to_async(invoke)(session_id, session_key, 'get_order_summary', {})

    @mcp.tool(structured_output=True)
    async def get_shipment_status() -> dict[str, Any]:
        """Read stored tracking events for the bound order, not a live carrier poll."""
        return await sync_to_async(invoke)(session_id, session_key, 'get_shipment_status', {})

    @mcp.tool(structured_output=True)
    async def search_policy(query: str) -> dict[str, Any]:
        """Search current applicable sources, with citations and versions."""
        return await sync_to_async(invoke)(session_id, session_key, 'search_policy', {'query': query})

    @mcp.tool(structured_output=True)
    async def preview_return(line_id: int, quantity: int, reason: str) -> dict[str, Any]:
        """Read-only validation; no approval creation, return submission or refunds."""
        return await sync_to_async(invoke)(session_id, session_key, 'preview_return',
            {'line_id': line_id, 'quantity': quantity, 'reason': reason})
    return mcp
