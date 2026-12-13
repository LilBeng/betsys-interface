import logging
from typing import Optional, Union

from PySide6.QtCore import Slot, Qt, QPoint, Signal as pysideSignal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QWidget, QFormLayout, QMenu, QVBoxLayout, QScrollArea, QMessageBox
from betsys import (
    DriverCode,
    MatchFilterDBModel,
    EventCode,
    MatchDetails,
    format_match_details,
    MatchStatusCode,
    SignalTypeCode,
    BetCode,
    Signal,
    get_driver_name,
    MultiSignal
)
from qasync import asyncSlot

from src.dialogs.chat import MultiMatchMessageViewer
from src.dialogs.market import StackedMarketDialog
from src.dialogs.match import MatchDetailsDialog
from src.dialogs.property import CreateSignalDialog
from src.layouts.flow import FlowLayout
from src.utils.lang import AppLang
from src.utils.service import MultiWidgetService
from src.utils.signal import BetSysSignal
from src.widgets.bar import MatchToolBar, SignalToolBar, MultiSignalToolBar
from src.widgets.signal import SignalWidget, MultiSignalWidget
from src.widgets.table import MatchTableWidget

_logger = logging.getLogger(__name__)


class MatchBorder(QWidget):
    def __init__(self, driver_code: DriverCode, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent=parent)
        self._driver_code = driver_code

        self._signals = BetSysSignal()

        self.toolbar = MatchToolBar(parent=self)

        self._table = MatchTableWidget(parent=self)
        self._table.doubleClicked.connect(self.show_match)
        self._table.horizontalHeader().setMinimumSectionSize(150)
        self._table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._table.customContextMenuRequested.connect(self.show_context_menu)

        self._layout = QFormLayout(self)
        self._layout.addWidget(self.toolbar)
        self._layout.addWidget(self._table)

        self.toolbar.filters.currentIndexChanged.connect(self.filter_table)
        self.toolbar.search_input.textChanged.connect(self.on_search)

    @property
    def driver_code(self) -> DriverCode:
        return self._driver_code

    @Slot(str)
    def on_search(self, text: str) -> None:
        if text.strip():
            self._table.set_search_text(text)
        else:
            self._table.clear_search()

    @Slot()
    def show_match(self, /) -> None:
        if matches := self._table.get_selected_models():
            MatchDetailsDialog(self._driver_code, matches, parent=self).exec()
        else:
            self._signals.show_message.emit(self.tr("Объекты не выбраны"), 2000)

    @Slot()
    def print_matches(self) -> None:
        if models := self._table.get_selected_models():
            for model in models:
                self._signals.print_text.emit(f"{format_match_details(model, AppLang.code)}")

            self._signals.show_message.emit(self.tr("Операция выполнена"), 2000)
        else:
            self._signals.show_message.emit(self.tr("Объекты не выбраны"), 2000)

    @asyncSlot()
    async def print_prompts(self) -> None:
        if models := self._table.get_selected_models():
            service = MultiWidgetService.get(self._driver_code)

            for model in models:
                if model.match.match_summary.match_status_code == MatchStatusCode.IN_PROGRESS:
                    code = SignalTypeCode.LIVE
                else:
                    code = SignalTypeCode.PRE_MATCH

                prompts = await service.db_context.prompts.get_prompts(BetCode.UNKNOWN, service.match_code, code)
                if prompts:
                    for index, prompt in enumerate(prompts, start=1):
                        text = prompt.generate_prompt(model, None, AppLang.code)
                        self._signals.print_text.emit(f"#{index}\n{text}")
                else:
                    self._signals.show_message.emit(self.tr("Промты не найдены"), 2000)

        else:
            self._signals.show_message.emit(self.tr("Объекты не выбраны"), 2000)

    @Slot()
    def create_signal(self) -> None:
        if models := self._table.get_selected_models():
            service = MultiWidgetService.get(self._driver_code)

            def _new_signal(signal: Signal) -> None:
                def _completed(flag: bool) -> None:
                    if flag:
                        self._signals.show_message.emit(
                            self.tr("Сигнал (id={}) - зарегистрирован").format(signal.signal_id),
                            2000
                        )
                    else:
                        self._signals.show_message.emit(
                            self.tr("Не удалось зарегистрировать сигнал (id={})").format(signal.signal_id),
                            2000
                        )

                service.add_signal(signal, _completed)

            for model in models:
                dialog = CreateSignalDialog(self.driver_code, model, self)
                dialog.add_signal.connect(_new_signal)
                dialog.exec()
        else:
            self._signals.show_message.emit(self.tr("Объекты не выбраны"), 2000)

    @Slot()
    def run_assistant(self) -> None:
        if models := self._table.get_selected_models():
            service = MultiWidgetService.get(self._driver_code)

            def _completed(flag: bool) -> None:
                if flag:
                    self._signals.show_message.emit(self.tr("Генерация ответов ИИ завершена"), 2000)
                else:
                    self._signals.show_message.emit(self.tr("Не удалось выполнить генерацию ответов ИИ"), 2000)

            service.generate_assistant_match_messages([model.match.match_id for model in models], _completed)

        else:
            self._signals.show_message.emit(self.tr("Объекты не выбраны"), 2000)

    @Slot()
    def show_messages(self) -> None:
        if models := self._table.get_selected_models():
            MultiMatchMessageViewer(models, self._driver_code, parent=self).exec()
        else:
            self._signals.show_message.emit(self.tr("Объекты не выбраны"), 2000)

    @Slot()
    def show_market(self) -> None:
        if models := self._table.get_selected_models():
            StackedMarketDialog(models, self).exec()
        else:
            self._signals.show_message.emit(self.tr("Объекты не выбраны"), 2000)

    @Slot()
    def filter_table(self, index: int) -> None:
        data = self.toolbar.filters.itemData(index)
        self._table.setSortingEnabled(False)
        try:
            if data:
                self._table.filter_matches(data)
            else:
                self._table.show_all_matches()
        finally:
            self._table.setSortingEnabled(True)

    @Slot()
    def match_event(self, code: EventCode, details: list[MatchDetails], driver_code: DriverCode) -> None:
        if driver_code == self.driver_code:
            match code:
                case EventCode.CREATED:
                    self._table.set_items(details)
                case EventCode.UPDATED:
                    self._table.update_items(details)
                case EventCode.DELETED:
                    self._table.delete_items(details)

            data = self.toolbar.filters.currentData()
            if data:
                self._table.filter_matches(data)
            else:
                self._table.show_all_matches()

    @Slot()
    def show_context_menu(self, position: QPoint) -> None:
        context_menu = QMenu(self)

        if self._table.get_selected_models():
            open_matches = context_menu.addAction(
                QIcon(":/resources/icons/console.png"),
                self.tr("Открыть")
            )
            open_matches.triggered.connect(self.show_match)

            context_menu.addSeparator()

            print_matches = context_menu.addAction(
                QIcon(":/resources/icons/console.png"),
                self.tr("Вывести в консоль")
            )

            print_matches.triggered.connect(self.print_matches)

            print_prompts = context_menu.addAction(
                QIcon(":/resources/icons/console.png"),
                self.tr("Вывести промты в консоль")
            )

            print_prompts.triggered.connect(self.print_prompts)

            context_menu.addSeparator()

            create_signal = context_menu.addAction(
                QIcon(":/resources/icons/create.png"),
                self.tr("Создать сигнал")
            )

            create_signal.triggered.connect(self.create_signal)

            context_menu.addSeparator()

            run_assistant = context_menu.addAction(
                QIcon(":/resources/icons/run.png"),
                self.tr("Запустить анализ ИИ")
            )
            run_assistant.triggered.connect(self.run_assistant)

            show_messages = context_menu.addAction(
                QIcon(":/resources/icons/dialog.png"),
                self.tr("Показать сообщения")
            )
            show_messages.triggered.connect(self.show_messages)

            context_menu.addSeparator()

            show_market = context_menu.addAction(
                QIcon(":/resources/icons/info.png"),
                self.tr("Показать коэффициенты")
            )
            show_market.triggered.connect(self.show_market)

        context_menu.exec(self._table.mapToGlobal(position))

    def update_filters(self, models: list[MatchFilterDBModel]) -> None:
        self.toolbar.filters.clear()

        for index, obj in enumerate(models):
            self.toolbar.filters.addItem(obj.id, obj)
            self.toolbar.filters.setItemData(index, obj.description, Qt.ItemDataRole.ToolTipRole)

        self.toolbar.filters.addItem(self.tr("Фильтр отсутствует"), None)

        self.filter_table(self.toolbar.filters.currentIndex())

        self._signals.show_message.emit(self.tr("Фильтры обновлены"), 2000)


class _ObjectBorder(QWidget):
    visible_event = pysideSignal(QWidget, bool)

    def __init__(self, driver_code: DriverCode, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent=parent)
        self._driver_code = driver_code

        main_layout = QVBoxLayout(self)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QScrollArea.Shape.NoFrame)

        container = QWidget()

        self.object_layout = FlowLayout(container)
        self.object_layout.setContentsMargins(10, 10, 10, 10)
        self.object_layout.setSpacing(25)

        self.toolbar_layout = QVBoxLayout()

        scroll_area.setWidget(container)
        main_layout.addLayout(self.toolbar_layout)
        main_layout.addWidget(scroll_area)

        self.signals = BetSysSignal()

        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

    @property
    def driver_code(self) -> DriverCode:
        return self._driver_code

    @property
    def checked_widgets(self) -> list[Union[SignalWidget, MultiSignalWidget]]:
        widgets = []
        for item in self.object_layout.items[:]:
            widget = item.widget()
            if isinstance(widget, (SignalWidget, MultiSignalWidget)):
                if widget.is_checked:
                    widgets.append(widget)

        return widgets

    def _select(self, flag: bool) -> None:
        if self.object_layout.items:
            for item in self.object_layout.items[:]:
                widget = item.widget()
                if isinstance(widget, (SignalWidget, MultiSignalWidget)):
                    widget.set_checked(flag)
        else:
            self.signals.show_message.emit(self.tr(f"Объекты не найдены"), 2000)

    @Slot()
    def select_all(self) -> None:
        self._select(True)

    @Slot()
    def unselect_all(self) -> None:
        self._select(False)
        

class SignalBorder(_ObjectBorder):
    def __init__(self, driver_code: DriverCode, parent: Optional[QWidget] = None) -> None:
        super().__init__(driver_code, parent)
        self.customContextMenuRequested.connect(self.show_context_menu)

        self.toolbar = SignalToolBar(self)
        self.toolbar.select_all.triggered.connect(self.select_all)
        self.toolbar.unselect_all.triggered.connect(self.unselect_all)
        self.toolbar.delete_signals.triggered.connect(self.delete_signals)
        self.toolbar.print_signals.triggered.connect(self.print_signals)
        self.toolbar.run_assistant.triggered.connect(self.run_assistant)
        self.toolbar.create_multi_signal.triggered.connect(self.create_multi_signal)
        self.toolbar.search_input.textChanged.connect(self.object_layout.text_changed)

        self.toolbar_layout.addWidget(self.toolbar)

        self._signal_widgets: dict[str, SignalWidget] = {}

    @Slot()
    def signal_event(
            self,
            event_code: EventCode,
            signal: Signal,
            details: MatchDetails,
            driver_code: DriverCode
    ) -> None:
        if event_code == EventCode.CREATED:
            self._signal_widgets[signal.signal_id] = self.add_signal(signal, details, driver_code)
        elif event_code == EventCode.UPDATED:
            self.update_signal(signal, details, driver_code)
        elif event_code == EventCode.DELETED:
            self.delete_signal(signal, driver_code)

    @Slot()
    def add_signal(self, signal: Signal, match_details: MatchDetails, driver_code: DriverCode) -> SignalWidget:
        widget = SignalWidget(signal, match_details, driver_code, self)
        widget.delete.connect(self.delete_signal)

        self.object_layout.addWidget(widget)

        self.visible_event.emit(self, bool(self.object_layout.count()))

        self.signals.show_message.emit(
            self.tr("«{}» Сигнал (id={}) добавлен").format(
                get_driver_name(driver_code, AppLang.code), signal.signal_id
            ),
            2000
        )

        return widget

    @Slot()
    def delete_signal(self, signal: Signal, driver_code: DriverCode) -> None:
        widget = self._signal_widgets.pop(signal.signal_id, None)
        if widget is not None:
            self.object_layout.removeWidget(widget)
            widget.deleteLater()

            self.object_layout.invalidate()
            self.object_layout.update()
            self.object_layout.activate()

            self.signals.show_message.emit(
                self.tr("«{}» Сигнал (id={}) удален").format(
                    get_driver_name(driver_code, AppLang.code), signal.signal_id
                ),
                2000
            )

        self.visible_event.emit(self, bool(self.object_layout.count()))

    @Slot()
    def update_signal(self, signal: Signal, match_details: MatchDetails, driver_code: DriverCode) -> None:
        widget = self._signal_widgets.get(signal.signal_id)
        if widget is None:
            widget = self.add_signal(signal, match_details, driver_code)
            if widget is None:
                return None
            self._signal_widgets[signal.signal_id] = widget

            widget.update_data(signal, match_details)
        else:
            widget.update_data(signal, match_details)

    @Slot()
    def delete_signals(self) -> None:
        if widgets := self.checked_widgets:
            signal_ids = [widget.signal_id for widget in widgets]

            def _on_success(flags: list[bool]) -> None:
                ids = []
                for flag, widget in zip(flags, widgets):
                    if flag:
                        self.object_layout.removeWidget(widget)
                        widget.setParent(None)
                        widget.deleteLater()
                    else:
                        ids.append(widget.signal_id)

                        _logger.warning(f"Signal (id={widget.signal_id}) not deleted")

                self.object_layout.invalidate()

                self.visible_event.emit(self, bool(self.object_layout.count()))

                if ids:
                    self.signals.show_message.emit(self.tr("Не удалось удалить сигналы ids={}").format(ids), 2000)
                else:
                    self.signals.show_message.emit(self.tr("Сигналы ids={} удалены").format(signal_ids), 2000)

            service = MultiWidgetService.get(self.driver_code)
            service.delete_signals(signal_ids, _on_success)

        else:
            self.signals.show_message.emit(self.tr(f"Нет выбранных сигналов"), 2000)

    @Slot()
    def print_signals(self) -> None:
        if widgets := self.checked_widgets:
            for widget in widgets:
                self.signals.print_text.emit(widget.text)

            self.signals.show_message.emit(self.tr(f"Сообщение выведено в консоль"), 2000)

        else:
            self.signals.show_message.emit(self.tr(f"Нет выбранных сигналов"), 2000)

    @Slot()
    def run_assistant(self) -> None:
        if widgets := self.checked_widgets:
            signal_ids = [widget.signal_id for widget in widgets]

            def _on_success(flag: bool) -> None:
                if flag:
                    self.signals.show_message.emit(self.tr("Генерация ответов ИИ завершена"), 2000)
                else:
                    self.signals.show_message.emit(self.tr("Не удалось выполнить генерацию ответов ИИ"), 2000)

            service = MultiWidgetService.get(self.driver_code)
            service.generate_assistant_signal_messages(signal_ids, _on_success)
        else:
            self.signals.show_message.emit(self.tr(f"Нет выбранных сигналов"), 2000)

    @Slot()
    def create_multi_signal(self) -> None:
        if widgets := self.checked_widgets:
            if len(widgets) < 2:
                QMessageBox.critical(
                    self,
                    self.tr("Объединение в экспресс"),
                    self.tr("Объединение невозможно. Необходимо больше сигналов")
                )

                return None
            non_active_signal_ids = [widget.signal_id for widget in widgets if not widget.is_active]
            if non_active_signal_ids:
                QMessageBox.critical(
                    self,
                    self.tr("Объединение в экспресс"),
                    self.tr("Объединение невозможно. Сигналы {} неактивны").format(non_active_signal_ids)
                )

                return None
            else:
                service = MultiWidgetService.get(self.driver_code)

                multi_signal = MultiSignal(signal_ids=[widget.signal_id for widget in widgets])

                def _on_success(flag: bool) -> None:
                    if flag:
                        self.signals.show_message.emit(
                            self.tr("Экспресс (id={}) создан").format(multi_signal.multi_signal_id),
                            2000
                        )
                    else:
                        self.signals.show_message.emit(self.tr("Не удалось объединить сигналы в экспресс"), 2000)

                service.add_multi_signal(multi_signal, _on_success)
        else:
            self.signals.show_message.emit(self.tr(f"Нет выбранных сигналов"), 2000)

    @Slot()
    def show_context_menu(self, position: QPoint) -> None:
        menu = QMenu(self)
        menu.addAction(self.toolbar.select_all)
        menu.addAction(self.toolbar.unselect_all)
        menu.addSeparator()
        menu.addAction(self.toolbar.delete_signals)
        menu.addAction(self.toolbar.print_signals)
        menu.addSeparator()
        menu.addAction(self.toolbar.run_assistant)
        menu.addSeparator()
        menu.addAction(self.toolbar.create_multi_signal)
        menu.exec(self.mapToGlobal(position))


class MultiSignalBorder(_ObjectBorder):
    def __init__(self, driver_code: DriverCode, parent: Optional[QWidget] = None) -> None:
        super().__init__(driver_code, parent)
        self.customContextMenuRequested.connect(self.show_context_menu)

        self.object_layout.set_max_widgets_in_row(1)

        self.toolbar = MultiSignalToolBar(self)
        self.toolbar.select_all.triggered.connect(self.select_all)
        self.toolbar.unselect_all.triggered.connect(self.unselect_all)
        self.toolbar.delete_signals.triggered.connect(self.delete_signals)
        self.toolbar.print_signals.triggered.connect(self.print_multi_signals)
        self.toolbar.search_input.textChanged.connect(self.object_layout.text_changed)

        self.toolbar_layout.addWidget(self.toolbar)

    @Slot()
    def multi_signal_event(
            self,
            event_code: EventCode,
            multi_signal: MultiSignal,
            signals: list[Signal],
            matches: list[MatchDetails],
            driver_code: DriverCode
    ) -> None:
        if event_code == EventCode.CREATED:
            self.add_multi_signal(multi_signal, signals, matches, driver_code)
        elif event_code == EventCode.UPDATED:
            self.update_multi_signal(multi_signal, signals, matches, driver_code)
        elif event_code == EventCode.DELETED:
            self.delete_multi_signal(multi_signal, driver_code)

    @Slot()
    def add_multi_signal(
            self,
            multi_signal: MultiSignal,
            signals: list[Signal],
            matches: list[MatchDetails],
            driver_code: DriverCode
    ) -> None:
        widget = MultiSignalWidget(multi_signal, signals, matches, driver_code, self)
        widget.delete.connect(self.delete_multi_signal)

        self.object_layout.addWidget(widget)

        self.visible_event.emit(self, bool(self.object_layout.count()))

        self.signals.show_message.emit(
            self.tr("«{}» Экспресс (id={}) добавлен").format(
                get_driver_name(driver_code, AppLang.code), multi_signal.multi_signal_id
            ),
            2000
        )

    @Slot()
    def update_multi_signal(
            self,
            multi_signal: MultiSignal,
            signals: list[Signal],
            matches: list[MatchDetails],
            driver_code: DriverCode
    ) -> None:
        is_check = False

        for index in range(self.object_layout.count()):
            item = self.object_layout.itemAt(index)
            widget = item.widget()
            if isinstance(widget, MultiSignalWidget):
                if multi_signal.multi_signal_id == widget.multi_signal_id:
                    widget.update_data(multi_signal, signals, matches)

                    is_check = True
                    break

        if not is_check:
            self.add_multi_signal(multi_signal, signals, matches, driver_code)
            self.update_multi_signal(multi_signal, signals, matches, driver_code)

    @Slot()
    def delete_multi_signal(
            self,
            multi_signal: MultiSignal,
            driver_code: DriverCode
    ) -> None:
        for index in range(self.object_layout.count()):
            item = self.object_layout.itemAt(index)
            widget = item.widget()
            if isinstance(widget, MultiSignalWidget):
                if multi_signal.multi_signal_id == widget.multi_signal_id:
                    self.object_layout.takeAt(index)
                    widget.deleteLater()

                    self.object_layout.invalidate()
                    self.object_layout.update()
                    self.object_layout.activate()

                    self.signals.show_message.emit(
                        self.tr("«{}» Экспресс (id={}) удален").format(
                            get_driver_name(driver_code, AppLang.code), multi_signal.multi_signal_id
                        ),
                        2000
                    )

                    break

        self.visible_event.emit(self, bool(self.object_layout.count()))

    @Slot()
    def print_multi_signals(self) -> None:
        if widgets := self.checked_widgets:
            for widget in widgets:
                self.signals.print_text.emit(widget.text)

            self.signals.show_message.emit(self.tr(f"Сообщение выведено в консоль"), 2000)

        else:
            self.signals.show_message.emit(self.tr(f"Нет выбранных экспрессов"), 2000)

    @Slot()
    def delete_signals(self) -> None:
        if widgets := self.checked_widgets:
            multi_signal_ids = [widget.multi_signal_id for widget in widgets]

            def _on_success(flags: list[bool]) -> None:
                ids = []
                for flag, widget in zip(flags, widgets):
                    if flag:
                        self.object_layout.removeWidget(widget)
                        widget.setParent(None)
                        widget.deleteLater()
                    else:
                        ids.append(widget.signal_id)

                        _logger.warning(f"Multi signal (id={widget.signal_id}) not deleted")

                self.object_layout.invalidate()

                self.visible_event.emit(self, bool(self.object_layout.count()))

                if ids:
                    self.signals.show_message.emit(self.tr("Не удалось удалить экспрессы ids={}").format(ids), 2000)
                else:
                    self.signals.show_message.emit(self.tr("Экспрессы ids={} удалены").format(multi_signal_ids), 2000)

            service = MultiWidgetService.get(self.driver_code)
            service.delete_multisignals(multi_signal_ids, _on_success)

        else:
            self.signals.show_message.emit(self.tr(f"Нет выбранных экспрессов"), 2000)

    @Slot()
    def show_context_menu(self, position: QPoint) -> None:
        menu = QMenu(self)
        menu.addAction(self.toolbar.select_all)
        menu.addAction(self.toolbar.unselect_all)
        menu.addSeparator()
        menu.addAction(self.toolbar.delete_signals)
        menu.addAction(self.toolbar.print_signals)
        menu.exec(self.mapToGlobal(position))
