import logging
import queue
import threading
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal, Slot, QTimer, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QComboBox,
    QPlainTextEdit,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from src.dialogs.error import ErrorDialog
from src.utils.colors import LEVEL_COLORS

_logger = logging.getLogger(__name__)

_LOG_FORMAT = "%(asctime)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s"

_LEVEL_NAMES: tuple[tuple[str, str], ...] = (
    ("DEBUG", "Отладка"),
    ("INFO", "Информация"),
    ("WARNING", "Внимание"),
    ("ERROR", "Ошибка"),
    ("CRITICAL", "Критическая ошибка"),
)


class _Emitter(QObject):
    record_ready = Signal(object)


class _QtHandler(logging.Handler):

    def __init__(self, emitter: _Emitter) -> None:
        super().__init__()
        self._emitter = emitter

    def emit(self, record: logging.LogRecord) -> None:
        self._emitter.record_ready.emit(record)


class _FileWriter(threading.Thread):

    _STOP = object()

    def __init__(self, path: Path, formatter: logging.Formatter) -> None:
        super().__init__(name="LogWidget-FileWriter", daemon=True)
        self._path = path
        self._formatter = formatter
        self._queue: queue.Queue[object] = queue.Queue()

    def submit(self, record: logging.LogRecord) -> None:
        self._queue.put(record)

    def stop(self) -> None:
        self._queue.put(self._STOP)

    def run(self) -> None:
        while True:
            item: Any = self._queue.get()
            if item is self._STOP:
                return
            try:
                line = self._formatter.format(item)
                with open(self._path, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
            except Exception as exception:
                _logger.exception(f"LogWidget: file writer failed - {exception}")


class LogWidget(QWidget):

    _FLUSH_INTERVAL_MS = 50
    _FLUSH_BATCH = 200
    _SCROLL_INTERVAL_MS = 100
    _AUTOSCROLL_THRESHOLD = 2

    def __init__(
        self,
        max_lines: int,
        error_log_file: str,
        base_level: str = "INFO",
        *args,
        **kwargs,
    ) -> None:
        super().__init__(*args, **kwargs)
        self._max_lines = max_lines
        self._error_log_file = Path(error_log_file)
        self._root = logging.getLogger()
        self._formatter = logging.Formatter(_LOG_FORMAT)

        self._buffer: list[logging.LogRecord] = []
        self._pending_scroll = False
        self._autoscroll = True
        self._closed = False

        self._build_ui(base_level)

        # Мост logging → GUI
        self._emitter = _Emitter()
        self._emitter.record_ready.connect(
            self._on_record, Qt.ConnectionType.QueuedConnection
        )

        self._handler = _QtHandler(self._emitter)
        self._handler.setFormatter(self._formatter)
        self._root.addHandler(self._handler)

        # Файловый писатель для ERROR
        self._file_writer = _FileWriter(self._error_log_file, self._formatter)
        self._file_writer.start()

        # Таймеры
        self._flush_timer = QTimer(self)
        self._flush_timer.setInterval(self._FLUSH_INTERVAL_MS)
        self._flush_timer.timeout.connect(self._flush)
        self._flush_timer.start()

        self._scroll_timer = QTimer(self)
        self._scroll_timer.setInterval(self._SCROLL_INTERVAL_MS)
        self._scroll_timer.timeout.connect(self._maybe_scroll)
        self._scroll_timer.start()

        self._level.setCurrentIndex(self._current_level_index)

    def _build_ui(self, base_level: str) -> None:
        layout = QVBoxLayout(self)

        bar = QToolBar(self)
        self._level = QComboBox(self)
        self._current_level_index = 0

        for index, (level_name, text) in enumerate(_LEVEL_NAMES):
            self._level.addItem(self.tr(text), level_name)
            if level_name == base_level:
                self._current_level_index = index
        self._level.currentIndexChanged.connect(self._change_log_level)

        self._text = QPlainTextEdit(self)
        self._text.setReadOnly(True)
        self._text.setMaximumBlockCount(self._max_lines)
        self._text.verticalScrollBar().valueChanged.connect(self._on_scroll_changed)

        clear = QAction(
            icon=QIcon(":/resources/icons/delete.png"),
            text=self.tr("Очистить"),
            parent=self,
        )
        clear.triggered.connect(self._text.clear)

        open_error = QAction(
            icon=QIcon(":/resources/icons/export.png"),
            text=self.tr("Открыть файл с ошибками"),
            parent=self,
        )
        open_error.triggered.connect(self._open_error_file)

        bar.addWidget(self._level)
        bar.addAction(open_error)
        bar.addAction(clear)

        layout.addWidget(bar)
        layout.addWidget(self._text)

        self._format_cache: dict[int, QTextCharFormat] = {}

    def _format_for(self, level: int) -> QTextCharFormat:
        fmt = self._format_cache.get(level)
        if fmt is None:
            fmt = QTextCharFormat()
            fmt.setForeground(LEVEL_COLORS.get(level, QColor(0, 0, 0)))
            self._format_cache[level] = fmt
        return fmt

    @Slot(int)
    def _change_log_level(self, index: int) -> None:
        level_name = self._level.itemData(index)
        self._root.setLevel(getattr(logging, level_name))

    @Slot(object)
    def _on_record(self, record: logging.LogRecord) -> None:
        self._buffer.append(record)
        if len(self._buffer) >= self._FLUSH_BATCH:
            self._flush()

    @Slot()
    def _flush(self) -> None:
        if not self._buffer:
            return

        buffer, self._buffer = self._buffer, []
        current_level = self._root.getEffectiveLevel()

        cursor = self._text.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)

        for record in buffer:
            if record.levelno >= logging.ERROR:
                self._file_writer.submit(record)
            if record.levelno < current_level:
                continue

            msg = self._formatter.format(record)
            cursor.insertText(msg + "\n", self._format_for(record.levelno))

        self._text.setTextCursor(cursor)
        self._pending_scroll = True

    @Slot(int)
    def _on_scroll_changed(self, value: int) -> None:
        bar = self._text.verticalScrollBar()
        self._autoscroll = value >= bar.maximum() - self._AUTOSCROLL_THRESHOLD

    @Slot()
    def _maybe_scroll(self) -> None:
        if self._autoscroll and self._pending_scroll:
            self._text.ensureCursorVisible()
            self._pending_scroll = False

    @Slot()
    def _open_error_file(self) -> None:
        ErrorDialog(str(self._error_log_file), self).exec()

    def closeEvent(self, event) -> None:
        if not self._closed:
            self._closed = True

            self._flush_timer.stop()
            self._scroll_timer.stop()
            self._flush()

            self._root.removeHandler(self._handler)
            self._handler.close()

            self._file_writer.stop()
            self._file_writer.join()

        super().closeEvent(event)
