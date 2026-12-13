import logging
from functools import partial
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QSettings, QByteArray, Slot, QSize, QThread, QPoint
from PySide6.QtGui import QIcon, QCloseEvent, QAction, QGuiApplication
from PySide6.QtWidgets import (
    QMainWindow,
    QDockWidget,
    QMessageBox,
    QTabWidget,
    QDialog,
    QMenu
)
from betsys import (
    __version__,
    DBContext,
    DriverCode,
    get_driver_name
)
from py_rizmi import LicenseGate
from qasync import asyncSlot

from src import ERRORS, DISPLAY, DRIVER, CONFIG
from src.dialogs.config import MultiDriverConfigDialog, DAOConfigDialog
from src.dialogs.filter import MatchFilterDAODialog
from src.dialogs.league import LeagueDAODialog
from src.dialogs.license import LicenseActivationDialog
from src.dialogs.match import MatchDetailsDAODialog
from src.dialogs.prompt import PromptDAODialog
from src.dialogs.script import ScriptDAODialog
from src.dialogs.signal import SignalDAODialog
from src.dialogs.transfer import TransferDialog
from src.utils.cache import DataCache
from src.utils.lang import AppLang
from src.utils.records import get_multiconfig
from src.utils.signal import BetSysSignal
from src.utils.worker import Worker
from src.widgets.bar import StatusToolBar
from src.widgets.console import ConsoleWidget
from src.widgets.logger import LogWidget
from src.widgets.tab import TabWidget

_logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    """
    Главное окно.
    """

    def __init__(
            self,
            gate: LicenseGate,
            db_context: DBContext,
            *args,
            **kwargs
    ) -> None:
        super().__init__(*args, **kwargs)
        self._gate = gate
        self._db_context = db_context

        self.setWindowTitle(f"Betting System [BetSys v.{__version__}]")
        self.setWindowIcon(QIcon(":/resources/icons/bet_sys.png"))

        screen = QGuiApplication.primaryScreen()
        available = screen.availableGeometry()

        width = int(available.width() * 0.9)
        height = int(available.height() * 0.9)

        x = available.x() + (available.width() - width) // 2
        y = available.y() + (available.height() - height) // 2

        self.setGeometry(x, y, width, height)

        self._signals = BetSysSignal()

        self.status_bar = self.statusBar()
        self.status_bar.setSizeGripEnabled(False)

        self.menu_bar = self.menuBar()

        self._thread = QThread()
        self._worker = Worker(self._thread)

        log_widget = LogWidget(500, ERRORS, parent=self)
        self.log_dock = QDockWidget(self.tr("Журнал"), self)
        self.log_dock.setObjectName("logging")
        self.log_dock.setWindowIcon(QIcon(":/resources/icons/log.png"))
        self.log_dock.setWidget(log_widget)

        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.log_dock)

        self.console_widget = ConsoleWidget(parent=self)

        self.console_dock = QDockWidget(self.tr("Консоль"), self)
        self.console_dock.setObjectName("console")
        self.console_dock.setWindowIcon(QIcon(":/resources/icons/console.png"))
        self.console_dock.setWidget(self.console_widget)

        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.console_dock)

        self.tabifyDockWidget(self.log_dock, self.console_dock)
        self.log_dock.raise_()

        total = self.width()
        self.resizeDocks(
            [self.log_dock, self.console_dock],
            [int(total * 0.6), int(total * 0.4)],
            Qt.Orientation.Horizontal
        )

        self.status_toolbar = StatusToolBar(self)
        self.status_toolbar.show_license.triggered.connect(self.show_license)
        self.status_toolbar.delete_memory.triggered.connect(self.show_delete_memory)
        self.status_toolbar.config_driver.triggered.connect(self.show_edit_driver_config_dialog)
        self.status_toolbar.config_dao.triggered.connect(self.show_edit_dao_config_dialog)
        self.status_toolbar.transfer_dao.triggered.connect(self.show_transfer_dao_dialog)
        self.status_toolbar.scripts_dao.triggered.connect(self.show_scripts_dao_dialog)
        self.status_toolbar.leagues_dao.triggered.connect(self.show_leagues_dao_dialog)
        self.status_toolbar.details_dao.triggered.connect(self.show_details_dao_dialog)
        self.status_toolbar.signals_dao.triggered.connect(self.show_signals_dao_dialog)
        self.status_toolbar.prompts_dao.triggered.connect(self.show_prompts_dao_dialog)
        self.status_toolbar.filters_dao.triggered.connect(self.show_filter_dao_dialog)

        self.status_bar.addPermanentWidget(self.status_toolbar)

        self._tab_widget = QTabWidget(self)
        self._tab_widget.setDocumentMode(True)
        self._tab_widget.setMovable(True)

        self._tab_widget.tabBar().setIconSize(QSize(35, 35))
        self._tab_widget.tabBar().setElideMode(Qt.TextElideMode.ElideRight)

        view = self.menu_bar.addMenu(self.tr("Вид"))
        view.addActions(
            [
                self.console_dock.toggleViewAction(),
                self.log_dock.toggleViewAction()
            ]
        )

        self._driver_actions = []

        multi_driver_config = get_multiconfig()
        for driver_code in DriverCode:
            icons = {
                driver_code.FOOTBALL: QIcon(":/resources/icons/football.png"),
                driver_code.HOCKEY: QIcon(":/resources/icons/hockey.png"),
                driver_code.VOLLEYBALL: QIcon(":/resources/icons/volleyball.png")
            }

            widget = TabWidget(driver_code, self._db_context, multi_driver_config.configs.get(driver_code), self)

            driver = self.menu_bar.addMenu(self.tr(get_driver_name(driver_code, AppLang.code)))
            driver.addActions(
                [
                    self.status_toolbar.config_driver,
                    driver.addSeparator(),
                    widget.match_border.toolbar.run,
                    widget.match_border.toolbar.run_with_checkpoint,
                    driver.addSeparator(),
                    widget.match_border.toolbar.stop,
                    widget.match_border.toolbar.stop_with_checkpoint,
                    driver.addSeparator(),
                    widget.match_border.toolbar.save_checkpoint,
                    driver.addSeparator(),
                    widget.match_border.toolbar.update_scripts,
                    widget.match_border.toolbar.update_leagues,
                    widget.match_border.toolbar.update_filters,
                    driver.addSeparator(),
                    widget.match_border.toolbar.download_leagues,
                    driver.addSeparator(),
                    widget.match_border.toolbar.show_info,
                ]
            )

            index = self._tab_widget.addTab(
                widget,
                icons.get(driver_code),
                self.tr(get_driver_name(driver_code, AppLang.code))
            )

            action = QAction(
                text=self.tr(get_driver_name(driver_code, AppLang.code)),
                parent=self,
                checked=True,
                checkable=True
            )

            action.triggered.connect(partial(self._toggle_tab, index))

            self._driver_actions.append(action)

            view.addAction(action)

        bd = self.menu_bar.addMenu(self.tr("Базы данных"))
        bd.addActions(
            [
                self.status_toolbar.config_dao,
                bd.addSeparator(),
                self.status_toolbar.transfer_dao,
                bd.addSeparator(),
                self.status_toolbar.scripts_dao,
                self.status_toolbar.leagues_dao,
                self.status_toolbar.details_dao,
                self.status_toolbar.signals_dao,
                self.status_toolbar.prompts_dao,
                self.status_toolbar.filters_dao
            ]
        )

        self.setCentralWidget(self._tab_widget)

        self._load_config()

        self._signals.show_message.connect(self.show_message)
        self._signals.print_text.connect(self.print_text)
        self._signals.update_progress.connect(self.update_progress)

        self._gate.start_watchdog()

    @classmethod
    def get_settings_path(cls) -> str:
        """
        Получить путь к файлу настроек
        """
        return str(Path(DISPLAY))

    @Slot()
    def delete_memory(self) -> None:
        def _clear():
            self._signals.update_progress.emit(-1, -1, None)
            cache = DataCache()
            cache.clear()
            self.show_message(self.tr("Память очищена"))
            self._signals.update_progress.emit(1, 1, None)

        self._worker.start(_clear)

    @Slot()
    def _toggle_tab(self, index: int) -> None:
        self._tab_widget.setTabVisible(index, not self._tab_widget.isTabVisible(index))

    @Slot()
    def show_message(self, message: str, timeout: int = 2000) -> None:
        self.status_bar.showMessage(message, timeout)

    @Slot()
    def print_text(self, text: str) -> None:
        self.console_widget.add_text(text)

    @Slot()
    def update_progress(self, value: int, max_value: int, driver_code: Optional[DriverCode] = None) -> None:
        if driver_code is not None:
            self.status_toolbar.progress.setFormat(f"{get_driver_name(driver_code, AppLang.code)}... %p%")
        else:
            self.status_toolbar.progress.setFormat("%p%")

        if value == -1 and max_value == -1:
            self.status_toolbar.progress_action.setVisible(True)

            self.status_toolbar.progress.setRange(0, 0)
        else:
            self.status_toolbar.progress_action.setVisible(not (value == max_value))

            self.status_toolbar.progress.setMaximum(max_value)
            self.status_toolbar.progress.setValue(value)

    @Slot()
    def show_edit_driver_config_dialog(self) -> None:
        if codes := self._get_running_driver_code():
            self.show_message(
                self.tr("Остановите работу драйвера - {}").format(
                    [get_driver_name(code, AppLang.code) for code in codes]
                )
            )

            return None

        multi_driver_config = get_multiconfig()

        dialog = MultiDriverConfigDialog(multi_driver_config, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            multi_driver_config.configs = dialog.configs
            try:
                multi_driver_config.save(DRIVER)

                for index in range(self._tab_widget.count()):
                    widget = self._tab_widget.widget(index)
                    if isinstance(widget, TabWidget):
                        widget.update_config(multi_driver_config.configs.get(widget.driver_code))

                _logger.info("File multi driver config saved")

                self.show_message(self.tr("Конфигурация сохранена"))
            except Exception as exception:
                _logger.exception(exception)

                self.show_message(self.tr("Не удалось сохранить конфигурацию"))

    @Slot()
    def show_transfer_dao_dialog(self) -> None:
        dialog = TransferDialog(self._db_context, self)
        dialog.exec()

    @Slot()
    def show_leagues_dao_dialog(self) -> None:
        dialog = LeagueDAODialog(self._db_context, self)
        dialog.exec()

    @Slot()
    def show_details_dao_dialog(self) -> None:
        dialog = MatchDetailsDAODialog(self._db_context, self)
        dialog.exec()

    @Slot()
    def show_scripts_dao_dialog(self) -> None:
        dialog = ScriptDAODialog(self._db_context, self)
        dialog.exec()

    @Slot()
    def show_signals_dao_dialog(self) -> None:
        dialog = SignalDAODialog(self._db_context, self)
        dialog.exec()

    @Slot()
    def show_prompts_dao_dialog(self) -> None:
        dialog = PromptDAODialog(self._db_context, self)
        dialog.exec()

    @Slot()
    def show_filter_dao_dialog(self) -> None:
        dialog = MatchFilterDAODialog(self._db_context, self)
        dialog.exec()

    @asyncSlot()
    async def show_edit_dao_config_dialog(self) -> None:
        if codes := self._get_running_driver_code():
            self.show_message(
                self.tr("Остановите работу драйвера - {}").format(
                    [get_driver_name(code, AppLang.code) for code in codes]
                )
            )

            return None

        dialog = DAOConfigDialog(self._db_context.config, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            config = dialog.config
            try:
                await self._db_context.reconnect(config)

                for index in range(self._tab_widget.count()):
                    widget = self._tab_widget.widget(index)
                    if isinstance(widget, TabWidget):
                        widget.update_db_context(self._db_context)

                config.save(CONFIG)

                _logger.info("File DAO config saved")

                self.show_message(self.tr("Конфигурация БД обновлена"))
            except Exception as exception:
                _logger.exception(exception)

                self.show_message(self.tr("Не удалось обновить конфигурацию БД"))

    @Slot()
    def show_license(self) -> None:
        def _show_activate_license_dialog() -> None:
            dialog = LicenseActivationDialog(self._gate, self)

            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.show_message(self.tr("Лицензия активирована"), 2000)

        try:
            status: dict = self._gate.status_summary()

            state_map = {
                "licensed": self.tr("Лицензировано"),
                "licensed_invalid": self.tr("Лицензия недействительна"),
                "trial_active": self.tr("Пробный период"),
                "trial_expired": self.tr("Пробный период истёк"),
                "tampered": self.tr("Обнаружена подделка"),
                "missing": self.tr("Лицензия не найдена"),
                "error": self.tr("Ошибка")
            }

            state = state_map.get(status.get("state"), self.tr("Неизвестно"))
            days_left = status.get("days_left")
            client = status.get("client")

            menu = QMenu(self)
            menu.addAction(
                QIcon(":/resources/icons/info.png"),
                self.tr("Статус: {}").format(state)
            ).setEnabled(False)

            if days_left is not None:
                menu.addAction(
                    QIcon(":/resources/icons/license.png"),
                    self.tr("Осталось дней: {}").format(days_left)
                ).setEnabled(False)

            if client is not None:
                menu.addAction(
                    QIcon(":/resources/icons/console.png"),
                    self.tr("Клиент: {}").format(client)
                ).setEnabled(False)

            menu.addSeparator()
            activate = menu.addAction(QIcon(":/resources/icons/license.png"), self.tr("Активировать"))
            activate.triggered.connect(_show_activate_license_dialog)

            global_pos = self.status_toolbar.mapToGlobal(QPoint(0, -menu.sizeHint().height()))
            menu.popup(global_pos)
        except Exception as exception:
            _logger.exception(exception)

            self.show_message("Обнаружена ошибка при проверке лицензии", 2000)

    @Slot()
    def show_delete_memory(self) -> None:
        menu = QMenu(self)
        menu.addAction(
            QIcon(":/resources/icons/download.png"),
            self.tr("Загружено лиг: {}").format(len(DataCache.leagues))
        ).setEnabled(False)
        menu.addAction(
            QIcon(":/resources/icons/download.png"),
            self.tr("Загружено матчей: {}").format(len(DataCache.matches))
        ).setEnabled(False)
        menu.addSeparator()
        clear = menu.addAction(QIcon(":/resources/icons/delete.png"), self.tr("Очистить память"))
        clear.triggered.connect(self.delete_memory)

        global_pos = self.status_toolbar.mapToGlobal(QPoint(0, -menu.sizeHint().height()))
        menu.popup(global_pos)

    @Slot()
    def closeEvent(self, event: QCloseEvent) -> None:
        reply = QMessageBox.question(
            self,
            self.tr("Выход"),
            self.tr("Вы уверены, что хотите выйти?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            self._save_config()

            for index in range(self._tab_widget.count()):
                widget = self._tab_widget.widget(index)
                if isinstance(widget, TabWidget):
                    widget.terminate()

            event.accept()
        else:
            event.ignore()

    def _save_config(self) -> None:
        settings_file = self.get_settings_path()

        settings = QSettings(settings_file, QSettings.Format.IniFormat)

        settings.setValue("MainWindow/geometry", self.saveGeometry())
        settings.setValue("MainWindow/state", self.saveState())

        hidden = []
        for index in range(self._tab_widget.count()):
            if not self._tab_widget.isTabVisible(index):
                hidden.append(index)

        settings.setValue("Tabs/hidden", hidden)

        settings.sync()

    def _load_config(self) -> None:
        settings_file = self.get_settings_path()
        settings = QSettings(str(settings_file), QSettings.Format.IniFormat)

        geometry = settings.value("MainWindow/geometry")
        if geometry and isinstance(geometry, QByteArray):
            self.restoreGeometry(geometry)

        state = settings.value("MainWindow/state")
        if state and isinstance(state, QByteArray):
            self.restoreState(state)

        hidden = settings.value("Tabs/hidden")
        if hidden and isinstance(hidden, list):
            for index in hidden:
                self._tab_widget.setTabVisible(int(index), False)
                self._driver_actions[int(index)].setChecked(False)

    def _get_running_driver_code(self) -> list[DriverCode]:
        codes = []
        for index in range(self._tab_widget.count()):
            widget = self._tab_widget.widget(index)
            if isinstance(widget, TabWidget):
                if widget.is_running:
                    codes.append(widget.driver_code)

        return codes
