"""Runs one background job at a time, so a public demo cannot pile up paid model calls."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from app.events import EventBus, JobFinished
from app.learn.learner import LearningError
from app.llm import LLMError

log = logging.getLogger(__name__)


class JobBusyError(Exception):
    pass


class JobManager:
    def __init__(self, bus: EventBus) -> None:
        self._bus = bus
        self._task: asyncio.Task[None] | None = None
        self.current: str | None = None

    def start(self, name: str, work: Callable[[], Awaitable[object]]) -> None:
        if self._task and not self._task.done():
            raise JobBusyError(f"'{self.current}' is still running. Wait until it has finished.")
        self.current = name
        self._task = asyncio.create_task(self._run(name, work))

    async def _run(self, name: str, work: Callable[[], Awaitable[object]]) -> None:
        error: str | None = None
        try:
            await work()
        except (LLMError, LearningError) as problem:  # expected, and written for the user
            error = str(problem)
        except Exception:  # a bug: log it, and keep internals out of the public stream
            log.exception("job_failed name=%s", name)
            error = "The job failed. The server log has the details."
        finally:
            self.current = None
            self._bus.publish(JobFinished(run_id="", job=name, error=error))

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
