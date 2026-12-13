from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QToolBar, QMenu, QToolButton, QLineEdit, QComboBox, QWidget, QSizePolicy, QProgressBar

from src.utils.button import create_tool_button


class MatchToolBar(QToolBar):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.setWindowTitle(self.tr("Панель инструментов"))
        self.setIconSize(QSize(35, 35))

        self._run_button = create_tool_button(
            icon=QIcon(":/resources/icons/run.png"),
            tooltip=self.tr("Запустить"),
            parent=self
        )

        self._run_menu = QMenu(self._run_button)

        self.run = self._run_menu.addAction(
            QIcon(":/resources/icons/run.png"),
            self.tr("Запустить")
        )
        self.run_with_checkpoint = self._run_menu.addAction(
            QIcon(":/resources/icons/run.png"),
            self.tr("Запустить [Контрольная точка]")
        )

        self._run_button.setMenu(self._run_menu)
        self._run_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

        self.addWidget(self._run_button)

        self._stop_button = create_tool_button(
            icon=QIcon(":/resources/icons/stop.png"),
            tooltip=self.tr("Остановить"),
            parent=self
        )

        self._stop_menu = QMenu(self._stop_button)

        self.stop = self._stop_menu.addAction(
            QIcon(":/resources/icons/stop.png"),
            self.tr("Остановить")
        )
        self.stop_with_checkpoint = self._stop_menu.addAction(
            QIcon(":/resources/icons/stop.png"),
            self.tr("Остановить [Контрольная точка]")
        )

        self._stop_button.setMenu(self._stop_menu)
        self._stop_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

        self.addWidget(self._stop_button)

        self.save_checkpoint = self.addAction(
            QIcon(":/resources/icons/save.png"),
            self.tr("Сохранить контрольную точку")
        )

        self._update_button = create_tool_button(
            icon=QIcon(":/resources/icons/update.png"),
            tooltip=self.tr("Обновить"),
            parent=self
        )

        self._update_menu = QMenu(self._update_button)

        self.update_scripts = self._update_menu.addAction(
            QIcon(":/resources/icons/update.png"),
            self.tr("Обновить сценарии")
        )
        self.update_leagues = self._update_menu.addAction(
            QIcon(":/resources/icons/update.png"),
            self.tr("Обновить лиги")
        )
        self.update_filters = self._update_menu.addAction(
            QIcon(":/resources/icons/update.png"),
            self.tr("Обновить фильтры")
        )

        self._update_button.setMenu(self._update_menu)
        self._update_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

        self.addWidget(self._update_button)

        self.download_leagues = self.addAction(
            QIcon(":/resources/icons/download.png"),
            self.tr("Загрузить лиги")
        )

        self.show_info = self.addAction(
            QIcon(":/resources/icons/info.png"),
            self.tr("Информация")
        )

        self.search_input = QLineEdit(self)
        self.search_input.setPlaceholderText(self.tr("Введите текст для поиска ..."))

        self.filters = QComboBox(self)
        self.filters.setMinimumWidth(250)

        spacer = QWidget(sizePolicy=QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred))

        self.addWidget(spacer)
        self.addWidget(self.search_input)
        self.addWidget(self.filters)


class StatusToolBar(QToolBar):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.progress = QProgressBar(self)

        self.progress_action = self.addWidget(self.progress)
        self.progress_action.setVisible(False)

        self.setWindowTitle(self.tr("Базы данных"))
        self.setIconSize(QSize(30, 30))

        self.config_driver = self.addAction(
            QIcon(":/resources/icons/config.png"),
            self.tr("Конфигурация")
        )

        self.delete_memory = self.addAction(
            QIcon(":/resources/icons/delete.png"),
            self.tr("Очистить память")
        )

        self.addSeparator()

        self._button = create_tool_button(
            icon=QIcon(":/resources/icons/dao.png"),
            tooltip=self.tr("Базы данных"),
            parent=self
        )

        self._menu = QMenu(self._button)

        self.config_dao = self._menu.addAction(
            QIcon(":/resources/icons/config.png"),
            self.tr("Конфигурация")
        )
        self._menu.addSeparator()

        self.transfer_dao = self._menu.addAction(
            QIcon(":/resources/icons/update.png"),
            self.tr("Обмен данными")
        )
        self._menu.addSeparator()

        self.scripts_dao = self._menu.addAction(
            QIcon(":/resources/icons/dao.png"),
            self.tr("БД Сценарии")
        )
        self.leagues_dao = self._menu.addAction(
            QIcon(":/resources/icons/dao.png"),
            self.tr("БД Лиги")
        )
        self.details_dao = self._menu.addAction(
            QIcon(":/resources/icons/dao.png"),
            self.tr("БД Матчи")
        )
        self.signals_dao = self._menu.addAction(
            QIcon(":/resources/icons/dao.png"),
            self.tr("БД Сигналы")
        )
        self.prompts_dao = self._menu.addAction(
            QIcon(":/resources/icons/dao.png"),
            self.tr("БД Промты")
        )

        self.filters_dao = self._menu.addAction(
            QIcon(":/resources/icons/dao.png"),
            self.tr("БД Фильтры")
        )

        self._button.setMenu(self._menu)
        self._button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

        self.addWidget(self._button)

        self.addSeparator()

        self.show_license = self.addAction(
            QIcon(":/resources/icons/license.png"),
            self.tr("Лицензия")
        )


class SignalToolBar(QToolBar):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.setWindowTitle(self.tr("Панель инструментов"))
        self.setIconSize(QSize(35, 35))

        self._button = create_tool_button(
            icon=QIcon(":/resources/icons/focus.png"),
            tooltip=self.tr("Выбрать"),
            parent=self
        )

        self._select_menu = QMenu(self._button)

        self.select_all = self._select_menu.addAction(
            QIcon(":/resources/icons/checked.png"),
            self.tr("Выбрать все"),
        )

        self.unselect_all = self._select_menu.addAction(
            QIcon(":/resources/icons/unchecked.png"),
            self.tr("Снять выделение"),
        )

        self._button.setMenu(self._select_menu)
        self._button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

        self.addWidget(self._button)

        self.addSeparator()

        self.delete_signals = self.addAction(
            QIcon(":/resources/icons/delete.png"),
            self.tr("Удалить"),
        )

        self.print_signals = self.addAction(
            QIcon(":/resources/icons/console.png"),
            self.tr("Вывести информацию в консоль")
        )

        self.addSeparator()

        self.run_assistant = self.addAction(
            QIcon(":/resources/icons/run.png"),
            self.tr("Запустить анализ ИИ")
        )

        self.addSeparator()

        self.create_multi_signal = self.addAction(
            QIcon(":/resources/icons/multi_signal.png"),
            self.tr("Объединить в экспресс"),
        )

        self.search_input = QLineEdit(self)
        self.search_input.setPlaceholderText(self.tr("Введите текст для поиска ..."))

        spacer = QWidget(sizePolicy=QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred))

        self.addWidget(spacer)
        self.addWidget(self.search_input)


class MultiSignalToolBar(QToolBar):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.setWindowTitle(self.tr("Панель инструментов"))
        self.setIconSize(QSize(35, 35))

        self._button = create_tool_button(
            icon=QIcon(":/resources/icons/focus.png"),
            tooltip=self.tr("Выбрать"),
            parent=self
        )

        self._select_menu = QMenu(self._button)

        self.select_all = self._select_menu.addAction(
            QIcon(":/resources/icons/checked.png"),
            self.tr("Выбрать все"),
        )

        self.unselect_all = self._select_menu.addAction(
            QIcon(":/resources/icons/unchecked.png"),
            self.tr("Снять выделение"),
        )

        self._button.setMenu(self._select_menu)
        self._button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

        self.addWidget(self._button)

        self.addSeparator()

        self.delete_signals = self.addAction(
            QIcon(":/resources/icons/delete.png"),
            self.tr("Удалить"),
        )

        self.print_signals = self.addAction(
            QIcon(":/resources/icons/console.png"),
            self.tr("Вывести информацию в консоль")
        )

        self.search_input = QLineEdit(self)
        self.search_input.setPlaceholderText(self.tr("Введите текст для поиска ..."))

        spacer = QWidget(sizePolicy=QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred))

        self.addWidget(spacer)
        self.addWidget(self.search_input)
