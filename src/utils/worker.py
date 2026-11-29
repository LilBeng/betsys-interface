import logging
from typing import Callable, Optional, Any

from PySide6.QtCore import Signal, QObject, QThread, Slot

_logger = logging.getLogger(__name__)


class Worker(QObject):
    started = Signal()
    _finished = Signal(object)
    _failed = Signal(object)

    def __init__(self, thread: QThread) -> None:
        super().__init__()
        self._thread = thread

        self._func: Optional[Callable] = None
        self._args: tuple = ()
        self._kwargs: dict = {}

        self._on_success: Optional[Callable] = None
        self._on_error: Optional[Callable] = None

        self._is_running = False

        self.moveToThread(self._thread)

        self._thread.started.connect(self._run)

    @property
    def is_running(self) -> bool:
        return self._is_running

    def start(
        self,
        func: Callable,
        *args: Any,
        on_success: Optional[Callable] = None,
        on_error: Optional[Callable] = None,
        **kwargs: Any,
    ) -> None:
        if self._is_running:
            raise RuntimeError("Worker is already running")

        self._func = func
        self._args = args
        self._kwargs = kwargs
        self._on_success = on_success
        self._on_error = on_error
        self._is_running = True

        if on_success is not None:
            self._finished.connect(on_success)
        if on_error is not None:
            self._failed.connect(on_error)

        self._thread.start()

    @Slot()
    def _run(self) -> None:
        func = self._func
        args = self._args
        kwargs = self._kwargs

        try:
            self.started.emit()
            result = func(*args, **kwargs)
        except Exception as exc:
            _logger.exception("Worker task failed")
            self._failed.emit(exc)
        else:
            self._finished.emit(result)
        finally:
            self._cleanup()
            self._thread.quit()

    def _cleanup(self) -> None:
        if self._on_success is not None:
            try:
                self._finished.disconnect(self._on_success)
            except (RuntimeError, TypeError):
                _logger.debug("on_success already disconnected")
            finally:
                self._on_success = None

        if self._on_error is not None:
            try:
                self._failed.disconnect(self._on_error)
            except (RuntimeError, TypeError):
                _logger.debug("on_error already disconnected")
            finally:
                self._on_error = None

        self._func = None
        self._args = ()
        self._kwargs = {}
        self._is_running = False
