import logging
import queue
import threading
from typing import Optional

from PySide6.QtCore import QObject, QThread, Slot

from src.process.base import DriverProcess
from src.process.tuple import SignalResponse, MultiSignalResponse, MatchResponse, ProgressResponse
from src.utils.signal import BetSysSignal

_logger = logging.getLogger(__name__)


class DriverProcessReader(QObject):
    def __init__(
        self,
        process: DriverProcess,
        signal_event,          # Signal(EventCode, Signal, MatchDetails, DriverCode)
        multi_signal_event,    # Signal(EventCode, MultiSignal, list, list, DriverCode)
        match_event,           # Signal(EventCode, list, DriverCode)
        parent: Optional[QObject] = None
    ) -> None:
        super().__init__(parent)
        self._process = process
        self._signals = BetSysSignal()
        self._signal_event = signal_event
        self._multi_signal_event = multi_signal_event
        self._match_event = match_event
        self._stop = threading.Event()
        self._thread = QThread()
        self.moveToThread(self._thread)
        self._thread.started.connect(self._loop)

    def start(self) -> None:
        if not self._thread.isRunning():
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.quit()
        self._thread.terminate()

    @Slot()
    def _loop(self) -> None:
        p = self._process
        while not self._stop.is_set():
            level = logging.getLogger().getEffectiveLevel()
            got_any = False

            try:
                while True:
                    entry = p.logging_queue.get_nowait()
                    got_any = True
                    if entry.level_no >= level:
                        _logger.handle(logging.LogRecord(
                            name=entry.name, level=entry.level_no,
                            pathname=entry.filename, lineno=entry.line_no,
                            msg=entry.msg, args=(), exc_info=None,
                        ))
            except queue.Empty:
                pass
            except (EOFError, OSError, ValueError):
                return None

            for q, emit in (
                    (p.signals_queue, self._emit_signal),
                    (p.multi_signals_queue, self._emit_multi),
                    (p.matches_queue, self._emit_match),
                    (p.progress_queue, self._emit_progress),
            ):
                try:
                    while True:
                        emit(q.get_nowait())
                        got_any = True
                except queue.Empty:
                    continue
                except (EOFError, OSError, ValueError):
                    return None

            if not got_any:
                self._stop.wait(0.01)

    def _emit_signal(self, r: SignalResponse) -> None:
        self._signal_event.emit(r.event_code, r.signal, r.match, r.driver_code)

    def _emit_multi(self, r: MultiSignalResponse) -> None:
        self._multi_signal_event.emit(
            r.event_code, r.multi_signal, r.signals, r.matches, r.driver_code
        )

    def _emit_match(self, r: MatchResponse) -> None:
        self._match_event.emit(r.event_code, r.matches, r.driver_code)

    def _emit_progress(self, r: ProgressResponse) -> None:
        self._signals.update_progress.emit(r.value, r.max_value, r.driver_code)
