import logging
import threading
import time
from typing import Callable

from app.db import SessionLocal
from app.queue import RedisQueue

logger = logging.getLogger(__name__)


class WorkerThread:
    def __init__(self, db_factory: Callable[[], SessionLocal], queue: RedisQueue):
        self.db_factory = db_factory
        self.queue = queue
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self.run, daemon=True)

    def start(self) -> None:
        if not self._thread.is_alive():
            self._thread.start()
            logger.info('Notification delivery worker started')

    def stop(self) -> None:
        self._stop_event.set()
        self._thread.join(timeout=5)
        logger.info('Notification delivery worker stopped')

    def run(self) -> None:
        from app.service import DeliveryWorker

        worker = DeliveryWorker(self.db_factory, self.queue)
        while not self._stop_event.is_set():
            processed = worker.process_next()
            if not processed:
                time.sleep(0.5)
