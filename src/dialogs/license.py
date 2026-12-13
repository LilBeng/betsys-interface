from typing import Optional

from PySide6.QtCore import Slot, QStandardPaths
from PySide6.QtGui import QIcon, Qt
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QFileDialog,
    QMessageBox,
    QApplication,
    QWidget
)
from betsys import __version__
from py_rizmi import LicenseGate
from py_rizmi.core.hwid import HardwareIdentifier

from src.utils.button import create_icon_push_button
from src.utils.records import validate, add_record


class LicenseActivationDialog(QDialog):
    def __init__(self, gate: LicenseGate, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.gate = gate
        self.hwid = HardwareIdentifier.get_machine_id()
        self.selected_file_path = None

        self.setWindowTitle(self.tr("Активация лицензии"))
        self.setWindowIcon(QIcon(":/resources/icons/license.png"))
        self.setFixedSize(800, 250)

        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.CustomizeWindowHint
            | Qt.WindowType.WindowSystemMenuHint
        )

        bar_layout = QHBoxLayout()
        bar_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        bar_layout.addWidget(QLabel(f"Betting System [BetSys v.{__version__}]"))
        bar_layout.addStretch()

        layout = QVBoxLayout(self)
        layout.addLayout(bar_layout)

        hwid_layout = QHBoxLayout()
        hwid_layout.addWidget(QLabel("Machine ID (HWID):"))

        self.hwid_edit = QLineEdit(self.hwid)
        self.hwid_edit.setReadOnly(True)
        self.hwid_edit.setCursorPosition(0)
        hwid_layout.addWidget(self.hwid_edit, 1)

        copy_btn = create_icon_push_button(
            icon=QIcon(":/resources/icons/copy.png"),
            tooltip=self.tr("Копировать"),
            parent=self
        )
        copy_btn.clicked.connect(self._copy_hwid)
        hwid_layout.addWidget(copy_btn)

        layout.addLayout(hwid_layout)

        hint = QLabel(self.tr("Отправьте этот Machine ID вашему поставщику для получения файла лицензии (.lic)."))
        hint.setWordWrap(True)
        layout.addWidget(hint, alignment=Qt.AlignmentFlag.AlignTop)

        file_layout = QHBoxLayout()
        file_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        file_layout.addWidget(QLabel(self.tr("Файл лицензии:")))

        self.file_path_edit = QLineEdit()
        self.file_path_edit.setReadOnly(True)
        self.file_path_edit.setPlaceholderText(self.tr("Нажмите «Обзор», чтобы выбрать файл .lic"))
        file_layout.addWidget(self.file_path_edit, 1)

        browse_btn = create_icon_push_button(
            icon=QIcon(":/resources/icons/export.png"),
            tooltip=self.tr("Выбрать файл"),
            parent=self
        )
        browse_btn.clicked.connect(self._browse_license)
        file_layout.addWidget(browse_btn)

        layout.addLayout(file_layout)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        activate_btn = QPushButton(self.tr("Активировать"))
        activate_btn.clicked.connect(self._activate_license)
        btn_layout.addWidget(activate_btn)

        cancel_btn = QPushButton(self.tr("Отмена"))
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        layout.addLayout(btn_layout)

    @Slot()
    def _copy_hwid(self) -> None:
        clipboard = QApplication.clipboard()
        clipboard.setText(self.hwid)
        QMessageBox.information(self, self.tr("Скопировано"), self.tr("Machine ID скопирован в буфер обмена."))

    @Slot()
    def _browse_license(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            self.tr("Выбор файла"),
            QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation),
            self.tr("Файлы лицензий (*.lic);;Все файлы (*)")
        )
        if file_path:
            self.selected_file_path = file_path
            self.file_path_edit.setText(file_path)

    @Slot()
    def _activate_license(self) -> None:
        if not self.selected_file_path:
            QMessageBox.warning(
                self,
                self.tr("Не выбран файл"),
                self.tr("Пожалуйста, сначала выберите файл лицензии .lic.")
            )
            return None

        try:
            with open(self.selected_file_path, "r") as file:
                content = file.read()
                if validate(content):
                    QMessageBox.critical(
                        self,
                        self.tr("Ошибка активации"),
                        self.tr("Лицензия уже была активирована")
                    )

                    return None

                result = self.gate.activate_file(self.selected_file_path)
                if result.ok:

                    flag = add_record(content)
                    if flag:
                        QMessageBox.information(
                            self,
                            self.tr("Успешная активация"),
                            self.tr("Лицензия активирована, количество дней: {}").format(result.days_left)
                        )

                        self.accept()
                    else:
                        QMessageBox.information(
                            self,
                            self.tr("Успешная активация"),
                            self.tr("Лицензия активирована, но что-то пошло не так ...")
                        )

                        QApplication.quit()
                else:
                    QMessageBox.critical(
                        self,
                        self.tr("Ошибка активации"),
                        self.tr("Лицензия недействительна:\n{}").format(result.message)
                    )

        except Exception as exception:
            QMessageBox.critical(
                self,
                self.tr("Ошибка активации"),
                self.tr("Лицензия недействительна:\n{}").format(exception)
            )
            return None
