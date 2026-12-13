import logging
from datetime import date
from typing import Optional

from PySide6.QtCore import Slot, QTimer, QStandardPaths
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QTabWidget, QWidget, QFileDialog, QMessageBox
from betsys import DriverCode, DBContext, DriverConfig, get_driver_name, CheckPoint
from qasync import asyncSlot

from src.dialogs.date import DatePickerDialog
from src.dialogs.information import InformationDialog
from src.utils.lang import AppLang
from src.utils.service import WidgetService, MultiWidgetService
from src.utils.signal import BetSysSignal
from src.widgets.border import MatchBorder, SignalBorder, MultiSignalBorder

_logger = logging.getLogger(__name__)


class TabWidget(QTabWidget):
    def __init__(
            self,
            driver_code: DriverCode,
            db_context: DBContext,
            config: DriverConfig,
            parent: Optional[QWidget] = None
    ) -> None:
        super().__init__(parent=parent)
        self._driver_code = driver_code
        self._db_context = db_context
        self._config = config

        self.setTabPosition(QTabWidget.TabPosition.South)
        self.setDocumentMode(True)
        self.setMovable(True)

        self._signals = BetSysSignal()

        self.match_border = MatchBorder(driver_code, self)

        self.signal_border = SignalBorder(driver_code, self)
        self.signal_border.visible_event.connect(self.event_visible)

        self.multi_signal_border = MultiSignalBorder(driver_code, self)
        self.multi_signal_border.visible_event.connect(self.event_visible)

        self.addTab(self.match_border, QIcon(":/resources/icons/details.png"), self.tr("Матчи"))
        i1 = self.addTab(self.signal_border, QIcon(":/resources/icons/signal.png"), self.tr("Сигналы"))
        i2 = self.addTab(self.multi_signal_border, QIcon(":/resources/icons/multi_signal.png"), self.tr("Экспрессы"))

        for index in [i1, i2]:
            self.set_visible_table(index, False)

        self.match_border.toolbar.run.triggered.connect(self.run)
        self.match_border.toolbar.run_with_checkpoint.triggered.connect(self.run_with_checkpoint)
        self.match_border.toolbar.stop.triggered.connect(self.stop)
        self.match_border.toolbar.stop_with_checkpoint.triggered.connect(self.stop_with_checkpoint)
        self.match_border.toolbar.save_checkpoint.triggered.connect(self.save_checkpoint)
        self.match_border.toolbar.update_scripts.triggered.connect(self.update_scripts)
        self.match_border.toolbar.update_leagues.triggered.connect(self.update_leagues)
        self.match_border.toolbar.update_filters.triggered.connect(self.update_match_filters)
        self.match_border.toolbar.download_leagues.triggered.connect(self.download_leagues)
        self.match_border.toolbar.show_info.triggered.connect(self.show_info)

        self._service = WidgetService(self._driver_code, db_context, config, self)
        self._service.match_event.connect(self.match_border.match_event)
        self._service.signal_event.connect(self.signal_border.signal_event)
        self._service.multi_signal_event.connect(self.multi_signal_border.multi_signal_event)

        MultiWidgetService.registry(self._driver_code, self._service)

        QTimer.singleShot(1, self.update_match_filters)

    @property
    def driver_code(self) -> DriverCode:
        return self._driver_code

    @property
    def is_running(self) -> bool:
        return self._service.is_running

    @Slot()
    def set_visible_table(self, index, visible: bool) -> None:
        self.setTabVisible(index, visible)

    @Slot()
    def event_visible(self, widget: QWidget, flag: bool) -> None:
        index = self.indexOf(widget)

        self.set_visible_table(index, flag)

    @asyncSlot()
    async def update_match_filters(self) -> None:
        filters = await self._service.get_match_filters()
        self.match_border.update_filters(filters)

    @asyncSlot()
    async def download_leagues(self) -> None:
        flag = await self._service.download_leagues()

        if flag:
            self._signals.show_message.emit(self.tr("Все лиги загружены"), 2000)
        else:
            self._signals.show_message.emit(self.tr("Не удалось загрузить лиги"), 2000)

    @Slot()
    def run(self) -> None:
        if not self.is_running:
            dialog = DatePickerDialog.get_date(parent=self)
            if dialog:
                self._service.run(date(dialog.year(), dialog.month(), dialog.day()))

                self._signals.show_message.emit(
                    self.tr("Процесс «{}» запущен").format(get_driver_name(self._driver_code, AppLang.code)),
                    2000
                )
        else:
            QMessageBox.information(
                self,
                self.tr("Запуск"),
                self.tr("Процесс «{}» уже запущен").format(get_driver_name(self._driver_code, AppLang.code))
            )

    @Slot()
    def run_with_checkpoint(self) -> None:
        if not self.is_running:
            file_path, _ = QFileDialog.getOpenFileName(
                self.parent(),
                self.tr("Выбор файла"),
                QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation),
                self.tr("Файлы контрольной точки (*.cp)")
            )
            if file_path:
                try:
                    self._signals.update_progress.emit(-1, -1, self._driver_code)

                    checkpoint = CheckPoint.load(file_path)
                    self._service.run_with_checkpoint(checkpoint)

                    self._signals.show_message.emit(
                        self.tr("Процесс «{}» - запущен").format(get_driver_name(self._driver_code, AppLang.code)),
                        2000
                    )

                except Exception as exception:
                    _logger.exception(exception)
                    QMessageBox.critical(self, self.tr("Запуск"), self.tr("Не удалось открыть файл"))
        else:
            QMessageBox.information(
                self,
                self.tr("Запуск"),
                self.tr("Процесс {} - уже запущен").format(get_driver_name(self._driver_code, AppLang.code))
            )

    @Slot()
    def stop(self) -> None:
        if self.is_running:
            self._service.stop()

            self._signals.show_message.emit(
                self.tr("Процесс «{}» - остановлен").format(get_driver_name(self._driver_code, AppLang.code)),
                2000
            )
        else:
            QMessageBox.information(
                self,
                self.tr("Остановка"),
                self.tr("Процесс «{}» - уже остановлен").format(get_driver_name(self._driver_code, AppLang.code))
            )

    @Slot()
    def stop_with_checkpoint(self) -> None:
        if self.is_running:
            file_path, _ = QFileDialog.getSaveFileName(
                self.parent(),
                self.tr("Сохранить файл"),
                QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation),
                self.tr("Файлы контрольной точки (*.cp)")
            )
            if file_path:
                self._service.stop_with_checkpoint(file_path)

                self._signals.show_message.emit(
                    self.tr("Процесс «{}» остановлен").format(get_driver_name(self._driver_code, AppLang.code)),
                    2000
                )
        else:
            QMessageBox.information(
                self,
                self.tr("Остановка"),
                self.tr("Процесс «{}» уже остановлен").format(get_driver_name(self._driver_code, AppLang.code))
            )

    @Slot()
    def save_checkpoint(self) -> None:
        if self.is_running:
            file_path, _ = QFileDialog.getSaveFileName(
                self.parent(),
                self.tr("Сохранить файл"),
                QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation),
                self.tr("Файлы контрольной точки (*.cp)")
            )

            if file_path:
                self._service.save_checkpoint(file_path)
        else:
            QMessageBox.critical(
                self,
                self.tr("Сохранение контрольной точки"),
                self.tr("Процесс «{}» не запущен").format(get_driver_name(self._driver_code, AppLang.code))
            )

    @asyncSlot()
    async def show_info(self) -> None:
        if self.is_running:
            information = await self._service.get_information()
            if information:
                InformationDialog(information, self).exec()
            else:
                QMessageBox.critical(self, self.tr("Информация"), self.tr("Не удалось получить данные"))
        else:
            QMessageBox.information(
                self,
                self.tr("Информация"),
                self.tr("Процесс «{}» не запущен").format(get_driver_name(self._driver_code, AppLang.code))
            )

    @Slot()
    def update_scripts(self) -> None:
        if self.is_running:
            self._service.update_scripts()
        else:
            QMessageBox.information(
                self,
                self.tr("Обновление сценариев"),
                self.tr("Процесс «{}» не запущен").format(get_driver_name(self._driver_code, AppLang.code))
            )

    @Slot()
    def update_leagues(self) -> None:
        if self.is_running:
            self._service.update_leagues()
        else:
            QMessageBox.information(
                self,
                self.tr("Обновление лиг"),
                self.tr("Процесс «{}» - не запущен").format(get_driver_name(self._driver_code, AppLang.code))
            )

    def terminate(self) -> None:
        self._service.terminate()

    def update_config(self, config: DriverConfig) -> None:
        self._service.update_config(config)

    def update_db_context(self, db_context: DBContext) -> None:
        self._service.update_db_context(db_context)
