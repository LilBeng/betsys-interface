import logging
from datetime import datetime
from typing import Optional

from PySide6.QtCore import Signal as pysideSignal, QPoint, QSize, Slot
from PySide6.QtGui import QIcon, Qt, QPalette, QColor
from PySide6.QtWidgets import (
    QWidget,
    QFormLayout,
    QLabel,
    QVBoxLayout,
    QMenu,
    QFrame,
    QCheckBox
)
from betsys import (
    Signal,
    MatchDetails,
    MatchCode,
    DriverCode,
    ForecastCode,
    get_priority_name,
    format_signal,
    get_signal_type_name,
    get_global_event_status_name,
    MultiSignal,
    EventStatusCode,
    ValueCode,
    format_multi_signal
)
from qasync import asyncSlot

from src.dialogs.chat import SignalMessageViewer
from src.dialogs.market import StackedMarketDialog
from src.dialogs.match import MatchDetailsDialog
from src.utils.color import GREEN, RED, BLUE, GRAPHITE
from src.utils.label import Label
from src.utils.lang import AppLang
from src.utils.service import MultiWidgetService
from src.utils.signal import BetSysSignal
from src.widgets.color import ColorWidget

_logger = logging.getLogger(__name__)


class SignalWidget(QFrame):
    delete = pysideSignal(Signal, DriverCode)

    def __init__(
            self,
            signal: Signal,
            match_details: MatchDetails,
            driver_code: DriverCode,
            parent: Optional[QWidget] = None,
            *args,
            **kwargs
    ) -> None:
        super().__init__(parent, *args, **kwargs)
        self._signal = signal
        self._match_details = match_details

        self._driver_code = driver_code

        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.show_context_menu)

        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setFrameShadow(QFrame.Shadow.Plain)

        self._signals = BetSysSignal()

        self.setMinimumWidth(350)

        layout = QVBoxLayout(self)

        if match_details.match.match_code == MatchCode.FOOTBALL:
            icon = QIcon(":/resources/icons/football.png")
        elif match_details.match.match_code == MatchCode.HOCKEY:
            icon = QIcon(":/resources/icons/hockey.png")
        else:
            icon = QIcon(":/resources/icons/volleyball.png")

        self._top_widget = ColorWidget(
            title=match_details.match.match_summary.match_datetime.strftime("%d.%m.%Y - %H:%M"),
            icon=icon,
            icon_size=QSize(45, 45),
            color=GRAPHITE,
            parent=self
        )

        self._check_box = QCheckBox(self)
        self._top_widget.central_layout.addWidget(self._check_box)

        self._status_label = QLabel()

        center_layout = QFormLayout()
        center_layout.setHorizontalSpacing(25)
        center_layout.addRow(self.tr("Статус матча:"), self._status_label)
        center_layout.addRow(
            self.tr("Тип сигнала:"),
            Label(get_signal_type_name(signal.signal_property.signal_type_code, AppLang.code))
        )
        center_layout.addRow(
            self.tr("Приоритет:"),
            Label(get_priority_name(signal.signal_property.priority_code, AppLang.code))
        )
        center_layout.addRow(
            self.tr("Лига:"),
            Label(f"{match_details.match.league.country_name.capitalize()}: {match_details.match.league.league_name}")
        )
        center_layout.addRow(
            self.tr("Игра:"),
            Label(f"{match_details.match.home_team.name} - {match_details.match.away_team.name}")
        )
        center_layout.addRow(
            self.tr("Ставка:"),
            Label(f"{signal.signal_property.bet.format_reports(True, AppLang.code)}")
        )

        if signal.signal_property.bet.odds:
            center_layout.addRow(self.tr("Коэффициенты:"), Label(f"{signal.signal_property.bet.get_odds_reports()}"))
        else:
            center_layout.addRow(self.tr("Коэффициенты:"), QLabel(self.tr("Нет данных")))

        if signal.signal_property.bet.probabilities:
            center_layout.addRow(
                self.tr("Вероятности:"),
                Label(f"{signal.signal_property.bet.get_probability_reports(AppLang.code)}")
            )
        else:
            center_layout.addRow(self.tr("Вероятности:"), QLabel(self.tr("Нет данных")))

        layout.addWidget(self._top_widget)
        layout.addLayout(center_layout)

        self._set_status(match_details)

    @property
    def signal_id(self) -> str:
        return self._signal.signal_id

    @property
    def driver_code(self) -> DriverCode:
        return self._driver_code

    @property
    def is_active(self) -> bool:
        return self._signal.is_active

    @property
    def datetime(self) -> datetime:
        return self._match_details.match.match_summary.match_datetime

    @property
    def text(self) -> str:
        return format_signal(self._signal, self._match_details, AppLang.code)

    @property
    def is_checked(self) -> bool:
        return self._check_box.isChecked()

    @Slot()
    def show_context_menu(self, position: QPoint) -> None:
        menu = QMenu(self)

        if self.is_checked:
            checked = menu.addAction(QIcon(":/resources/icons/unchecked.png"), self.tr("Отменить"))
        else:
            checked = menu.addAction(QIcon(":/resources/icons/checked.png"), self.tr("Выбрать"))

        menu.addSeparator()

        delete = menu.addAction(QIcon(":/resources/icons/delete.png"), self.tr("Удалить"))
        print_data = menu.addAction(QIcon(":/resources/icons/console.png"), self.tr("Вывести информацию в консоль"))
        menu.addSeparator()
        show_match = menu.addAction(QIcon(":/resources/icons/info.png"), self.tr("Показать информацию о матче"))
        show_market = menu.addAction(QIcon(":/resources/icons/info.png"), self.tr("Показать коэффициенты"))
        if self._signal.is_active:
            menu.addSeparator()
            invert_signal = menu.addAction(QIcon(":/resources/icons/invert.png"), self.tr("Инвертировать"))
            invert_signal.triggered.connect(self._invert_signal)

        menu.addSeparator()

        run_assistant = menu.addAction(QIcon(":/resources/icons/run.png"), self.tr("Запустить анализ ИИ"))
        run_assistant.triggered.connect(self._run_analyse)

        print_prompts = menu.addAction(QIcon(":/resources/icons/console.png"), self.tr("Вывести промты в консоль"))
        print_prompts.triggered.connect(self._print_prompts)

        menu.addSeparator()

        show_message = menu.addAction(QIcon(":/resources/icons/dialog.png"), self.tr("Показать сообщения"))
        show_message.triggered.connect(self._show_dialog)

        checked.triggered.connect(self._set_checked)
        delete.triggered.connect(self._delete)
        print_data.triggered.connect(self._print_data)
        show_match.triggered.connect(self._show_match)
        show_market.triggered.connect(self._show_market)

        menu.exec(self.mapToGlobal(position))

    @Slot()
    def _invert_signal(self) -> None:
        service = MultiWidgetService.get(self._driver_code)

        def _completed(flag: bool) -> None:
            if flag:
                self._signals.show_message.emit(
                    self.tr("Сигнал (id={}) инвертирован").format(self._signal.signal_id),
                    2000
                )
            else:
                self._signals.show_message.emit(self.tr("Не удалось выполнить операцию"), 2000)

        service.invert_signal(self._signal.signal_id, _completed)

    @Slot()
    def _delete(self) -> None:
        service = MultiWidgetService.get(self._driver_code)

        def _completed(flags: list[bool]) -> None:
            for flag in flags:
                if flag:
                    self._signals.show_message.emit(
                        self.tr("Сигнал (id={}) удален").format(self._signal.signal_id),
                        2000
                    )

                    self.delete.emit(self._signal, self._driver_code)
                else:
                    _logger.warning(f"Signal (id={self._signal.signal_id}) not deleted")

                    self._signals.show_message.emit(
                        self.tr("Не удалось удалить сигнал (id={})").format(self._signal.signal_id),
                        2000
                    )

        service.delete_signals([self._signal.signal_id], _completed)

    @Slot()
    def _print_data(self) -> None:
        self._signals.print_text.emit(f"{self.text}")

        self._signals.show_message.emit(self.tr(f"Сообщение выведено в консоль"), 2000)

    @asyncSlot()
    async def _print_prompts(self) -> None:
        service = MultiWidgetService.get(self._driver_code)

        prompts = await service.db_context.prompts.get_prompts(
            self._signal.signal_property.bet.bet_code,
            self._match_details.match.match_code,
            self._signal.signal_property.signal_type_code
        )

        for index, model in enumerate(prompts, start=1):
            prompt = model.generate_prompt(self._match_details, self._signal, AppLang.code)
            self._signals.print_text.emit(f"#{index}\n{prompt}")

            self._signals.update_progress.emit(index, len(prompts), self._driver_code)

        if prompts:
            self._signals.show_message.emit(self.tr(f"Сообщение выведено в консоль"), 2000)
        else:
            self._signals.show_message.emit(self.tr(f"Промты отсутствуют"), 2000)

    @Slot()
    def _show_match(self) -> None:
        MatchDetailsDialog(self._driver_code, [self._match_details], self).exec()

    @Slot()
    def _show_market(self) -> None:
        dialog = StackedMarketDialog([self._match_details], self)
        dialog.exec()

    @Slot()
    def _show_dialog(self) -> None:
        dialog = SignalMessageViewer(self._signal, self._driver_code, parent=self)
        dialog.exec()

    @Slot()
    def _run_analyse(self) -> None:
        service = MultiWidgetService.get(self._driver_code)

        def _completed(flag: bool) -> None:
            if flag:
                self._signals.show_message.emit(self.tr("Генерация ответов ИИ завершена"), 2000)
            else:
                self._signals.show_message.emit(self.tr("Не удалось выполнить генерацию ответов ИИ"), 2000)

        service.generate_assistant_signal_messages([self._signal.signal_id], _completed)

    @Slot()
    def _set_checked(self) -> None:
        self.set_checked(not self.is_checked)

    def _set_status(self, match_details: MatchDetails) -> None:
        status = get_global_event_status_name(match_details.match.match_summary.event_status_code, AppLang.code)

        home_score = match_details.match.match_summary.home_team_score
        away_score = match_details.match.match_summary.away_team_score
        if home_score is not None and away_score is not None:
            score = f" {home_score}:{away_score}"
        else:
            score = ""

        if match_details.match.match_summary.current_time != -1:
            current_time = f" ({match_details.match.match_summary.current_time}\')"
        else:
            current_time = ""

        if match_details.match.match_summary.event_status_code != EventStatusCode.WILL_BE_FINISHED_LATER:
            self._status_label.setText(f"{status}{score}{current_time}")
        else:
            self._status_label.setText(f"{status}")

    def set_checked(self, flag: bool) -> None:
        self._check_box.setChecked(flag)

    def update_data(self, signal: Signal, match_details: MatchDetails) -> None:
        self._signal = signal
        self._match_details = match_details

        self._set_status(match_details)

        palette = self._top_widget.palette()

        forecast_code = signal.signal_property.forecast(match_details.match)
        if forecast_code == ForecastCode.SUCCESSFUL:
            palette.setColor(QPalette.ColorRole.Window, GREEN)
        elif forecast_code == ForecastCode.UNSUCCESSFUL:
            palette.setColor(QPalette.ColorRole.Window, RED)
        elif forecast_code == ForecastCode.REFUND:
            palette.setColor(QPalette.ColorRole.Window, BLUE)
        else:
            palette.setColor(QPalette.ColorRole.Window, GRAPHITE)

        self._top_widget.setPalette(palette)


class MultiSignalWidget(QFrame):
    delete = pysideSignal(MultiSignal, DriverCode)

    def __init__(
            self,
            multi_signal: MultiSignal,
            signals: list[Signal],
            matches: list[MatchDetails],
            driver_code: DriverCode,
            parent: Optional[QWidget] = None,
            *args,
            **kwargs
    ) -> None:
        super().__init__(parent, *args, **kwargs)
        self._multi_signal = multi_signal
        self._signals = signals
        self._matches = matches

        self._driver_code = driver_code

        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setFrameShadow(QFrame.Shadow.Plain)

        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.show_context_menu)

        self._bet_sys_signals = BetSysSignal()

        layout = QVBoxLayout(self)

        center_layout = QFormLayout()
        center_layout.setHorizontalSpacing(25)

        self._widgets = {}
        self._labels = {}

        if self._driver_code == DriverCode.FOOTBALL:
            icon = QIcon(":/resources/icons/football.png")
        elif self._driver_code == DriverCode.HOCKEY:
            icon = QIcon(":/resources/icons/hockey.png")
        else:
            icon = QIcon(":/resources/icons/volleyball.png")

        self._top_widget = ColorWidget(
            title=self.tr("Экспресс х{}").format(len(multi_signal.signal_ids)),
            icon=icon,
            icon_size=QSize(35, 35),
            color=GRAPHITE,
            parent=self
        )

        self._check_box = QCheckBox(self)
        self._top_widget.central_layout.addWidget(self._check_box)

        center_layout.addRow(self._top_widget)

        odds = []
        probabilities = []
        for signal_id in multi_signal.signal_ids:
            for signal in signals:
                if signal.signal_id == signal_id:
                    for match in matches:
                        if match.match.match_id == signal.match_id:

                            top_widget = ColorWidget(
                                title=match.match.match_summary.match_datetime.strftime("%d.%m.%Y - %H:%M"),
                                icon=icon,
                                icon_size=QSize(15, 15),
                                color=GRAPHITE,
                                parent=self
                            )
                            self._widgets[signal.signal_id] = top_widget
                            center_layout.addRow(top_widget)

                            text = (
                                f"{match.match.home_team.name} - {match.match.away_team.name} "
                                f"({match.match.league.country_name.capitalize()}: {match.match.league.league_name})"
                            )
                            center_layout.addRow(self.tr("Игра:"), Label(text))

                            center_layout.addRow(
                                self.tr("Ставка:"),
                                Label(f"{signal.signal_property.bet.format_reports(True, AppLang.code)}")
                            )

                            status_label = QLabel()
                            self._labels[signal.signal_id] = status_label
                            center_layout.addRow(self.tr("Статус матча:"), status_label)

                            self._set_status(signal.signal_id, match)

                            odds.append(signal.signal_property.bet.get_odds_value(ValueCode.MAX))
                            probabilities.append(signal.signal_property.bet.get_probability(ValueCode.MAX))

        if odds:
            center_layout.insertRow(1, self.tr("Коэффициент:"), Label(f"{self.format_product_partial(odds)}"))
        else:
            center_layout.insertRow(1, self.tr("Коэффициент:"), QLabel(self.tr("Нет данных")))

        if probabilities:
            center_layout.insertRow(
                2,
                self.tr("Вероятность:"),
                Label(f"{self.format_product_partial(probabilities, True)}")
            )
        else:
            center_layout.insertRow(2, self.tr("Вероятность:"), QLabel(self.tr("Нет данных")))

        layout.addLayout(center_layout)

    @property
    def multi_signal_id(self) -> str:
        return self._multi_signal.multi_signal_id

    @property
    def is_active(self) -> bool:
        return self._multi_signal.is_active

    @property
    def text(self) -> str:
        return format_multi_signal(self._multi_signal, self._signals, self._matches, AppLang.code)

    @property
    def is_checked(self) -> bool:
        return self._check_box.isChecked()

    @staticmethod
    def format_product_partial(values, percent=False):
        def fmt_number(x, as_percent):
            if as_percent:
                return f"{round(x * 100)}%"
            return f"{round(x, 2):g}"

        known = [v for v in values if v is not None]
        has_none = any(v is None for v in values)

        prod = 1
        for v in known:
            prod *= v

        if has_none:
            if prod != 1:
                right = f"? × {fmt_number(prod, percent)}"
            else:
                right = "?"
        else:
            right = fmt_number(prod, percent)

        return f"{right}"

    @classmethod
    def get_color(cls, forecast_code: ForecastCode) -> QColor:
        if forecast_code == ForecastCode.SUCCESSFUL:
            return GREEN
        elif forecast_code == ForecastCode.UNSUCCESSFUL:
            return RED
        elif forecast_code == ForecastCode.REFUND:
            return BLUE
        else:
            return GRAPHITE

    @Slot()
    def _print_data(self) -> None:
        self._bet_sys_signals.print_text.emit(f"{self.text}")

        self._bet_sys_signals.show_message.emit(self.tr(f"Сообщение выведено в консоль"), 2000)

    @Slot()
    def _set_checked(self) -> None:
        self.set_checked(not self.is_checked)

    @Slot()
    def _delete(self) -> None:
        service = MultiWidgetService.get(self._driver_code)

        def _completed(flags: list[bool]) -> None:
            for flag in flags:
                if flag:
                    self._bet_sys_signals.show_message.emit(
                        self.tr("Экспресс (id={}) удален").format(self._multi_signal.multi_signal_id),
                        2000
                    )

                    self.delete.emit(self._multi_signal, self._driver_code)
                else:
                    _logger.warning(f"Multi signal (id={self._multi_signal.multi_signal_id}) not deleted")

                    self._bet_sys_signals.show_message.emit(
                        self.tr("Не удалось удалить экспресс (id={})").format(self._multi_signal.multi_signal_id),
                        2000
                    )

        service.delete_multisignals([self._multi_signal.multi_signal_id], _completed)

    @Slot()
    def _show_match(self) -> None:
        MatchDetailsDialog(self._driver_code, self._matches, self).exec()

    @Slot()
    def show_context_menu(self, position: QPoint) -> None:
        menu = QMenu(self)

        if self.is_checked:
            checked = menu.addAction(QIcon(":/resources/icons/unchecked.png"), self.tr("Отменить"))
        else:
            checked = menu.addAction(QIcon(":/resources/icons/checked.png"), self.tr("Выбрать"))

        menu.addSeparator()

        delete = menu.addAction(QIcon(":/resources/icons/delete.png"), self.tr("Удалить"))
        print_data = menu.addAction(QIcon(":/resources/icons/console.png"), self.tr("Вывести информацию в консоль"))
        menu.addSeparator()
        show_match = menu.addAction(QIcon(":/resources/icons/info.png"), self.tr("Показать информацию о матчах"))

        menu.addSeparator()

        checked.triggered.connect(self._set_checked)
        delete.triggered.connect(self._delete)
        print_data.triggered.connect(self._print_data)
        show_match.triggered.connect(self._show_match)

        menu.exec(self.mapToGlobal(position))

    def update_data(self, multi_signal: MultiSignal, signals: list[Signal], matches: list[MatchDetails]) -> None:
        self._multi_signal = multi_signal
        self._signals = signals
        self._matches = matches

        for signal_id in self._multi_signal.signal_ids:
            forecast_code = self._multi_signal.forecast_codes.get(signal_id)
            if forecast_code is not None:
                if widget := self._widgets.get(signal_id):
                    palette = widget.palette()
                    palette.setColor(QPalette.ColorRole.Window, self.get_color(forecast_code))
                    widget.setPalette(palette)

            for signal in signals:
                if signal.signal_id == signal_id:
                    for match in matches:
                        if match.match.match_id == signal.match_id:
                            self._set_status(signal.signal_id, match)

        palette = self._top_widget.palette()
        palette.setColor(QPalette.ColorRole.Window, self.get_color(self._multi_signal.resolve()))
        self._top_widget.setPalette(palette)

    def set_checked(self, flag: bool) -> None:
        self._check_box.setChecked(flag)

    def _set_status(self, signal_id: str, match_details: MatchDetails) -> None:
        if status_label := self._labels.get(signal_id):
            status = get_global_event_status_name(match_details.match.match_summary.event_status_code, AppLang.code)

            home_score = match_details.match.match_summary.home_team_score
            away_score = match_details.match.match_summary.away_team_score
            if home_score is not None and away_score is not None:
                score = f" {home_score}:{away_score}"
            else:
                score = ""

            if match_details.match.match_summary.current_time != -1:
                current_time = f" ({match_details.match.match_summary.current_time}\')"
            else:
                current_time = ""

            if match_details.match.match_summary.event_status_code != EventStatusCode.WILL_BE_FINISHED_LATER:
                status_label.setText(f"{status}{score}{current_time}")
            else:
                status_label.setText(f"{status}")
