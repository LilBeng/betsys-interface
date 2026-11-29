import asyncio
import concurrent.futures
import inspect
import logging
import multiprocessing as mp
import pickle
import queue
import threading
import uuid
from functools import partial
from typing import Any, Optional, Union

from betsys import (
    CheckPoint,
    DBContext,
    DriverCode,
    DriverConfig,
    EventCode,
    LiteDBConfig,
    MatchDetails,
    MultiSignal,
    PostgresDBConfig,
    Signal,
    SportEventDriver,
)

from src.worker.code import StatusCode
from src.worker.handler import QueueHandler
from src.worker.tuple import (
    LogEntry,
    MatchResponse,
    MultiSignalResponse,
    ProgressResponse,
    SignalResponse,
    WorkerResponse,
)

_logger = logging.getLogger(__name__)


_SHUTDOWN_TARGET = "__shutdown__"
_SHUTDOWN_METHOD = "__shutdown__"


class WorkerDriverProcess(object):
    SHUTDOWN_GRACE_SECONDS: float = 1.0

    def __init__(
        self,
        driver_code: DriverCode,
        db_config: Union[PostgresDBConfig, LiteDBConfig],
        driver_config: DriverConfig,
        maxsize: int = 500,
    ) -> None:
        self._driver_code = driver_code
        self._db_config = db_config
        self._driver_config = driver_config

        ctx = mp.get_context("spawn")

        self.commands_queue: mp.Queue = ctx.Queue(maxsize=maxsize)
        self.resources_queue: mp.Queue = ctx.Queue(maxsize=maxsize)
        self.logging_queue: mp.Queue = ctx.Queue(maxsize=maxsize)
        self.signals_queue: mp.Queue = ctx.Queue(maxsize=maxsize)
        self.multi_signals_queue: mp.Queue = ctx.Queue(maxsize=maxsize)
        self.matches_queue: mp.Queue = ctx.Queue(maxsize=maxsize)
        self.progress_queue: mp.Queue = ctx.Queue(maxsize=maxsize)

        self._process = ctx.Process(
            target=WorkerDriverProcess._run,
            args=(
                driver_code,
                db_config,
                driver_config,
                self.commands_queue,
                self.resources_queue,
                self.logging_queue,
                self.signals_queue,
                self.multi_signals_queue,
                self.matches_queue,
                self.progress_queue,
            ),
            name=f"WorkerDriverProcess[{driver_code}]",
            daemon=False,
        )

        self._pending: dict[uuid.UUID, concurrent.futures.Future] = {}
        self._pending_lock = threading.Lock()

        self._reader_started = threading.Event()
        self._reader_stop = threading.Event()
        self._reader_thread = threading.Thread(
            target=self._resources_reader,
            name=f"WorkerDriverProcess[{driver_code}]-reader",
            daemon=True,
        )

        self._shutdown_requested = False

    @property
    def process(self) -> mp.Process:
        return self._process

    @property
    def driver_code(self) -> DriverCode:
        return self._driver_code

    @property
    def is_alive(self) -> bool:
        return self._process.is_alive()

    @staticmethod
    def _run(
        driver_code: DriverCode,
        db_config: Union[PostgresDBConfig, LiteDBConfig],
        driver_config: DriverConfig,
        commands_queue: mp.Queue,
        resources_queue: mp.Queue,
        logging_queue: mp.Queue,
        signals_queue: mp.Queue,
        multi_signals_queue: mp.Queue,
        matches_queue: mp.Queue,
        progress_queue: mp.Queue
    ) -> None:
        handler: Optional[QueueHandler] = None
        loop: Optional[asyncio.AbstractEventLoop] = None
        driver: Optional[SportEventDriver] = None
        db_context: Optional[DBContext] = None

        try:
            handler = QueueHandler(logging_queue)
            logging.getLogger().addHandler(handler)
            logging.getLogger().setLevel(logging.DEBUG)

            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            db_context = DBContext(db_config)
            driver = SportEventDriver(driver_code, db_context, driver_config)

            driver.signal_event.connect(
                partial(WorkerDriverProcess._connected_signal, signals_queue),
                weak=False
            )
            driver.multi_signal_event.connect(
                partial(
                    WorkerDriverProcess._connected_multi_signal,
                    multi_signals_queue,
                ),
                weak=False
            )
            driver.match_event.connect(
                partial(WorkerDriverProcess._connected_match_signal, matches_queue),
                weak=False
            )
            driver.progress_updated.connect(
                partial(WorkerDriverProcess._connected_progress, progress_queue),
                weak=False
            )

            loop.create_task(
                WorkerDriverProcess._command_listener(
                    driver, commands_queue, resources_queue
                )
            )
            loop.run_forever()

        except Exception as exc:
            _logger.exception("[%s] fatal error in _run: %r", driver_code, exc)
        finally:
            if loop is not None:
                try:
                    pending = asyncio.all_tasks(loop)
                    for task in pending:
                        task.cancel()
                    if pending:
                        loop.run_until_complete(
                            asyncio.gather(*pending, return_exceptions=True)
                        )
                    loop.close()
                except Exception as exc:
                    _logger.exception("[%s] error in _run: %r", driver_code, exc)

            for obj, label in ((driver, "driver"), (db_context, "db_context")):
                if obj is None:
                    continue
                close = getattr(obj, "close", None)
                if callable(close):
                    try:
                        close()
                    except Exception as exc:
                        _logger.warning("[%s] error closing %s: %r", driver_code, label, exc)

            if handler is not None:
                try:
                    logging.getLogger().removeHandler(handler)
                except Exception as exc:
                    _logger.warning("[%s] error closing %s: %r", driver_code, exc)

            _logger.info("[%s] worker process finished", driver_code)

    @staticmethod
    def _safe_put(q: mp.Queue, item: Any) -> None:
        try:
            q.put_nowait(item)
        except queue.Full:
            _logger.warning("Queue is full, dropping %r", type(item).__name__)
        except (EOFError, OSError, ValueError):
            pass

    @staticmethod
    async def _connected_signal(
        signal_queue: mp.Queue,
        sender: str,
        code: EventCode,
        signal: Signal,
        match: MatchDetails,
        driver_code: DriverCode
    ) -> None:
        WorkerDriverProcess._safe_put(
            signal_queue,
            SignalResponse(
                sender=sender,
                event_code=code,
                signal=signal,
                match=match,
                driver_code=driver_code,
            )
        )

    @staticmethod
    async def _connected_multi_signal(
        multi_signals_queue: mp.Queue,
        sender: str,
        code: EventCode,
        multi_signal: MultiSignal,
        signals: list[Signal],
        matches: list[MatchDetails],
        driver_code: DriverCode
    ) -> None:
        WorkerDriverProcess._safe_put(
            multi_signals_queue,
            MultiSignalResponse(
                sender=sender,
                event_code=code,
                multi_signal=multi_signal,
                signals=signals,
                matches=matches,
                driver_code=driver_code,
            )
        )

    @staticmethod
    async def _connected_match_signal(
        matches_queue: mp.Queue,
        sender: str,
        code: EventCode,
        matches: list[MatchDetails],
        driver_code: DriverCode
    ) -> None:
        WorkerDriverProcess._safe_put(
            matches_queue,
            MatchResponse(
                sender=sender,
                event_code=code,
                matches=matches,
                driver_code=driver_code,
            )
        )

    @staticmethod
    async def _connected_progress(
        progress_queue: mp.Queue,
        sender: str,
        value: int,
        max_value: int,
        driver_code: DriverCode
    ) -> None:
        WorkerDriverProcess._safe_put(
            progress_queue,
            ProgressResponse(
                sender=sender,
                value=value,
                max_value=max_value,
                driver_code=driver_code,
            )
        )

    @staticmethod
    async def _command_listener(driver: SportEventDriver, commands_queue: mp.Queue, resources_queue: mp.Queue) -> None:
        loop = asyncio.get_running_loop()

        while True:
            try:
                worker_response: WorkerResponse = await loop.run_in_executor(
                    None, commands_queue.get
                )
            except asyncio.CancelledError:
                return None
            except (EOFError, OSError, ValueError):
                return None

            # Graceful shutdown
            if (
                worker_response.target == _SHUTDOWN_TARGET
                or worker_response.method == _SHUTDOWN_METHOD
            ):
                WorkerDriverProcess._safe_put(resources_queue, worker_response)
                loop.stop()
                return None

            # Обработка вызова
            try:
                obj = WorkerDriverProcess._resolve_target(
                    driver, worker_response.target
                )
                if obj is None:
                    worker_response.status = StatusCode.ERROR
                    worker_response.error = f"Unknown target: {worker_response.target!r}"
                else:
                    attr = getattr(obj, worker_response.method)

                    if isinstance(getattr(type(obj), worker_response.method, None), property):
                        worker_response.result = attr
                    elif inspect.iscoroutinefunction(attr):
                        worker_response.result = await attr(*worker_response.args, **worker_response.kwargs)
                    elif callable(attr):
                        worker_response.result = attr(*worker_response.args, **worker_response.kwargs)
                    else:
                        worker_response.result = attr

                    worker_response.status = StatusCode.SUCCESS

            except Exception as exc:
                _logger.exception("Call %s.%s failed: %r", worker_response.target, worker_response.method, exc)

                worker_response.status = StatusCode.ERROR
                worker_response.error = repr(exc)

            WorkerDriverProcess._safe_put(resources_queue, worker_response)

    @staticmethod
    def _resolve_target(driver: SportEventDriver, target_name: str) -> Optional[Any]:
        if target_name == SportEventDriver.__name__:
            return driver
        if target_name == CheckPoint.__name__:
            return getattr(driver, "checkpoint", None)
        if target_name == DBContext.__name__:
            return getattr(driver, "db_context", None)
        return None

    def _resources_reader(self) -> None:
        self._reader_started.set()
        while not self._reader_stop.is_set():
            try:
                resp: WorkerResponse = self.resources_queue.get(timeout=0.5)
            except queue.Empty:
                continue
            except (EOFError, OSError, ValueError):
                return None

            try:
                call_id = resp.call_id
            except AttributeError:
                _logger.warning("_resources_reader: got malformed response %r", type(resp).__name__)
                continue

            with self._pending_lock:
                fut = self._pending.pop(call_id, None)
            if fut is not None and not fut.done():
                try:
                    fut.set_result(resp)
                except Exception as exc:
                    _logger.debug("_resources_reader: future %s already done: %r", call_id, exc)

    def call_method(self, target_name: str, method_name: str, *args, **kwargs) -> uuid.UUID:
        call_id = uuid.uuid4()

        self.commands_queue.put(
            WorkerResponse(
                call_id=call_id,
                target=target_name,
                method=method_name,
                args=args,
                kwargs=kwargs,
            )
        )

        return call_id

    def call_method_and_wait(
            self,
            target_name: str,
            method_name: str,
            *args,
            timeout: float = 60.0,
            **kwargs
    ) -> WorkerResponse:
        if not self._process.is_alive():
            raise RuntimeError(f"WorkerDriverProcess[{self._driver_code}] is not alive")

        try:
            pickle.dumps((args, kwargs), protocol=pickle.HIGHEST_PROTOCOL)
        except Exception as exc:
            raise TypeError(f"args/kwargs for {target_name}.{method_name} are not picklable: {exc!r}") from exc

        call_id = uuid.uuid4()
        fut: concurrent.futures.Future = concurrent.futures.Future()
        with self._pending_lock:
            self._pending[call_id] = fut

        try:
            self.commands_queue.put(
                WorkerResponse(
                    call_id=call_id,
                    target=target_name,
                    method=method_name,
                    args=args,
                    kwargs=kwargs
                ),
                block=False
            )
        except queue.Full:
            with self._pending_lock:
                self._pending.pop(call_id, None)
            raise RuntimeError(f"commands_queue for {self._driver_code} is full")

        try:
            return fut.result(timeout=timeout)
        except concurrent.futures.TimeoutError:
            with self._pending_lock:
                self._pending.pop(call_id, None)
            raise TimeoutError(
                f"{target_name}.{method_name} timed out after {timeout}s "
                f"(driver={self._driver_code}, call_id={call_id})"
            )

    def get_response(self, call_id: uuid.UUID) -> Optional[WorkerResponse]:
        with self._pending_lock:
            fut = self._pending.get(call_id)
        if fut is None:
            return None
        try:
            return fut.result(timeout=60.0)
        except concurrent.futures.TimeoutError:
            with self._pending_lock:
                self._pending.pop(call_id, None)
            return None

    def start(self) -> None:
        if self._process.is_alive():
            return None

        if not self._reader_thread.is_alive():
            self._reader_stop.clear()
            self._reader_thread = threading.Thread(
                target=self._resources_reader,
                name=f"WorkerDriverProcess[{self._driver_code}]-reader",
                daemon=True
            )
            self._reader_thread.start()
            self._reader_started.wait(timeout=1.0)

        self._process.start()

        _logger.info("start: process [%s] started", self._driver_code)

    def shutdown(self, grace_timeout: Optional[float] = None) -> None:
        if self._shutdown_requested:
            return None

        self._shutdown_requested = True

        grace = grace_timeout if grace_timeout is not None else self.SHUTDOWN_GRACE_SECONDS

        _logger.info("shutdown: requested for [%s] (grace=%.1fs)", self._driver_code, grace)

        if self._process.is_alive():
            try:
                self.commands_queue.put(
                    WorkerResponse(
                        call_id=uuid.uuid4(),
                        target=_SHUTDOWN_TARGET,
                        method=_SHUTDOWN_METHOD,
                        args=(),
                        kwargs={}
                    ),
                    block=False
                )
            except queue.Full:
                _logger.warning("shutdown: commands_queue full for [%s], falling back to force_kill", self._driver_code)

            self._process.join(timeout=grace)
            if not self._process.is_alive():
                _logger.info("shutdown: process [%s] exited gracefully", self._driver_code)

        if self._process.is_alive():
            _logger.warning("shutdown: process [%s] did not stop in %.1fs, terminating", self._driver_code, grace)
            self.force_kill()

        try:
            self._process.close()
        except ValueError:
            pass

        self._reader_stop.set()
        if self._reader_thread.is_alive():
            self._reader_thread.join(timeout=1.0)

        with self._pending_lock:
            pending = list(self._pending.values())
            self._pending.clear()
        for fut in pending:
            if not fut.done():
                try:
                    fut.set_exception(RuntimeError(f"WorkerDriverProcess[{self._driver_code}] shut down"))
                except Exception as exc:
                    _logger.error(exc)

        _logger.info("shutdown: complete for [%s]", self._driver_code)

    def stop(self, grace_timeout: Optional[float] = None) -> None:
        self.shutdown(grace_timeout=grace_timeout)

    def force_kill(self) -> None:
        if not self._process.is_alive():
            return

        _logger.warning("force_kill: terminating process [%s]", self._driver_code)

        try:
            self._process.terminate()
        except Exception as exc:
            _logger.error("force_kill: terminate failed for [%s]: %r", self._driver_code, exc)
        self._process.join(timeout=1.0)
        if self._process.is_alive():
            _logger.error("force_kill: process [%s] still alive after terminate", self._driver_code)
            try:
                self._process.kill()
            except Exception as exc:
                _logger.error("force_kill: kill failed for [%s]: %r", self._driver_code, exc)

    @staticmethod
    def _drain(q: mp.Queue) -> list[Any]:
        items: list[Any] = []

        try:
            while True:
                items.append(q.get_nowait())
        except queue.Empty:
            pass
        except (EOFError, OSError, ValueError):
            pass

        return items

    def get_logs(self) -> list[LogEntry]:
        return self._drain(self.logging_queue)

    def get_signals(self) -> list[SignalResponse]:
        return self._drain(self.signals_queue)

    def get_multi_signals(self) -> list[MultiSignalResponse]:
        return self._drain(self.multi_signals_queue)

    def get_matches(self) -> list[MatchResponse]:
        return self._drain(self.matches_queue)

    def get_progress(self) -> list[ProgressResponse]:
        return self._drain(self.progress_queue)