"""FastAPI application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api import arena, guard, health, results
from app.api.jobs import JobManager
from app.config import export_env_file, get_settings
from app.db.jobs import JobStore
from app.db.repositories import Repository
from app.db.session import get_engine
from app.lab import Lab
from app.limits import DailyLimit
from app.llm import Transport
from app.providers import call_model, prepare


def create_app(transport: Transport | None = None) -> FastAPI:
    """Tests pass a `transport` to replace the real models."""
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        export_env_file()
        sessions = async_sessionmaker(get_engine(), expire_on_commit=False)
        repository = Repository(sessions)
        lab = Lab(settings, repository, DailyLimit(transport or call_model, repository, settings))
        app.state.lab = lab
        app.state.job_store = JobStore(sessions)
        app.state.jobs = JobManager(app.state.job_store, lab.bus, settings.job_max_seconds)
        if transport is None:
            lab.problem = await prepare(lab.models.values())
        yield
        await app.state.jobs.stop()
        await get_engine().dispose()

    app = FastAPI(title="Inoculate", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Location"],
    )
    for module in (health, arena, results, guard):
        app.include_router(module.router)
    return app


app = create_app()
