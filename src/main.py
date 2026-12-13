import asyncio
import logging
import os
import sys
import traceback
from multiprocessing import set_start_method, freeze_support
from typing import Optional, Union

from PySide6.QtCore import QTranslator, QLibraryInfo, Qt, QProcess, QFile, QTextStream
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
from betsys import LiteDBConfig, DBContext, PostgresDBConfig, create_tables
from py_rizmi import pin_fingerprint, LicenseGate
from pydantic import ValidationError
from qasync import QEventLoop

import resources_rc  # noqa
from src import CONFIG, _DIR
from src.dialogs.config import DAOConfigDialog
from src.dialogs.license import LicenseActivationDialog
from src.widgets.window import MainWindow

_logger = logging.getLogger(__name__)


VENDOR_PUBLIC_KEY = """-----BEGIN PUBLIC KEY-----
MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA2AGBMUVNEYVpTxkRGakZ
oC8Esirxr+niOXWKLgc5XSuwpfw0lAGuRWjbYGKcM6UOAzSobldGrJmznXDklT4y
UnO535nd4djTZ6NW1xDs1FElIiLspEJpVP/w6RAcSqTEC5HeMd4K3V1agzoGuiZ8
dt/HrYGMpgI9ALw5Feq9ZUz4Ozk/ZGgaGqLZA1pe4d0x2FUM7ahXLz73kQWDM6ZF
fm7ka97x+VCysLuq7KF6pzxYb7xBtzByhfE4LyZfAGCPREZ0iY4plth8/u4kWtwb
3Hqbf33E9E3epAHhHPaND9aX6/UNoL9hRkWExDVNZ2JWt9RRfHwEJq6B97Pok+7E
gwIDAQAB
-----END PUBLIC KEY-----
"""

VENDOR_KEY_FINGERPRINT = "9cc07dd6b9ad2333492b7e7e01187b7762055b370a1735272b37d2729030d4ee"


def load_db() -> Optional[Union[LiteDBConfig, PostgresDBConfig]]:
    """
    Загрузка конфигурации БД из файла.
    """
    if not os.path.exists(CONFIG):
        return None

    try:
        return LiteDBConfig.load(CONFIG)
    except ValidationError:
        pass

    try:
        return PostgresDBConfig.load(CONFIG)
    except ValidationError:
        pass


def load_style_sheet(filename: str) -> str:
    file = QFile(filename)
    file.open(QFile.OpenModeFlag.ReadOnly | QFile.OpenModeFlag.Text)
    stream = QTextStream(file)

    return stream.readAll()


def check_dao(db_context: DBContext) -> bool:
    try:
        if asyncio.run(db_context.check_connection()):
            asyncio.run(create_tables(db_context.async_engine))

            return True
    except ExceptionGroup:
        return False


def on_violation(*args, **kwargs) -> None: # noqa
    program = sys.executable
    arguments = sys.argv

    QApplication.instance().quit()

    started, pid = QProcess.startDetached(program, arguments)

    if not started:
        app = QApplication([])
        QMessageBox.critical(
            app.activeModalWidget(),
            app.tr(app.tr("Перезапуск")),
            app.tr(app.tr("Не удалось перезапустить приложение, попробуйте запустить вручную"))
        )


def run() -> None:
    pin_fingerprint(VENDOR_PUBLIC_KEY, VENDOR_KEY_FINGERPRINT)

    app = QApplication([])
    app.setAttribute(Qt.ApplicationAttribute.AA_EnableHighDpiScaling, True)
    app.setAttribute(Qt.ApplicationAttribute.AA_UseHighDpiPixmaps, True)
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)

    font = QFont("Segoe UI", 12)
    app.setFont(font)

    translator = QTranslator()
    translator.load("qt_ru", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath))
    app.installTranslator(translator)

    qt_base_translator = QTranslator()
    qt_base_translator.load("qtbase_ru", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath))
    app.installTranslator(qt_base_translator)

    gate = LicenseGate(
        app_name="BetSys",
        public_key=VENDOR_PUBLIC_KEY,
        expected_fingerprint=VENDOR_KEY_FINGERPRINT,
        config_dir=_DIR,
        enable_watchdog=True,
        on_violation=on_violation
    )

    status = gate.start()
    if status.state != "licensed":
        dlg = LicenseActivationDialog(gate)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            pass
        else:
            sys.exit(0)

    is_load = False
    while not is_load:
        if db_config := load_db():
            try:
                if not is_load:
                    if isinstance(db_config, LiteDBConfig):
                        if not os.path.isfile(db_config.path):
                            QMessageBox.critical(
                                app.activeModalWidget(),
                                app.tr("Подключение"),
                                app.tr("Не удалось найти файл базы данных")
                            )

                            dialog = DAOConfigDialog(db_config)
                            if dialog.exec() == QDialog.DialogCode.Rejected:
                                break
                            else:
                                continue

                db_context = DBContext(db_config)

                flag = check_dao(db_context)
                if flag:
                    loop = QEventLoop(app)

                    main_window = MainWindow(gate, db_context)
                    main_window.show()

                    is_load = True

                    with loop:
                        loop.run_forever()
                else:
                    QMessageBox.critical(
                        app.activeModalWidget(),
                        app.tr("Подключение"),
                        app.tr("Не удалось подключиться к базе данных")
                    )

                    dialog = DAOConfigDialog(db_config)
                    if dialog.exec() == QDialog.DialogCode.Rejected:
                        is_load = True

            except Exception as exception:
                traceback.print_exception(exception)
                QMessageBox.critical(
                    app.activeModalWidget(),
                    app.tr("Критическая ошибка"),
                    str(exception)
                )

                is_load = True

        else:
            dialog = DAOConfigDialog()
            if dialog.exec() == QDialog.DialogCode.Rejected:
                break


if __name__ == "__main__":
    set_start_method('spawn', force=True)
    freeze_support()

    run()
