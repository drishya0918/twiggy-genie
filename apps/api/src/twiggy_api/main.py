"""Twiggy Commerce API application factory."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.routing import Route
from starlette.types import ASGIApp

from twiggy_api import __version__
from twiggy_api.auth.router import router as auth_router
from twiggy_api.auth.tokens_router import router as tokens_router
from twiggy_api.cart.router import router as cart_router
from twiggy_api.commerce.menu import router as menu_router
from twiggy_api.commerce.router import router as commerce_router
from twiggy_api.config import get_settings
from twiggy_api.errors import install_error_handlers
from twiggy_api.evalapi.router import router as eval_router
from twiggy_api.genie_api.router import router as genie_router
from twiggy_api.groups.router import router as groups_router
from twiggy_api.mcp_server.server import EXTENDED_PATH, MCP_PATH, build_mcp, build_mcp_app
from twiggy_api.memory.router import router as taste_router
from twiggy_api.ops.headers import SecurityHeadersMiddleware
from twiggy_api.ops.ratelimit import RateLimitMiddleware
from twiggy_api.ops.tracing import MCPTraceContext, configure
from twiggy_api.orders import scheduler
from twiggy_api.orders.router import router as orders_router
from twiggy_api.profile.router import router as profile_router
from twiggy_api.suggest.router import router as suggest_router


class _CommerceAPI(FastAPI):
    def build_middleware_stack(self) -> ASGIApp:
        # Wrap Starlette's ServerErrorMiddleware too, so unhandled 500s get headers.
        return SecurityHeadersMiddleware(
            super().build_middleware_stack(), production=self.state.production
        )


def create_app() -> FastAPI:
    settings = get_settings()
    mcp, extended = build_mcp(), build_mcp(extended=True)
    mcp_apps = {
        MCP_PATH: build_mcp_app(mcp),
        EXTENDED_PATH: build_mcp_app(extended, EXTENDED_PATH),
    }
    for mcp_app in mcp_apps.values():
        mcp_app.add_middleware(MCPTraceContext)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        provider = configure()
        try:
            async with mcp.session_manager.run(), extended.session_manager.run():
                timer = asyncio.create_task(scheduler.run_forever())
                try:
                    yield
                finally:
                    timer.cancel()
        finally:
            if provider is not None:
                await asyncio.to_thread(provider.force_flush)

    app = _CommerceAPI(
        lifespan=lifespan,
        title="Twiggy Commerce API",
        version=__version__,
        description="The model proposes, the server disposes.",
    )
    app.state.production = settings.app_env == "production"
    if settings.rate_limit_enabled:
        app.add_middleware(RateLimitMiddleware, settings=settings)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=["authorization", "content-type", "mcp-session-id", "mcp-protocol-version"],
        expose_headers=["Retry-After"],
    )
    install_error_handlers(app)
    app.include_router(auth_router)
    app.include_router(tokens_router)
    app.include_router(cart_router)
    app.include_router(commerce_router)
    app.include_router(menu_router)
    app.include_router(eval_router)
    app.include_router(genie_router)
    app.include_router(groups_router)
    app.include_router(orders_router)
    app.include_router(profile_router)
    app.include_router(suggest_router)
    app.include_router(taste_router)

    @app.get("/healthz", tags=["ops"])
    async def healthz() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    # A Route (not a Mount) so /mcp matches exactly and REST 404/405 behaviour is untouched.
    for path, mcp_app in mcp_apps.items():
        app.router.routes.append(Route(path, endpoint=mcp_app))
    return app


app = create_app()
