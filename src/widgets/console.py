import json
import logging
from typing import Any

from PySide6.QtCore import Qt, Signal as pysideSignal, QStandardPaths
from PySide6.QtGui import QAction, QIcon, QFont
from PySide6.QtGui import QTextCursor, QKeyEvent
from PySide6.QtWidgets import QPlainTextEdit, QVBoxLayout, QWidget, QFileDialog
from PySide6.QtWidgets import QToolBar
from betsys import DriverCode, CheckPoint, BetSysModel, ObjectTypeCode

from src.utils.service import MultiWidgetService
from src.utils.signal import BetSysSignal

_logger = logging.getLogger(__name__)


class ConsolePlainText(QPlainTextEdit):
    execute_command = pysideSignal(str)

    PROMPT = "> "

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)

        self.setFont(QFont("Consolas", 12))
        self.setReadOnly(True)
        self.setPlaceholderText(self.tr("Для ввода команды нажмите Enter ..."))

        self.command_mode = False
        self.command_start_pos = 0
        self.command_line_start = 0

        self._history: list[str] = []
        self._history_index: int | None = None
        self._draft: str = ""

        self._completions = [
            "help",
            "clear",
            "football/",
            "hockey/",
            "volleyball/",
        ]
        self._sub_completions = {
            "football/": ["get_object/", "get_object_ids/"],
            "hockey/": ["get_object/", "get_object_ids/"],
            "volleyball/": ["get_object/", "get_object_ids/"],
        }

    def add_text(self, text: str) -> None:
        scrollbar = self.verticalScrollBar()
        at_bottom = scrollbar.value() == scrollbar.maximum()

        self.setReadOnly(False)
        try:
            cursor = self.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            self.setTextCursor(cursor)

            if self.toPlainText():
                self.insertPlainText("\n\n" + text)
            else:
                self.insertPlainText(text)
        finally:
            self.setReadOnly(True)

        if at_bottom:
            self.ensureCursorVisible()

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        modifiers = event.modifiers()
        ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)

        # Ctrl+L — очистка (работает всегда, как в терминале).
        if ctrl and key == Qt.Key.Key_L:
            self.clear()
            return None

        # Enter / Return.
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not self.command_mode:
                self._enter_command_mode()
            else:
                command = self.get_command_text()
                if command:
                    self._remember(command)
                    self._exit_command_mode(clear_line=False)
                    self.execute_command.emit(command)
                else:
                    self._exit_command_mode(clear_line=True)
            return None

        # Дальнейшая обработка — только в режиме ввода команды.
        if not self.command_mode:
            return super().keyPressEvent(event)

        # Esc / Ctrl+C без выделения — отмена ввода.
        if key == Qt.Key.Key_Escape:
            self._exit_command_mode(clear_line=True)
            return None
        if ctrl and key == Qt.Key.Key_C and not self.textCursor().hasSelection():
            self._exit_command_mode(clear_line=True)
            return None

        # История.
        if key == Qt.Key.Key_Up:
            self._navigate_history(-1)
            return None
        if key == Qt.Key.Key_Down:
            self._navigate_history(+1)
            return None

        # Home — в начало команды.
        if key == Qt.Key.Key_Home and not ctrl:
            cursor = self.textCursor()
            cursor.setPosition(self.command_start_pos)
            self.setTextCursor(cursor)
            return None

        # Tab — автодополнение.
        if key == Qt.Key.Key_Tab:
            self._complete()
            return None

        # Backspace не должен залезать в "> ".
        if key == Qt.Key.Key_Backspace:
            if self.textCursor().position() <= self.command_start_pos:
                return None

        # Delete не должен залезать левее начала команды.
        if key == Qt.Key.Key_Delete:
            if self.textCursor().position() < self.command_start_pos:
                return None

        # Не даём курсору уйти левее начала команды (стрелки/клик уже отработали).
        cursor = self.textCursor()
        if cursor.position() < self.command_start_pos:
            cursor.setPosition(self.command_start_pos)
            self.setTextCursor(cursor)

        return super().keyPressEvent(event)

    def _enter_command_mode(self) -> None:
        self.setReadOnly(False)
        self.command_mode = True

        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.setTextCursor(cursor)

        prefix = "\n\n" if self.toPlainText() else ""
        self.insertPlainText(prefix + self.PROMPT)

        self.command_line_start = self.textCursor().position() - len(self.PROMPT)
        self.command_start_pos = self.textCursor().position()

        self._history_index = None
        self._draft = ""
        self.ensureCursorVisible()

    def _exit_command_mode(self, clear_line: bool) -> None:
        if clear_line:
            cursor = self.textCursor()
            cursor.setPosition(self.command_line_start)
            cursor.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()

        self.command_mode = False
        self.setReadOnly(True)
        self._history_index = None
        self._draft = ""
        self.ensureCursorVisible()

    def _cancel_command(self) -> None:
        self._exit_command_mode(clear_line=True)

    def _remember(self, command: str) -> None:
        if not self._history or self._history[-1] != command:
            self._history.append(command)

    def _navigate_history(self, step: int) -> None:
        if not self._history:
            return

        if self._history_index is None:
            self._draft = self.get_command_text()
            self._history_index = len(self._history)

        new_index = self._history_index + step
        new_index = max(0, min(new_index, len(self._history)))
        self._history_index = new_index

        text = self._draft if new_index == len(self._history) else self._history[new_index]
        self._replace_command(text)

    def _replace_command(self, text: str) -> None:
        cursor = self.textCursor()
        cursor.setPosition(self.command_start_pos)
        cursor.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(text)
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.setTextCursor(cursor)

    def _complete(self) -> None:
        prefix = self.get_command_text()
        if not prefix:
            return

        # Уже есть один "/" — дополняем второй сегмент.
        if prefix.count("/") == 1 and prefix.endswith("/"):
            candidates = self._sub_completions.get(prefix, [])
        else:
            candidates = [c for c in self._completions if c.startswith(prefix)]

        if len(candidates) == 1:
            self._replace_command(candidates[0])
        elif candidates:
            common = self._common_prefix(candidates)
            if common and common != prefix:
                self._replace_command(common)

    @staticmethod
    def _common_prefix(items: list[str]) -> str:
        if not items:
            return ""
        prefix = items[0]
        for item in items[1:]:
            while not item.startswith(prefix):
                prefix = prefix[:-1]
                if not prefix:
                    return ""
        return prefix

    def get_command_text(self) -> str:
        cursor = QTextCursor(self.document())
        cursor.setPosition(self.command_start_pos)
        cursor.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        return cursor.selectedText().strip()

    def clear(self) -> None:
        self.command_mode = False
        self.command_start_pos = 0
        self.command_line_start = 0
        self._history_index = None
        self._draft = ""
        self.setReadOnly(True)
        super().clear()


class ConsoleWidget(QWidget):
    """
    Виджет консоли.
    """

    _add_text = pysideSignal(str)

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._types = [
            "MATCH = 0",
            "SCRIPT = 1",
            "SIGNAL = 2",
            "MULTI_SIGNAL = 3",
        ]

        self._commands = [
            "clear",
            "<football, hockey, volleyball>/get_object/<type>/<id>",
            "<football, hockey, volleyball>/get_object_ids/<type>",
        ]

        self._driver_codes = {
            "football": DriverCode.FOOTBALL,
            "hockey": DriverCode.HOCKEY,
            "volleyball": DriverCode.VOLLEYBALL,
        }

        bar = QToolBar(self)

        self._text = ConsolePlainText(self)
        self._text.execute_command.connect(self.execute_command)

        clear = QAction(
            icon=QIcon(":/resources/icons/delete.png"),
            toolTip=self.tr("Очистить"),
            parent=self,
        )
        clear.triggered.connect(self.clear)

        write = QAction(
            icon=QIcon(":/resources/icons/save.png"),
            toolTip=self.tr("Сохранить в файл"),
            parent=self,
        )
        write.triggered.connect(self.write)

        bar.addAction(clear)
        bar.addAction(write)

        layout = QVBoxLayout(self)
        layout.addWidget(bar)
        layout.addWidget(self._text)

        self._add_text.connect(self.add_text)

        self._signals = BetSysSignal()

    def add_text(self, text: str) -> None:
        self._text.add_text(text)

    def clear(self) -> None:
        self._text.clear()

    def write(self) -> None:
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("Сохранить файл"),
            QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation),
            self.tr("Текстовые файлы (*.txt);"),
        )

        if not file_path:
            return

        try:
            with open(file_path, "w", encoding="utf-8") as file:
                file.write(self._text.toPlainText())

            self._signals.show_message.emit(self.tr("Файл сохранен"), 2000)
        except Exception as exception:
            _logger.exception(exception)
            self._signals.show_message.emit(self.tr("Не удалось сохранить файл"), 2000)

    def execute_command(self, command: str) -> None:
        parts = [part.strip() for part in command.split("/")]
        head = parts[0] if parts else ""

        if head == "help":
            obj_types = "\n".join(self._types)
            self.add_text(self.tr("Типы:\n{}").format(obj_types))
            information = "\n".join(f"{i}. {item}" for i, item in enumerate(self._commands, start=1))
            self.add_text(self.tr("Команды:\n{}").format(information))
        elif head == "clear":
            self.clear()
        elif head in self._driver_codes:
            self._execute_driver_command(head, parts[1:])
        else:
            self.add_text(self.tr("Неизвестная команда: {}. Используйте команду help").format(head))

    def _execute_driver_command(self, driver: str, tail: list[str]) -> None:
        if not tail:
            self.add_text(self.tr("Не указана команда. Используйте команду help"))
            return

        sub = tail[0]
        driver_code = self._driver_codes[driver]

        if sub == "get_object":
            if len(tail) < 3:
                self.add_text(self.tr("Использование: {}/get_object/<type>/<id>").format(driver))
                return

            type_code = self._parse_type(tail[1])
            if type_code is None:
                return
            object_id = tail[2]
            if object_id is None:
                return

            self._run_command(driver_code, sub, [type_code, object_id])

        elif sub == "get_object_ids":
            if len(tail) < 2:
                self.add_text(self.tr("Использование: {}/get_object_ids/<type>").format(driver))
                return

            type_code = self._parse_type(tail[1])
            if type_code is None:
                return

            self._run_command(driver_code, sub, [type_code])

        else:
            self.add_text(self.tr("Неизвестная команда: {}. Используйте команду help").format(sub))

    def _parse_type(self, value: str) -> ObjectTypeCode | None:
        try:
            return ObjectTypeCode(int(value))
        except (TypeError, ValueError):
            self.add_text(self.tr("Некорректный тип объекта: {}").format(value))
            return None

    def _parse_int(self, value: str, name: str) -> int | None:
        try:
            return int(value)
        except (TypeError, ValueError):
            self.add_text(self.tr("Некорректное значение {}: {}").format(name, value))
            return None

    def _run_command(self, driver_code: DriverCode, command: str, args: list[Any]) -> None:
        def _on_success(obj: Any) -> None:
            self._add_text.emit(self._format_result(obj))

        def _on_error(exception: Exception) -> None:
            _logger.exception(exception)
            self._add_text.emit(self.tr("Ошибка выполнения команды: {}").format(exception))

        service = MultiWidgetService.get(driver_code)

        service.get_object(
            CheckPoint.__name__,
            command,
            *args,
            on_success=_on_success,
            on_error=_on_error,
        )

    def _format_result(self, obj: Any) -> str:
        if not obj:
            return "..."

        if isinstance(obj, BetSysModel):
            return json.dumps(obj.model_dump(mode="json"), indent=2, ensure_ascii=False)

        if isinstance(obj, dict):
            return "\n".join(f"{key}: {value}" for key, value in obj.items())

        if isinstance(obj, (list, tuple)):
            return "\n".join(f"{i}. {item}" for i, item in enumerate(obj, start=1))

        if isinstance(obj, set):
            return "\n".join(f"{i}. {item}" for i, item in enumerate(sorted(obj, key=repr), start=1))

        if obj is None:
            return self.tr("Объект не найден")

        return str(obj)
