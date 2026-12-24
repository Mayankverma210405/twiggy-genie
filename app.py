"""Vercel entry point for the Twiggy Commerce API."""

from backend.main import app
from backend.mcp_server import MCPGateway

app.add_middleware(MCPGateway)

__all__ = ["app"]
