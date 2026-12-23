"""Keeps background jobs and their events in the database.

The API can run on several servers, and each of them can disappear at any moment. So the database,
and not a server, knows which job is running, and every server can show what happens in it.
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import JobEventRow, JobRow
from app.events import Event, JobFinished

_LOST_AFTER = timedelta(seconds=30)  # a job shows every few seconds that it is alive
_KEEP_EVENTS_FOR = timedelta(hours=1)  # only for live viewers: finished runs keep their own trace


class JobBusyError(Exception):
    """Another job is running. The message is shown to the user."""


class JobLostError(Exception):
    """The job was given up because its server did not answer for too long."""


class JobStore:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def start(self, name: str) -> int:
        """Take the one place for a running job. Returns the id of the new job."""
        await self.close_lost()
        job = JobRow(name=name, running=True)
        old = select(JobRow.id).where(JobRow.started_at < datetime.now(UTC) - _KEEP_EVENTS_FOR)
        try:
            async with self._sessions.begin() as session:
                session.add(job)
                await session.execute(delete(JobEventRow).where(JobEventRow.job_id.in_(old)))
        except IntegrityError as error:
            raise JobBusyError("Another run is still going. Wait until it has finished.") from error
        return job.id

    async def keep_alive(self, job_id: int, event: Event | None = None) -> None:
        """Show that a running job is alive, and store what has happened in it."""
        async with self._sessions.begin() as session:
            alive = await session.scalar(
                update(JobRow)
                .where(JobRow.id == job_id, JobRow.running.is_(True))
                .values(alive_at=datetime.now(UTC))
                .returning(JobRow.id)
            )
            if alive is None:
                raise JobLostError(f"job {job_id} was given up")
            if event:
                session.add(_row(job_id, event))

    async def finish(self, job_id: int, error: str | None) -> None:
        await self._end(error, JobRow.id == job_id)

    async def close_lost(self) -> None:
        """End a job whose server has disappeared, so that it does not block the next one."""
        await self._end(
            "The server stopped in the middle of this run. Please try again.",
            JobRow.alive_at < datetime.now(UTC) - _LOST_AFTER,
        )

    async def _end(self, error: str | None, which: ColumnElement[bool]) -> None:
        """Free the place for the next job and tell every viewer, both in one step."""
        async with self._sessions.begin() as session:
            ended = await session.execute(
                update(JobRow)
                .where(JobRow.running.is_(True), which)
                .values(running=None, error=error, alive_at=datetime.now(UTC))
                .returning(JobRow.id, JobRow.name)
            )
            for job_id, name in ended.all():
                session.add(_row(job_id, JobFinished(run_id="", job=name, error=error)))

    async def get(self, job_id: int) -> JobRow | None:
        async with self._sessions() as session:
            return await session.get(JobRow, job_id)

    async def running(self) -> JobRow | None:
        query = select(JobRow).where(
            JobRow.running.is_(True), JobRow.alive_at >= datetime.now(UTC) - _LOST_AFTER
        )
        async with self._sessions() as session:
            return await session.scalar(query)

    async def events(self, job_id: int, after: int = 0) -> Sequence[JobEventRow]:
        """What has happened in a job since the event with the id `after`, oldest first."""
        query = (
            select(JobEventRow)
            .where(JobEventRow.job_id == job_id, JobEventRow.id > after)
            .order_by(JobEventRow.id)
        )
        async with self._sessions() as session:
            return (await session.scalars(query)).all()


def _row(job_id: int, event: Event) -> JobEventRow:
    return JobEventRow(job_id=job_id, event=event.model_dump(mode="json"))
