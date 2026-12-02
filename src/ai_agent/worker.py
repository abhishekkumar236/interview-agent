"""
The background worker: `uv run ai-agent-worker`. Runs next to the API, as many copies as
needed; the database queue makes sure each document is processed by one worker at a time.
"""

import asyncio
import contextlib
import logging
import signal

from ai_agent.core.config import get_settings
from ai_agent.core.logging import configure_logging
from ai_agent.db.database import Database
from ai_agent.modules.documents import build_document_processor
from ai_agent.modules.documents.dependencies import get_embedder
from ai_agent.modules.documents.processor import DocumentProcessor

logger = logging.getLogger(__name__)


class Worker:
    """Takes jobs until told to stop; waits `poll_seconds` whenever the queue is empty."""

    def __init__(self, processor: DocumentProcessor, poll_seconds: float) -> None:
        self._processor = processor
        self._poll_seconds = poll_seconds

    async def run(self, stop: asyncio.Event) -> None:
        logger.info("worker started")
        while not stop.is_set():
            try:
                busy = await self._processor.process_next()
            except Exception:
                # e.g. the database is down. Log it and keep going: one failure must not
                # kill the worker, and a job it held is picked up again when its lease ends.
                logger.exception("worker step failed")
                busy = False
            if not busy:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=self._poll_seconds)
        logger.info("worker stopped")


async def _run() -> None:
    settings = get_settings()
    database = Database(
        settings.database_url.get_secret_value(),
        pool_size=2,
        timeout_seconds=settings.database_timeout_seconds,
    )
    stop = asyncio.Event()
    # On Linux (Docker), SIGTERM finishes the current job, then stops. Windows has no
    # signal handlers in asyncio; Ctrl+C stops at once and the lease covers the job.
    with contextlib.suppress(NotImplementedError):
        loop = asyncio.get_running_loop()
        loop.add_signal_handler(signal.SIGTERM, stop.set)
        loop.add_signal_handler(signal.SIGINT, stop.set)

    processor = build_document_processor(database, get_embedder(), settings)
    try:
        await Worker(processor, settings.worker_poll_seconds).run(stop)
    finally:
        await database.dispose()


def main() -> None:
    configure_logging(get_settings().log_level)
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(_run())
