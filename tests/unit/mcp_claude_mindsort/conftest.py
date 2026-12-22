"""
Inc B (M1 part 3 follow-up): create_app() now calls shared.logging.configure_logging
(D-13), which sets structlog's cache_logger_on_first_use=True and reconfigures stdlib
logging process-wide. Tests in this folder build the app; without a restore, loggers
first used LATER in the session (e.g. tests/unit/mcp_pg_claude) are cached with that
config and structlog.testing.LogCapture sees nothing — two PG-Claude parity tests
failed in the full run for exactly this reason. Production is unaffected (one
configuration per process at startup).
"""

import logging

import pytest
import structlog


@pytest.fixture(autouse=True)
def _restore_logging_configuration():
    saved_structlog = structlog.get_config()
    root = logging.getLogger()
    saved_level, saved_handlers = root.level, list(root.handlers)
    access = logging.getLogger("uvicorn.access")
    saved_access = (access.disabled, access.propagate)
    yield
    structlog.configure(**saved_structlog)
    root.setLevel(saved_level)
    for h in list(root.handlers):
        if h not in saved_handlers:
            root.removeHandler(h)
    access.disabled, access.propagate = saved_access
