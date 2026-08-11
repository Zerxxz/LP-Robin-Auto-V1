import logging
from logging.handlers import RotatingFileHandler
from rich.logging import RichHandler
from pathlib import Path
from config import config

def setup_logger(name: str = "rh-lp-agent") -> logging.Logger:
    Path("logs").mkdir(exist_ok=True)
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, config.log_level.upper(), logging.INFO))
    logger.handlers.clear()

    console = RichHandler(rich_tracebacks=True, show_path=False, markup=True)
    console.setLevel(logging.INFO)
    logger.addHandler(console)

    file_handler = RotatingFileHandler(
        f"logs/{name}.log", maxBytes=10_000_000, backupCount=5
    )
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)-8s | %(message)s")
    )
    logger.addHandler(file_handler)
    return logger

log = setup_logger()
