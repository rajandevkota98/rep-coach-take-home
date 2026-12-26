"""The logger, and one log file per command."""

import logging
import sys
import traceback
from datetime import datetime

from rep_coach.constant import LOG_FORMAT, LOG_LEVEL, LOGS_DIR
from rep_coach.helpers.errors import RepCoachError, describe

logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT, datefmt="%H:%M:%S")
for noisy in ("httpx", "httpx2", "httpcore", "mcp"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
log = logging.getLogger("rep_coach")


def log_crash(kind, err, stack):
    """Log an exception that nobody caught. Our own errors are one line, bugs also show the stack."""
    if not issubclass(kind, Exception):
        sys.__excepthook__(kind, err, stack)
    elif issubclass(kind, RepCoachError):
        log.error(describe(err))
    else:
        log.critical("%s\n%s", describe(err), "".join(traceback.format_tb(stack)))


def save_logs(command):
    """Write every log message, warning and crash to logs/<date and time>_<command>.log.

    Args:
        command: The name of the running command, such as "run".
    """
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    path = LOGS_DIR / f"{datetime.now():%Y-%m-%d_%H-%M-%S}_{command}.log"
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    logging.getLogger().addHandler(handler)
    logging.captureWarnings(True)
    sys.excepthook = log_crash
