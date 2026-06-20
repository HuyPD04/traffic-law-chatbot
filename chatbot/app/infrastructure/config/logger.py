
import sys
from typing import Optional
from loguru import logger
from pathlib import Path

def setup_logger(
    log_level: str = "INFO",
    log_file: Optional[str] = None,
    json_format: bool = False,
    enable_backtrace: bool = True,
    enable_diagnose: bool = True
) -> None:
    logger.remove()
    
    if json_format:
        log_format = (
            "{{\"time\": \"{time:YYYY-MM-DD HH:mm:ss.SSS}\", "
            "\"level\": \"{level}\", "
            "\"module\": \"{name}\", "
            "\"function\": \"{function}\", "
            "\"line\": {line}, "
            "\"message\": \"{message}\"}}"
        )
    else:
        log_format = (
            "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
            "<level>{message}</level>"
        )
    
    logger.add(
        sys.stderr,
        format=log_format,
        level=log_level,
        colorize=not json_format,
        backtrace=enable_backtrace,
        diagnose=enable_diagnose,
        enqueue=True
    )
    
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        
        logger.add(
            log_file,
            format=log_format if json_format else (
                "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | "
                "{name}:{function}:{line} | {message}"
            ),
            level=log_level,
            rotation="100 MB",
            retention="30 days",
            compression="zip",
            backtrace=enable_backtrace,
            diagnose=enable_diagnose,
            enqueue=True
        )
    
    logger.info(
        "Logger initialized",
        level=log_level,
        json_format=json_format,
        log_file=log_file
    )

def get_logger(name: str):
    return logger.bind(name=name)
