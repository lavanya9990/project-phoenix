from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import Settings, get_settings
from app.logging_setup import configure_logging
from app.services import Services, build_services


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    """Create the API. Tests pass ready-made services (fake embedder, temp store, fake LLM)."""
    settings = settings or (services.settings if services else get_settings())

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if services is None:
            configure_logging()
        app.state.services = services or build_services(settings)
        yield
        close = getattr(app.state.services.store, "close", None)
        if close:
            close()

    app = FastAPI(title="Phoenix RAG Knowledge Assistant API", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(
            dict.fromkeys([settings.frontend_url, "http://localhost:3000", "http://127.0.0.1:3000"])
        ),
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_app()
