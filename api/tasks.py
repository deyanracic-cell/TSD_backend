import time
import logging

from nevada.celery import app


logger = logging.getLogger(__name__)


@app.task()
def sleep_task(sleep_time=10):
    logger.info(f"sleep_task: таск запущен на {sleep_time} сек.")
    for i in range(sleep_time):
        time.sleep(1)
        logger.info(f"sleep_task: прошло {i} сек.")
    logger.info("sleep_task: таск завершен.")


@app.task()
def periodic_sleep_task(sleep_time=10):
    logger.info(f"periodic_sleep_task: таск запущен на {sleep_time} сек.")
    for i in range(sleep_time):
        time.sleep(1)
        logger.info(f"periodic_sleep_task: прошло {i} сек.")
    logger.info("periodic_sleep_task: таск завершен.")
