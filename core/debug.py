import logging

logger = logging.getLogger("MyBot.Debug")

def setup_debug(enabled: bool):
    if enabled:
        logging.basicConfig(level=logging.DEBUG, format='%(asctime)s [%(levelname)s] %(name)s: %(message)s')
        logger.setLevel(logging.DEBUG)
    else:
        logger.setLevel(logging.INFO)

def debug_log(module: str, message: str):
    logger.debug(f"[{module}] {message}")