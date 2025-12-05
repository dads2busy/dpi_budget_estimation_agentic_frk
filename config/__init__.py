# config/__init__.py
import sys

from loguru import logger

from config.settings import settings

# Remove default logger
logger.remove()

# Add console logger with colors
logger.add(
    sys.stdout,
    format=(
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
        "<level>{message}</level>"
    ),
    level=settings.log_level,
)

# Add file logger with rotation
logger.add(
    settings.logs_dir / "workflow.log",
    rotation="100 MB",
    retention="10 days",
    level=settings.log_level,
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
)

__all__ = ["logger", "settings"]
