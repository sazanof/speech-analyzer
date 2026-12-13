import uvicorn.logging as u_logging
import logging

from classes.settings import settings

FORMAT: str = "%(levelprefix)s %(asctime)s [%(threadName)s]  [%(name)s]  %(message)s"

log_level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)

logger = logging.getLogger("logger")
logger.setLevel(log_level)
console_handler = logging.StreamHandler()
console_handler.setLevel(log_level)
formatter = u_logging.DefaultFormatter(FORMAT, datefmt="%Y-%m-%d %H:%M:%S")
console_handler.setFormatter(formatter)
logger.addHandler(console_handler)

# faster-whisper не должен спамить DEBUG-ом из недр CTranslate2.
# Свой handler нужен потому, что root-логгер приложением не настраивается.
whisper_logger = logging.getLogger("faster_whisper")
whisper_logger.setLevel(getattr(logging, settings.WHISPER_LOG_LEVEL.upper(), logging.INFO))
whisper_logger.propagate = False
if not whisper_logger.handlers:
    whisper_logger.addHandler(console_handler)


class Logger:
    @staticmethod
    def info(msg: str):
        logger.info(msg)

    @staticmethod
    def warn(msg: str):
        logger.warning(msg)

    @staticmethod
    def err(msg: str | Exception):
        logger.error(msg)

    @staticmethod
    def debug(msg: str):
        logger.debug(msg)
