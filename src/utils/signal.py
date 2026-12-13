from PySide6.QtCore import QObject, Signal
from betsys import DriverCode

from src.utils.decorators import singleton


@singleton
class BetSysSignal(QObject):
    show_message = Signal(str, int)
    print_text = Signal(str)
    update_progress = Signal(int, int, DriverCode)
