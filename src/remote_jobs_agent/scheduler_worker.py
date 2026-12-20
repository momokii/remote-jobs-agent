"""Background scheduler thread started by the web app lifespan."""

from __future__ import annotations

import logging
import threading
from typing import Any

from remote_jobs_agent.services.scheduler import SchedulerService

logger = logging.getLogger(__name__)


class SchedulerWorker:
    def __init__(
        self,
        service: SchedulerService,
        *,
        poll_seconds: float = 30.0,
        retention: Any | None = None,
    ) -> None:
        self.service = service
        self.retention = retention
        self.poll_seconds = max(1.0, poll_seconds)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="rja-scheduler", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop_event.wait(self.poll_seconds):
            try:
                self.service.run_due_scans()
            except Exception:
                logger.exception("scheduler tick failed")
            try:
                self.service.delivery.process_outbox()
            except Exception:
                logger.exception("delivery outbox tick failed")
            if self.retention is not None:
                try:
                    self.retention.cleanup()
                except Exception:
                    logger.exception("retention cleanup tick failed")

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None
