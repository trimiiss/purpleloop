"""Runs the jobs behind the buttons, one at a time, so a public demo cannot pile up paid calls."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.db.jobs import JobStore
from app.events import Event, EventBus
from app.learn.learner import LearningError
from app.llm import LLMError

log = logging.getLogger(__name__)

_ALIVE_SECONDS = 5  # how often a job shows that it is alive while nothing happens in it

Work = Callable[[], Awaitable[object]]


@dataclass(frozen=True)
class Job:
    id: int
    task: asyncio.Task[None]


class JobManager:
    def __init__(self, store: JobStore, bus: EventBus, max_seconds: float) -> None:
        self._store = store
        self._bus = bus
        self._max_seconds = max_seconds
        self._job: Job | None = None

    async def start(self, name: str, work: Work) -> Job:
        """Raises JobBusyError while another job is running, on this server or on any other."""
        job_id = await self._store.start(name)
        await self.stop()  # an earlier job that is still here was given up by the database
        self._job = Job(job_id, asyncio.create_task(self._run(job_id, work)))
        return self._job

    async def stop(self) -> None:
        if self._job:
            self._job.task.cancel()
            await asyncio.wait({self._job.task})

    async def _run(self, job_id: int, work: Work) -> None:
        """Do the work, while a second task stores what happens for everyone who watches."""
        try:
            with self._bus.subscribe() as events:
                async with asyncio.TaskGroup() as group:
                    recorder = group.create_task(self._record(job_id, events))
                    error = await self._do(work)
                    await events.join()  # every event is stored before the job counts as done
                    recorder.cancel()
            await self._store.finish(job_id, error)
        except Exception:  # the job was given up, or the database cannot be reached
            log.exception("job_abandoned id=%d", job_id)

    async def _do(self, work: Work) -> str | None:
        """Returns what went wrong, in words for the visitor."""
        try:
            async with asyncio.timeout(self._max_seconds):
                await work()
        except TimeoutError:
            return "This run took too long and was stopped."
        except (LLMError, LearningError) as problem:  # expected, and written for the visitor
            return str(problem)
        except Exception:  # a bug: log it, and keep internals out of the public stream
            log.exception("job_failed")
            return "The job failed. The server log has the details."
        return None

    async def _record(self, job_id: int, events: asyncio.Queue[Event]) -> None:
        while True:
            try:
                event = await asyncio.wait_for(events.get(), _ALIVE_SECONDS)
            except TimeoutError:
                await self._store.keep_alive(job_id)
            else:
                await self._store.keep_alive(job_id, event)
                events.task_done()
