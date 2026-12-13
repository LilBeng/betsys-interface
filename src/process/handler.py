import logging
import queue as _queue
from multiprocessing import Queue

from src.process.tuple import LogEntry


class QueueHandler(logging.Handler):
    def __init__(self, queue: Queue) -> None:
        super().__init__()
        self.queue = queue
        self.setFormatter(logging.Formatter("%(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            self.queue.put_nowait(
                LogEntry(
                    name=record.name,
                    levelname=record.levelname,
                    level_no=record.levelno,
                    msg=msg,
                    filename=record.filename,
                    line_no=record.lineno,
                    created=record.created,
                )
            )
        except _queue.Full:
            pass
