"""Shared dependencies of the API routes."""

import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status

from app.api.jobs import JobManager
from app.lab import Lab


def get_lab(request: Request) -> Lab:
    lab: Lab = request.app.state.lab
    return lab


def get_jobs(request: Request) -> JobManager:
    jobs: JobManager = request.app.state.jobs
    return jobs


LabDep = Annotated[Lab, Depends(get_lab)]
JobsDep = Annotated[JobManager, Depends(get_jobs)]


def require_token(lab: LabDep, authorization: Annotated[str, Header()] = "") -> None:
    """Protects routes that spend money. Open when no token is configured."""
    expected = lab.settings.api_token
    if expected and not secrets.compare_digest(
        authorization.encode(), f"Bearer {expected}".encode()
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "This action needs the API token.")
