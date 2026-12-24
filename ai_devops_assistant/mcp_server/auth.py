"""Bearer-token check in front of the MCP transport.

`MCP_AUTH_TOKEN` used to be required in production and then never compared with
anything: check_auth_configuration() only made sure it was set, and the server it
guarded accepted every request. The MCP transport runs tools (Kubernetes reads,
SQL, CI data), so this middleware is what actually closes it.

Plain ASGI rather than a framework hook, so it does not depend on how a given
fastmcp release wires authentication, and can be tested without the MCP stack.
"""

from __future__ import annotations

import hmac
from typing import Any

from starlette.responses import JSONResponse

Scope = dict[str, Any]


class BearerTokenMiddleware:
    """Reject any HTTP request that does not carry `Authorization: Bearer <token>`."""

    def __init__(self, app: Any, token: str) -> None:
        if not token:
            raise ValueError("BearerTokenMiddleware needs a non-empty token")
        self.app = app
        self._token = token.encode("utf-8")

    async def __call__(self, scope: Scope, receive: Any, send: Any) -> None:
        # Lifespan events carry no request to authenticate.
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        if self._authorized(scope):
            await self.app(scope, receive, send)
            return

        response = JSONResponse(
            {"error": "unauthorized"},
            status_code=401,
            headers={"WWW-Authenticate": 'Bearer realm="mcp"'},
        )
        await response(scope, receive, send)

    def _authorized(self, scope: Scope) -> bool:
        header = b""
        for name, value in scope.get("headers", []):
            if name.lower() == b"authorization":
                header = value
                break

        scheme, _, credentials = header.partition(b" ")
        if scheme.lower() != b"bearer" or not credentials:
            return False
        # Constant-time, so the token cannot be guessed one byte at a time.
        return hmac.compare_digest(credentials.strip(), self._token)
