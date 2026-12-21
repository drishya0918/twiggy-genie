"""Twiggy Commerce API application factory."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from twiggy_api import __version__
from twiggy_api.auth.router import router as auth_router
from twiggy_api.auth.tokens_router import router as tokens_router
from twiggy_api.cart.router import router as cart_router
from twiggy_api.commerce.menu import router as menu_router
from twiggy_api.commerce.router import router as commerce_router
from twiggy_api.config import get_settings
from twiggy_api.errors import install_error_handlers
from twiggy_api.evalapi.router import router as eval_router
from twiggy_api.profile.router import router as profile_router


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Twiggy Commerce API",
        version=__version__,
        description="The model proposes, the server disposes.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=["authorization", "content-type", "mcp-session-id", "mcp-protocol-version"],
    )
    install_error_handlers(app)
    app.include_router(auth_router)
    app.include_router(tokens_router)
    app.include_router(cart_router)
    app.include_router(commerce_router)
    app.include_router(menu_router)
    app.include_router(eval_router)
    app.include_router(profile_router)

    @app.get("/healthz", tags=["ops"])
    async def healthz() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    return app


app = create_app()
