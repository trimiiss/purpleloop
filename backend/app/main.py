"""FastAPI application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api import arena, guard, health, results
from app.api.jobs import JobManager
from app.config import export_env_file, get_settings
from app.db.repositories import Repository
from app.db.session import get_engine
from app.lab import Lab
from app.llm import Transport
from app.providers import prepare


def create_app(transport: Transport | None = None) -> FastAPI:
    """Tests pass a `transport` to replace the real models."""
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        export_env_file()
        sessions = async_sessionmaker(get_engine(), expire_on_commit=False)
        lab = Lab(settings, Repository(sessions), transport)
        await lab.load_learned_rules()
        app.state.lab = lab
        app.state.jobs = JobManager(lab.bus)
        if transport is None:
            lab.problem = await prepare(lab.models.values())
        yield
        await app.state.jobs.stop()
        await get_engine().dispose()

    app = FastAPI(title="PurpleLoop", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for module in (health, arena, results, guard):
        app.include_router(module.router)
    return app


app = create_app()
