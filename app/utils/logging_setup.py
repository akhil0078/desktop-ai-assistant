"""Application-owned handlers with one lifetime per run."""

import logging
from contextlib import contextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path


@contextmanager
def application_logger(directory: Path, level: str):
    directory.mkdir(parents=True, exist_ok=True)
    logger = logging.Logger("desktop_assistant", level)
    logger.propagate = False
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    try:
        logger.addHandler(logging.StreamHandler())
        logger.addHandler(RotatingFileHandler(
            directory / "assistant.log", maxBytes=1_048_576, backupCount=3, encoding="utf-8"
        ))
        for handler in logger.handlers:
            handler.setFormatter(formatter)
        yield logger
    finally:
        for handler in logger.handlers[:]:
            logger.removeHandler(handler)
            handler.close()
