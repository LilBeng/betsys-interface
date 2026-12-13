import logging
from datetime import date
from typing import Optional, Callable, Any

from PySide6.QtCore import QObject, Signal as pysideSignal, QThread
from PySide6.QtWidgets import QWidget
from betsys import (
    SportEventDriver,
    DBContext,
    DriverCode,
    CheckPoint,
    Signal,
    get_driver_name,
    MatchDetails,
    MatchCode,
    EventCode,
    MultiSignal,
    DriverConfig,
    MatchFilterDBModel,
    ObjectTypeCode
)
from betsys.driver.base import Information

from src.process.base import DriverProcess
from src.process.code import StatusCode
from src.process.reader import DriverProcessReader
from src.process.tuple import ProcessResponse
from src.utils.cache import DataCache
from src.utils.decorators import singleton
from src.utils.lang import AppLang
from src.utils.signal import BetSysSignal
from src.utils.worker import Worker

_logger = logging.getLogger(__name__)


class WidgetService(QObject):

    signal_event = pysideSignal(EventCode, Signal, MatchDetails, DriverCode)
    multi_signal_event = pysideSignal(EventCode, MultiSignal, list, list, DriverCode)
    match_event = pysideSignal(EventCode, list, DriverCode)

    def __init__(
            self,
            driver_code: DriverCode,
            db_context: DBContext,
            config: DriverConfig,
            parent: Optional[QWidget] = None,
            num_workers: int = 3,
            update_time: int = 500
    ) -> None:
        super().__init__(parent=parent)
        self._driver_code = driver_code
        self._config = config
        self._db_context = db_context
        self._update_time = update_time

        self._is_running = False

        self._process = DriverProcess(driver_code, db_context.config, config)
        self._process.start()

        self._workers = [Worker(QThread()) for _ in range(num_workers)]

        self._signals = BetSysSignal()

        self._reader = DriverProcessReader(
            process=self._process,
            signal_event=self.signal_event,
            multi_signal_event=self.multi_signal_event,
            match_event=self.match_event
        )
        self._reader.start()

        SportEventDriver.progress_updated.connect(self._update_progress)

    @staticmethod
    def get_match_code(driver_code: DriverCode) -> Optional[MatchCode]:
        if driver_code == DriverCode.FOOTBALL:
            return MatchCode.FOOTBALL
        elif driver_code == DriverCode.HOCKEY:
            return MatchCode.HOCKEY
        elif driver_code == DriverCode.VOLLEYBALL:
            return MatchCode.VOLLEYBALL
        else:
            return None

    @property
    def is_running(self) -> bool:
        return self._is_running

    @property
    def match_code(self) -> MatchCode:
        if self._driver_code == DriverCode.FOOTBALL:
            return MatchCode.FOOTBALL
        elif self._driver_code == DriverCode.HOCKEY:
            return MatchCode.HOCKEY
        else:
            return MatchCode.VOLLEYBALL

    @property
    def db_context(self) -> DBContext:
        return self._db_context

    @staticmethod
    def get_property_name(cls: object, prop: callable) -> Optional[str]:
        for name, attr in cls.__dict__.items():
            if attr is prop:
                return name
        return None

    def terminate(self) -> None:
        self._reader.stop()
        self._process.shutdown()

    def update_config(self, config: DriverConfig) -> None:
        if self.is_running:
            _logger.error(f"Widget service (code={self._driver_code}) driver config not updated")
        else:
            self._config = config

            self._reader.stop()
            self._process.stop()

            self._process = DriverProcess(self._driver_code, self._db_context.config, self._config)
            self._process.start()

            self._reader = DriverProcessReader(
                self._process,
                self.signal_event,
                self.multi_signal_event,
                self.match_event
            )
            self._reader.start()

            _logger.info(f"Widget service (code={self._driver_code}) driver config updated")

    def update_db_context(self, db_context: DBContext) -> None:
        if self.is_running:
            _logger.error(f"Widget service (code={self._driver_code}) DB context not updated")
        else:
            self._db_context = db_context

            self._reader.stop()
            self._process.shutdown()

            self._process = DriverProcess(self._driver_code, self._db_context.config, self._config)
            self._process.start()

            self._reader = DriverProcessReader(
                self._process,
                self.signal_event,
                self.multi_signal_event,
                self.match_event
            )
            self._reader.start()

            _logger.info(f"Widget service (code={self._driver_code}) DB context updated")

    def run(self, started_date: date) -> None:
        if not self.is_running:
            self._process.call_method(
                SportEventDriver.__name__,
                SportEventDriver.run.__name__,
                started_date
            )

            self._is_running = True

        else:
            _logger.warning(
                f"Widget service (code={self._driver_code}) driver (code={self._driver_code}) already running"
            )

    def run_with_checkpoint(self, checkpoint: CheckPoint) -> None:
        if not self.is_running:
            self._process.call_method(
                SportEventDriver.__name__,
                SportEventDriver.run_with_checkpoint.__name__,
                checkpoint
            )

            self._is_running = True
        else:
            _logger.warning(
                f"Widget service (code={self._driver_code}) driver (code={self._driver_code}) already running"
            )

    def stop(self) -> None:
        if self._is_running:
            self._process.call_method(
                SportEventDriver.__name__,
                SportEventDriver.stop.__name__
            )

            self._is_running = False
        else:
            _logger.warning(
                f"Widget service (code={self._driver_code}) driver (code={self._driver_code}) not running"
            )

    def stop_with_checkpoint(self, file_path: str) -> None:
        if self._is_running:
            def _on_success(response: ProcessResponse):
                if response.status == StatusCode.SUCCESS:
                    self._save_checkpoint(file_path, response.result)
                else:
                    _logger.error(response.error)

                self._is_running = False

            self.start_thread(
                self._get_response,
                SportEventDriver.__name__,
                SportEventDriver.stop.__name__,
                True,
                on_success=_on_success
            )

        else:
            _logger.error(
                f"Widget service (code={self._driver_code}) driver (code={self._driver_code}) not running"
            )

    def save_checkpoint(self, file_path: str) -> None:
        if self._is_running:
            def _on_success(response: ProcessResponse):
                if response.status == StatusCode.SUCCESS:
                    self._save_checkpoint(file_path, response.result)
                else:
                    _logger.error(response.error)

            self.start_thread(
                self._get_response,
                SportEventDriver.__name__,
                self.get_property_name(SportEventDriver, SportEventDriver.checkpoint),
                on_success=_on_success
            )
        else:
            _logger.warning(
                f"Widget service (code={self._driver_code}) driver (code={self._driver_code}) not running"
            )

    def update_scripts(self) -> None:
        if self._is_running:
            def _on_success(response: ProcessResponse) -> None:
                if response.status == StatusCode.SUCCESS:
                    if response.result:
                        self._signals.show_message.emit(self.tr("Сценарии обновлены"), 2000)
                    else:
                        self._signals.show_message.emit(self.tr("Не удалось обновить сценарии"), 2000)
                else:
                    _logger.error(response.error)

                    self._signals.show_message.emit(self.tr("Не удалось обновить сценарии"), 2000)

            self.start_thread(
                self._get_response,
                SportEventDriver.__name__,
                SportEventDriver.update_scripts.__name__,
                on_success=_on_success
            )

        else:
            _logger.warning(
                f"Widget service (code={self._driver_code}) driver (code={self._driver_code}) not running"
            )

    def update_leagues(self) -> None:
        if self._is_running:
            def _on_success(response: ProcessResponse) -> None:
                if response.status == StatusCode.SUCCESS:
                    if response.result:
                        self._signals.show_message.emit(self.tr("Лиги обновлены"), 2000)
                    else:
                        self._signals.show_message.emit(self.tr("Не удалось обновить лиги"), 2000)
                else:
                    _logger.error(response.error)

                    self._signals.show_message.emit(self.tr("Не удалось обновить лиги"), 2000)

            self.start_thread(
                self._get_response,
                SportEventDriver.__name__,
                SportEventDriver.update_leagues.__name__,
                on_success=_on_success
            )

        else:
            _logger.warning(
                f"Widget service (code={self._driver_code}) driver (code={self._driver_code}) not running"
            )

    async def get_match_filters(self) -> list[MatchFilterDBModel]:
        return await self._db_context.filters.get_filters(self.match_code)

    async def get_information(self) -> Optional[Information]:
        if self._is_running:
            response = self._get_response(
                SportEventDriver.__name__,
                self.get_property_name(SportEventDriver, SportEventDriver.information)
            )

            if response.status == StatusCode.SUCCESS:
                return response.result
            else:
                _logger.error(response.error)
        else:
            _logger.warning(
                f"Widget service (code={self._driver_code}) driver (code={self._driver_code}) not running"
            )

    async def download_leagues(self) -> bool:
        try:
            flag = await SportEventDriver.download_leagues(
                self._db_context,
                self.match_code,
                self._config.scraper_config,
                self._config.lang_code
            )
            if flag:
                DataCache.leagues.clear()

            return flag

        except Exception as exception:
            _logger.exception(exception)

        return False

    def add_signal(self, signal: Signal, on_success: Optional[Callable] = None) -> None:
        self.get_object(
            SportEventDriver.__name__,
            SportEventDriver.add_signal.__name__,
            signal,
            on_success=on_success
        )

    def add_multi_signal(self, multi_signal: MultiSignal, on_success: Optional[Callable] = None) -> None:
        self.get_object(
            SportEventDriver.__name__,
            SportEventDriver.add_multi_signal.__name__,
            multi_signal,
            on_success=on_success
        )

    def generate_assistant_match_messages(self, match_ids: list[str], on_success: Optional[Callable] = None) -> None:
        self.get_object(
            SportEventDriver.__name__,
            SportEventDriver.generate_assistant_match_messages_bulk.__name__,
            match_ids,
            on_success=on_success
        )

    def generate_assistant_signal_messages(self, signal_ids: list[str], on_success: Optional[Callable] = None) -> None:
        self.get_object(
            SportEventDriver.__name__,
            SportEventDriver.generate_assistant_signal_messages_bulk.__name__,
            signal_ids,
            on_success=on_success
        )

    def delete_signals(self, signal_ids: list[str], on_success: Optional[Callable] = None) -> None:
        self.get_object(
            CheckPoint.__name__,
            CheckPoint.remove_objects.__name__,
            ObjectTypeCode.SIGNAL,
            signal_ids,
            on_success=on_success
        )

    def delete_multisignals(self, multi_signal_ids: list[str], on_success: Optional[Callable] = None) -> None:
        self.get_object(
            CheckPoint.__name__,
            CheckPoint.remove_objects.__name__,
            ObjectTypeCode.MULTI_SIGNAL,
            multi_signal_ids,
            on_success=on_success
        )

    def invert_signal(self, signal_id: str, on_success: Optional[Callable] = None) -> None:
        self.get_object(
            SportEventDriver.__name__,
            SportEventDriver.invert_signal.__name__,
            signal_id,
            on_success=on_success
        )

    def get_object(
            self,
            target_name: str,
            method_name: str,
            *args,
            on_success: Optional[Callable] = None,
            on_error: Optional[Callable] = None,
            **kwargs
    ) -> None:
        if self._is_running:
            def find_object() -> Any:
                response = self._get_response(target_name, method_name, *args, **kwargs)
                if response and response.status == StatusCode.SUCCESS:
                    return response.result
                else:
                    _logger.error(response.error)

                return None

            self.start_thread(find_object, on_success=on_success, on_error=on_error)
        else:
            _logger.warning(
                f"Widget service (code={self._driver_code}) driver (code={self._driver_code}) not running"
            )

            if on_error:
                on_error(f"Widget service (code={self._driver_code}) driver (code={self._driver_code}) not running")

    def start_thread(self, func: Callable, *args, on_success: Optional[Callable] = None, **kwargs) -> bool:
        is_running_task = False
        for worker in self._workers:
            if not worker.is_running:
                is_running_task = True
                worker.start(func, *args, on_success=on_success, **kwargs)
                break

        return is_running_task

    def _save_checkpoint(self, file_path: str, checkpoint: CheckPoint) -> None:
        try:
            checkpoint.save(file_path)

            _logger.info(f"Checkpoint (code={self._driver_code}) saved: {file_path}")

            self._signals.show_message.emit(
                self.tr("Контрольная точка процесса {} сохранена").format(
                    get_driver_name(self._driver_code, AppLang.code)
                ),
                2000
            )
        except Exception as exception:
            _logger.exception(exception)

    def _get_response(self, target_name: str, method_name: str, *args, **kwargs) -> Optional[ProcessResponse]:
        try:
            self._signals.update_progress.emit(-1, -1, None)

            response = self._process.call_method_and_wait(
                target_name, method_name, *args, timeout=60.0, **kwargs
            )

            self._signals.update_progress.emit(1, 1, None)

            if response.status == StatusCode.SUCCESS:
                return response

        except TimeoutError as exc:
            _logger.error("Timeout: %s", exc)
            self._signals.show_message.emit(self.tr("Превышено время ожидания ответа от процесса"), 2000)
            self._signals.update_progress.emit(1, 1, None)
            return None
        except Exception as exc:
            _logger.exception("Call %s.%s failed", target_name, method_name)
            self._signals.show_message.emit(self.tr("Ошибка вызова процесса: {}").format(exc), 2000)
            self._signals.update_progress.emit(1, 1, None)
            return None

    async def _update_progress(self, sender: str, value: int, max_value: int, driver_code: DriverCode) -> None: # noqa
        self._signals.update_progress.emit(value, max_value, driver_code)


@singleton
class MultiWidgetService(object):
    _services: dict[DriverCode, WidgetService] = {}

    @classmethod
    def registry(cls, driver_code: DriverCode, service: WidgetService) -> None:
        cls._services[driver_code] = service

    @classmethod
    def get(cls, driver_code: DriverCode) -> WidgetService:
        return cls._services[driver_code]
