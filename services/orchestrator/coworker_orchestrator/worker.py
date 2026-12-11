"""Worker process: ``python -m coworker_orchestrator.worker``.

Polls the job queue and executes one job at a time. Run several processes for
parallelism across projects; each project only ever has one active job.
"""

from __future__ import annotations

import logging
import os
import signal
import socket
import time
from datetime import timedelta

from coworker_core.db import session_scope

from . import jobs
from .bootstrap import build_services
from .engine import run_next

logger = logging.getLogger("coworker.worker")
_running = True


def _stop(signum, _frame) -> None:  # pragma: no cover - signal handler
    global _running
    logger.info("received signal %s; finishing current job then stopping", signum)
    _running = False


def _prepare_toolchain(services) -> None:  # pragma: no cover - needs network and node
    """Install the build toolchain on first start so Development/QA do not fail later."""
    from coworker_execution import toolchain

    if toolchain.is_ready(services.settings.toolchain_dir):
        return
    logger.warning("build toolchain missing; installing it now (first start only, needs internet)")
    try:
        toolchain.ensure(services.settings)
        logger.info("build toolchain installed")
    except Exception as exc:  # noqa: BLE001 - keep the worker alive; the API reports the problem
        logger.error("could not install the build toolchain: %s. Fix it, then run: python -m coworker_execution.toolchain", exc)


def main() -> None:  # pragma: no cover - process entry point
    logging.basicConfig(level=os.environ.get("COWORKER_LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    services = build_services()
    _prepare_toolchain(services)
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    lease = timedelta(seconds=services.settings.sandbox_timeout_seconds * 20)
    with session_scope(services.session_factory) as session:
        recovered = jobs.recover_stale(session, lease)
    if recovered:
        logger.warning("re-queued %s stale job(s)", recovered)
    logger.info("worker %s started (provider=%s)", worker_id, services.settings.model_provider)
    while _running:
        job_id = run_next(services, worker_id)
        if job_id is None:
            time.sleep(services.settings.worker_poll_interval_seconds)
        else:
            logger.info("finished job %s", job_id)


if __name__ == "__main__":  # pragma: no cover
    main()
