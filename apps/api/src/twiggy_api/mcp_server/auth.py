"""Bearer-token verification for /mcp. Accepts per-user API tokens (tg_…, what
/api/eval/token returns and what Claude Desktop or Cursor are configured with) and the web
app's short-lived access JWTs (used by Genie on behalf of a signed-in user)."""

from __future__ import annotations

from mcp.server.auth.provider import AccessToken

from twiggy_api.auth.api_tokens import looks_like_api_token, resolve_api_token
from twiggy_api.auth.tokens import decode_access_token
from twiggy_api.errors import ApiError
from twiggy_api.mcp_server.context import tool_session

SCOPE = "mcp"


class TwiggyTokenVerifier:
    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            if looks_like_api_token(token):
                async with tool_session() as session:
                    user = await resolve_api_token(session, token, scope=SCOPE)
                user_id = user.id
            else:
                user_id = decode_access_token(token)
        except ApiError:
            return None
        return AccessToken(
            token=token, client_id=str(user_id), subject=str(user_id), scopes=[SCOPE]
        )
