from .logger import setup_logger, get_logger
from .settings import settings

logger = get_logger(__name__)

__all__ = ["settings", "logger", "setup_logger", "get_logger"]
