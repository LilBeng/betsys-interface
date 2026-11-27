import ctypes
import logging
from functools import partial
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QSettings, QByteArray, Slot, QPoint, QSize, QThread
from PySide6.QtGui import QIcon, QCloseEvent, QScreen
from PySide6.QtWidgets import (
    QMainWindow,
    QDockWidget,
    QProgressBar,
    QMenu,
    QApplication,
    QMessageBox,
    QTabWidget,
    QTabBar
)
from betsys import (
    __version__,
    DBContext,
    MultiDriverConfig,
    DriverCode,
    SportEventDriver,
    get_driver_name
)
from qasync import asyncSlot

from src import ERRORS, DISPLAY
from src.utils.button import create_icon_push_button
from src.utils.cache import DataCache
from src.utils.lang import AppLang
from src.utils.service import SportEventService, BetSysService
from src.utils.worker import Worker
from src.widgets.console import ConsoleWidget
from src.widgets.driver import DriverToolBar
from src.widgets.information import InformationWidget
from src.widgets.logger import LogWidget
from src.widgets.signal import SignalBorder

_logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    """
    Главное окно.
    """

    def __init__(
            self,
            db_context: DBContext,
            multi_driver_config: MultiDriverConfig,
            only_database: bool,
            *args,
            **kwargs
    ) -> None:
        super().__init__(*args, **kwargs)
        if only_database:
            self.setWindowTitle(f"Betting System [BetSys v.{__version__}] - Database")
        else:
            self.setWindowTitle(f"Betting System [BetSys v.{__version__}] - Client")
        self.setWindowIcon(QIcon(":/resources/icons/bet_sys.png"))

        self.setGeometry(0, 0, 800, 600)

        geo = self.frameGeometry()
        geo.moveCenter(QScreen.availableGeometry(QApplication.primaryScreen()).center())
        self.move(geo.topLeft())

        self.status_bar = self.statusBar()

        self.progress = QProgressBar(self)
        self.progress.setVisible(False)

        self._show_dialog = create_icon_push_button(
            icon=QIcon(":/resources/icons/config.png"),
            tooltip=self.tr("Кэш памяти"),
            parent=self
        )
        self._show_dialog.setFlat(True)
        self._show_dialog.clicked.connect(self.show_cache_dialog)

        self.status_bar.addPermanentWidget(self.progress)
        self.status_bar.addPermanentWidget(self._show_dialog)

        self.menu_bar = self.menuBar()

        self.driver_tool_bar = DriverToolBar(only_database, parent=self)
        self.addToolBar(self.driver_tool_bar)

        log_widget = LogWidget(500, ERRORS, parent=self)
        self.log_dock = QDockWidget(self.tr("Журнал"), self)
        self.log_dock.setObjectName("logging")
        self.log_dock.setWindowIcon(QIcon(":/resources/icons/log.png"))
        self.log_dock.setWidget(log_widget)

        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.log_dock)

        BetSysService.service = SportEventService(db_context, multi_driver_config, parent=self)
        BetSysService.service.status_message.connect(self.show_message)
        BetSysService.service.update_progress.connect(self.sync_update_progress)

        if not only_database:
            self.console_widget = ConsoleWidget(parent=self)
            self.console_widget.show_message.connect(self.show_message)

            self.console_dock = QDockWidget(self.tr("Консоль"), self)
            self.console_dock.setObjectName("console")
            self.console_dock.setWindowIcon(QIcon(":/resources/icons/console.png"))
            self.console_dock.setWidget(self.console_widget)

            self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.console_dock)

            self.tabifyDockWidget(self.log_dock, self.console_dock)
            self.log_dock.raise_()
        else:
            self.tabifiedDockWidgets(self.log_dock)

        view = self.menu_bar.addMenu(self.tr("Вид"))
        if only_database:
            view.addActions(
                [
                    self.log_dock.toggleViewAction(),
                    view.addSeparator(),
                    self.driver_tool_bar.toggleViewAction(),
                ]
            )
        else:
            view.addActions(
                [
                    self.console_dock.toggleViewAction(),
                    self.log_dock.toggleViewAction(),
                    view.addSeparator(),
                    self.driver_tool_bar.toggleViewAction()
                ]
            )

        football = self.menu_bar.addMenu(self.tr("Футбол"))
        if only_database:
            football.addActions(
                [
                    self.driver_tool_bar.football_download
                ]
            )
        else:
            football.addActions(
                [
                    self.driver_tool_bar.football_config,
                    football.addSeparator(),
                    self.driver_tool_bar.football_info,
                    football.addSeparator(),
                    self.driver_tool_bar.football_download,
                    football.addSeparator(),
                    self.driver_tool_bar.football_run,
                    self.driver_tool_bar.football_run_with_checkpoint,
                    football.addSeparator(),
                    self.driver_tool_bar.football_stop,
                    self.driver_tool_bar.football_stop_with_checkpoint,
                    football.addSeparator(),
                    self.driver_tool_bar.football_update_scripts,
                    self.driver_tool_bar.football_update_leagues
                ]
            )
        hockey = self.menu_bar.addMenu(self.tr("Хоккей"))
        if only_database:
            hockey.addActions(
                [
                    self.driver_tool_bar.hockey_download,
                ]
            )
        else:
            hockey.addActions(
                [
                    self.driver_tool_bar.hockey_config,
                    hockey.addSeparator(),
                    self.driver_tool_bar.hockey_info,
                    hockey.addSeparator(),
                    self.driver_tool_bar.hockey_download,
                    hockey.addSeparator(),
                    self.driver_tool_bar.hockey_run,
                    self.driver_tool_bar.hockey_run_with_checkpoint,
                    hockey.addSeparator(),
                    self.driver_tool_bar.hockey_stop,
                    self.driver_tool_bar.hockey_stop_with_checkpoint,
                    hockey.addSeparator(),
                    self.driver_tool_bar.hockey_update_scripts,
                    self.driver_tool_bar.hockey_update_leagues
                ]
            )

        volleyball = self.menu_bar.addMenu(self.tr("Волейбол"))
        if only_database:
            volleyball.addActions(
                [
                    self.driver_tool_bar.volleyball_download,
                ]
            )
        else:
            volleyball.addActions(
                [
                    self.driver_tool_bar.volleyball_config,
                    volleyball.addSeparator(),
                    self.driver_tool_bar.volleyball_info,
                    volleyball.addSeparator(),
                    self.driver_tool_bar.volleyball_download,
                    volleyball.addSeparator(),
                    self.driver_tool_bar.volleyball_run,
                    self.driver_tool_bar.volleyball_run_with_checkpoint,
                    volleyball.addSeparator(),
                    self.driver_tool_bar.volleyball_stop,
                    self.driver_tool_bar.volleyball_stop_with_checkpoint,
                    volleyball.addSeparator(),
                    self.driver_tool_bar.volleyball_update_scripts,
                    self.driver_tool_bar.volleyball_update_leagues
                ]
            )

        bd_dao = self.menu_bar.addMenu(self.tr("Базы данных"))
        bd_dao.addActions(
            [
                self.driver_tool_bar.config_dao,
                bd_dao.addSeparator(),
                self.driver_tool_bar.transfer_dao,
                bd_dao.addSeparator(),
                self.driver_tool_bar.script_dao,
                self.driver_tool_bar.league_dao,
                self.driver_tool_bar.match_details_dao,
                self.driver_tool_bar.signal_dao,
                self.driver_tool_bar.ai_prompt_dao,
                self.driver_tool_bar.filter_dao
            ]
        )

        if not only_database:
            signals = self.menu_bar.addMenu(self.tr("Сигналы"))
            signals.addActions(
                [
                    self.driver_tool_bar.select_all_signals,
                    self.driver_tool_bar.unselect_all_signals,
                    signals.addSeparator(),
                    self.driver_tool_bar.delete_signals,
                    self.driver_tool_bar.print_signals,
                    signals.addSeparator(),
                    self.driver_tool_bar.create_multi_signal
                ]
            )

        SportEventDriver.progress_updated.connect(self.async_update_progress)

        if not only_database:
            self.driver_tool_bar.football_run.triggered.connect(
                partial(BetSysService.service.run, DriverCode.FOOTBALL, False)
            )
            self.driver_tool_bar.hockey_run.triggered.connect(
                partial(BetSysService.service.run, DriverCode.HOCKEY, False)
            )
            self.driver_tool_bar.volleyball_run.triggered.connect(
                partial(BetSysService.service.run, DriverCode.VOLLEYBALL, False)
            )
            self.driver_tool_bar.football_run_with_checkpoint.triggered.connect(
                partial(BetSysService.service.run, DriverCode.FOOTBALL, True)
            )
            self.driver_tool_bar.hockey_run_with_checkpoint.triggered.connect(
                partial(BetSysService.service.run, DriverCode.HOCKEY, True)
            )
            self.driver_tool_bar.volleyball_run_with_checkpoint.triggered.connect(
                partial(BetSysService.service.run, DriverCode.VOLLEYBALL, True)
            )
            self.driver_tool_bar.football_stop.triggered.connect(
                partial(self.stop_driver, DriverCode.FOOTBALL, False)
            )
            self.driver_tool_bar.hockey_stop.triggered.connect(
                partial(self.stop_driver, DriverCode.HOCKEY, False)
            )
            self.driver_tool_bar.volleyball_stop.triggered.connect(
                partial(self.stop_driver, DriverCode.VOLLEYBALL, False)
            )
            self.driver_tool_bar.football_stop_with_checkpoint.triggered.connect(
                partial(self.stop_driver, DriverCode.FOOTBALL, True)
            )
            self.driver_tool_bar.hockey_stop_with_checkpoint.triggered.connect(
                partial(self.stop_driver, DriverCode.HOCKEY, True)
            )
            self.driver_tool_bar.volleyball_stop_with_checkpoint.triggered.connect(
                partial(self.stop_driver, DriverCode.VOLLEYBALL, True)
            )
            self.driver_tool_bar.football_info.triggered.connect(
                partial(self.show_information, DriverCode.FOOTBALL)
            )
            self.driver_tool_bar.hockey_info.triggered.connect(
                partial(self.show_information, DriverCode.HOCKEY)
            )
            self.driver_tool_bar.volleyball_info.triggered.connect(
                partial(self.show_information, DriverCode.VOLLEYBALL)
            )
            self.driver_tool_bar.football_update_scripts.triggered.connect(
                partial(BetSysService.service.update_data, DriverCode.FOOTBALL, True)
            )
            self.driver_tool_bar.hockey_update_scripts.triggered.connect(
                partial(BetSysService.service.update_data, DriverCode.HOCKEY, True)
            )
            self.driver_tool_bar.volleyball_update_scripts.triggered.connect(
                partial(BetSysService.service.update_data, DriverCode.VOLLEYBALL, True)
            )
            self.driver_tool_bar.football_update_leagues.triggered.connect(
                partial(BetSysService.service.update_data, DriverCode.FOOTBALL, False)
            )
            self.driver_tool_bar.hockey_update_leagues.triggered.connect(
                partial(BetSysService.service.update_data, DriverCode.HOCKEY, False)
            )
            self.driver_tool_bar.volleyball_update_leagues.triggered.connect(
                partial(BetSysService.service.update_data, DriverCode.VOLLEYBALL, False)
            )
            self.driver_tool_bar.football_config.triggered.connect(
                partial(BetSysService.service.edit_driver_config, DriverCode.FOOTBALL)
            )
            self.driver_tool_bar.hockey_config.triggered.connect(
                partial(BetSysService.service.edit_driver_config, DriverCode.HOCKEY)
            )
            self.driver_tool_bar.volleyball_config.triggered.connect(
                partial(BetSysService.service.edit_driver_config, DriverCode.VOLLEYBALL)
            )

        self.driver_tool_bar.football_download.triggered.connect(
            partial(BetSysService.service.download_leagues, DriverCode.FOOTBALL)
        )
        self.driver_tool_bar.hockey_download.triggered.connect(
            partial(BetSysService.service.download_leagues, DriverCode.HOCKEY)
        )
        self.driver_tool_bar.volleyball_download.triggered.connect(
            partial(BetSysService.service.download_leagues, DriverCode.VOLLEYBALL)
        )

        self.driver_tool_bar.config_dao.triggered.connect(BetSysService.service.edit_dao_config)
        self.driver_tool_bar.transfer_dao.triggered.connect(BetSysService.service.show_transfer_dao)
        self.driver_tool_bar.script_dao.triggered.connect(BetSysService.service.show_scripts_dialog)
        self.driver_tool_bar.league_dao.triggered.connect(BetSysService.service.show_leagues_dialog)
        self.driver_tool_bar.match_details_dao.triggered.connect(BetSysService.service.show_matches_dialog)
        self.driver_tool_bar.signal_dao.triggered.connect(BetSysService.service.show_signals_dialog)
        self.driver_tool_bar.ai_prompt_dao.triggered.connect(BetSysService.service.show_prompts_dialog)
        self.driver_tool_bar.filter_dao.triggered.connect(BetSysService.service.show_filter_dialog)

        if not only_database:
            self._tab_widget = QTabWidget(self)
            self._tab_widget.setTabsClosable(True)
            self._tab_widget.setDocumentMode(True)

            self._tab_widget.tabBar().setIconSize(QSize(35, 35))
            self._tab_widget.tabBar().setElideMode(Qt.TextElideMode.ElideRight)

            self._tab_widget.tabCloseRequested.connect(self.close_tab)

            self._signal_border = SignalBorder(self)
            self._signal_border.update_progress.connect(self.sync_update_progress)
            self._signal_border.show_message.connect(self.show_message)
            self._signal_border.print_text.connect(self.print_text)
            self._signal_border.customContextMenuRequested.connect(self.show_context_menu)
            self._signal_border.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

            BetSysService.service.signal_event.connect(self._signal_border.event.emit)

            self.driver_tool_bar.select_all_signals.triggered.connect(self._signal_border.select_all)
            self.driver_tool_bar.unselect_all_signals.triggered.connect(self._signal_border.unselect_all)
            self.driver_tool_bar.delete_signals.triggered.connect(self._signal_border.delete_signals)
            self.driver_tool_bar.create_multi_signal.triggered.connect(self._signal_border.create_multi_signal)
            self.driver_tool_bar.print_signals.triggered.connect(self._signal_border.print_signals)

            index = self._tab_widget.addTab(
                self._signal_border,
                QIcon(":/resources/icons/signal.png"),
                self.tr("Сигналы")
            )
            self._tab_widget.tabBar().tabButton(index, QTabBar.ButtonPosition.RightSide).setVisible(False)
            self._tab_widget.setTabVisible(index, False)

            self._signal_border.update_tab_widget.connect(partial(self._update_tab_widget, index))

            self.setCentralWidget(self._tab_widget)

        self._load_config()

        self._thread = QThread()
        self._worker = Worker(self._thread)

    @classmethod
    def get_settings_path(cls) -> str:
        """
        Получить путь к файлу настроек
        """
        return str(Path(DISPLAY))

    def _load_config(self) -> None:
        """
        Загрузка из INI файла.
        """
        settings_file = self.get_settings_path()
        settings = QSettings(str(settings_file), QSettings.Format.IniFormat)

        geometry = settings.value("MainWindow/geometry")
        if geometry and isinstance(geometry, QByteArray):
            self.restoreGeometry(geometry)

        state = settings.value("MainWindow/state")
        if state and isinstance(state, QByteArray):
            self.restoreState(state)

    def _save_config(self) -> None:
        """
        Сохранение в INI файл.
        """
        settings_file = self.get_settings_path()

        settings = QSettings(settings_file, QSettings.Format.IniFormat)

        settings.setValue("MainWindow/geometry", self.saveGeometry())
        settings.setValue("MainWindow/state", self.saveState())

        settings.sync()

    def show_message(self, message: str, timeout: int = 2000) -> None:
        """
        Показать сообщение.

        :param message: Сообщение.
        :param timeout: Таймаут.
        """
        self.status_bar.showMessage(message, timeout)

    def print_text(self, text: str) -> None:
        """
        Показать сообщение.

        :param text: Текст.
        """
        self.console_widget.add_text(text)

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
            BetSysService.service.shutdown_workers()

            ctypes.windll.kernel32.ExitProcess(0)
        else:
            event.ignore()

    @Slot()
    def _update_tab_widget(self, index, visible: bool) -> None:
        self._tab_widget.tabBar().tabButton(index, QTabBar.ButtonPosition.RightSide).setVisible(False)
        self._tab_widget.setTabVisible(index, visible)

    @Slot()
    async def async_update_progress(
            self,
            sender: str,
            value: int,
            max_value: int,
            driver_code: Optional[DriverCode]
    ) -> None:
        self.sync_update_progress(value, max_value, driver_code)

    @Slot()
    def sync_update_progress(self, value: int, max_value: int, driver_code: Optional[DriverCode] = None) -> None:
        if value != max_value or (value == -1 and max_value == -1):
            self.menu_bar.setEnabled(False)
            self.driver_tool_bar.setEnabled(False)
            self.progress.setVisible(True)
        else:
            self.menu_bar.setEnabled(True)
            self.driver_tool_bar.setEnabled(True)
            self.progress.setVisible(False)

        if driver_code is not None:
            self.progress.setFormat(f"{get_driver_name(driver_code, AppLang.code)}... %p%")
        else:
            self.progress.setFormat("%p%")

        if value == -1 and max_value == -1:
            self.progress.setRange(0, 0)
        else:
            self.progress.setMaximum(max_value)
            self.progress.setValue(value)

    @Slot()
    def show_context_menu(self, position: QPoint) -> None:
        """
        Показать контекстное меню.

        :param position: Позиция.
        """
        context_menu = QMenu(self)

        context_menu.addAction(self.driver_tool_bar.select_all_signals)
        context_menu.addAction(self.driver_tool_bar.unselect_all_signals)
        context_menu.addSeparator()
        context_menu.addAction(self.driver_tool_bar.delete_signals)
        context_menu.addAction(self.driver_tool_bar.print_signals)
        context_menu.addSeparator()
        context_menu.addAction(self.driver_tool_bar.create_multi_signal)
        context_menu.exec(self._signal_border.mapToGlobal(position))

    @Slot()
    def show_cache_dialog(self) -> None:
        cache_menu = QMenu(self)
        cache_menu.addAction(
            QIcon(":/resources/icons/download.png"),
            self.tr("Загружено лиг: {}").format(len(DataCache.leagues))
        ).setEnabled(False)
        cache_menu.addAction(
            QIcon(":/resources/icons/download.png"),
            self.tr("Загружено матчей: {}").format(len(DataCache.matches))
        ).setEnabled(False)
        cache_menu.addSeparator()
        clear = cache_menu.addAction(QIcon(":/resources/icons/delete.png"), self.tr("Очистить память"))
        clear.triggered.connect(self._clear_cache)

        global_pos = self._show_dialog.mapToGlobal(QPoint(0, -cache_menu.sizeHint().height()))
        cache_menu.popup(global_pos)

    @asyncSlot()
    async def show_information(self, driver_code: DriverCode) -> None:
        for index in range(self._tab_widget.count()):
            widget = self._tab_widget.widget(index)
            if isinstance(widget, InformationWidget):
                if widget.driver_code == driver_code:
                    self.show_message(self.tr("Вкладка с информацией уже открыта"))
                    return None

        if BetSysService.service.workers.get(driver_code):
            await self.add_tab(driver_code)
        else:
            self.show_message(
                self.tr("Драйвер «{}» не инициализирован").format(get_driver_name(driver_code, AppLang.code))
            )

    @asyncSlot()
    async def add_tab(self, driver_code: DriverCode) -> None:
        icons = {
            DriverCode.FOOTBALL: QIcon(":/resources/icons/football.png"),
            DriverCode.HOCKEY: QIcon(":/resources/icons/hockey.png"),
            DriverCode.VOLLEYBALL: QIcon(":/resources/icons/volleyball.png")
        }

        widget = InformationWidget(driver_code)
        widget.print_text.connect(self.print_text)
        widget.show_message.connect(self.show_message)
        widget.update_progress.connect(self.sync_update_progress)
        index = self._tab_widget.addTab(widget, icons.get(driver_code), get_driver_name(driver_code, AppLang.code))
        self._tab_widget.setCurrentIndex(index)

    @Slot()
    def stop_driver(self, driver_code: DriverCode, is_checkpoint: bool) -> None:
        for index in range(self._tab_widget.count()):
            widget = self._tab_widget.widget(index)
            if isinstance(widget, InformationWidget):
                if widget.driver_code == driver_code:
                    self.close_tab(index)

        BetSysService.service.stop(driver_code, is_checkpoint)

    @Slot()
    def close_tab(self, index: int) -> None:
        widget = self._tab_widget.widget(index)
        self._tab_widget.removeTab(index)
        widget.deleteLater()

    def _clear_cache(self) -> None:
        def _clear():
            BetSysService.service.update_progress.emit(-1, -1, None)
            cache = DataCache()
            cache.clear()
            self.show_message(self.tr("Память очищена"))
            BetSysService.service.update_progress.emit(1, 1, None)

        self._worker.start(None, _clear)
