import hashlib
import os
import shutil
import stat
from typing import Callable, Any

from PySide6.QtCore import QSettings
from betsys import MultiDriverConfig, DriverConfig, DriverCode
from pydantic import ValidationError

from src import RECORDS_DIR, DRIVER

_settings = QSettings(RECORDS_DIR, QSettings.Format.NativeFormat)

_id = "id"
_name = "Records"
_program = "BetSys"


def remove_readonly(func: Callable, path: str, exc_info: Any) -> None: # noqa
    os.chmod(path, stat.S_IWRITE)
    func(path)


def __clear() -> None:
    multiconfig = get_multiconfig()
    multiconfig.data.clear()
    multiconfig.save(DRIVER)

    _settings.clear()

    target_folder = os.path.join(os.environ["LOCALAPPDATA"], _program)
    if os.path.exists(target_folder):
        shutil.rmtree(target_folder, onexc=remove_readonly)


def get_multiconfig() -> MultiDriverConfig:
    if not os.path.exists(DRIVER):
        return _create_multiconfig()

    try:
        config = MultiDriverConfig.load(DRIVER)
    except ValidationError:
        config = _create_multiconfig()

    records = get_records()

    unique = list(set(records) | set(config.data))

    config.data = unique
    config.save(DRIVER)

    _add_records(unique)

    return config


def get_records() -> list[str]:
    size = _settings.beginReadArray(_name)
    records = []
    for index in range(size):
        _settings.setArrayIndex(index)
        records.append(_settings.value(_id))
    _settings.endArray()

    return records


def add_record(text: str) -> bool:
    fingerprint = _fingerprint(text)

    multiconfig = get_multiconfig()
    if fingerprint in multiconfig.data:
        return False

    multiconfig.data.append(fingerprint)
    multiconfig.save(DRIVER)

    records = get_records()
    records.append(fingerprint)
    _add_records(records)

    return True


def validate(text: str) -> bool:
    multiconfig = get_multiconfig()
    fingerprint = _fingerprint(text)
    if fingerprint in multiconfig.data:
        return True

    return False


def _add_records(records: list[str]) -> None:
    _settings.beginWriteArray(_name)
    for i, record in enumerate(records):
        _settings.setArrayIndex(i)
        _settings.setValue(_id, record)
    _settings.endArray()


def _fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _create_multiconfig() -> MultiDriverConfig:
    config = MultiDriverConfig(
        configs={driver_code: DriverConfig() for driver_code in DriverCode},
        data=get_records()
    )
    config.save(DRIVER)

    return config
