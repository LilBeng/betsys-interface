import logging
from typing import Optional, Any

from PySide6.QtCore import Signal, Qt, QTimer, QModelIndex, QSortFilterProxyModel, QAbstractTableModel
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QTableWidget,
    QHeaderView,
    QAbstractItemView,
    QTableWidgetItem,
    QWidget,
    QTableView
)
from betsys import (
    ScriptDBModel,
    get_match_name,
    get_total_bet_name,
    AIPromptDBModel,
    get_signal_type_name,
    get_match_status_name,
    get_table_headers,
    Row, get_h2h_headers,
    MatchReport,
    Player,
    get_team_headers,
    get_statistic_headers,
    Statistic,
    get_statistic_name,
    ScoreStatistic,
    MatchFilterDBModel,
    LeagueFilter,
    MatchDetailsFilter,
    get_global_event_status_name
)

from src.utils.color import GREEN, RED, GREY
from src.utils.delegate import ResultDelegate
from src.utils.lang import AppLang

_logger = logging.getLogger(__name__)


class MatchTableModel(QAbstractTableModel):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._items: list[Any] = []
        self._index: dict[str, int] = {}
        self._highlighted: dict[str, QColor] = {}

        self._columns = (
            self.tr("Идентификатор"),
            self.tr("Время начала"),
            self.tr("Страна"),
            self.tr("Лига"),
            self.tr("Хозяева"),
            self.tr("Гости"),
            self.tr("Статус"),
            self.tr("Текущая минута")
        )

        self.highlight_color = QColor(46, 90, 172)

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._items)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._columns)

    def headerData(
            self,
            section: int,
            orientation: Qt.Orientation,
            role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal and 0 <= section < len(self._columns):
            return self._columns[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        row, col = index.row(), index.column()
        model = self._items[row]

        if role == Qt.ItemDataRole.DisplayRole:
            return self._display(model, col)
        if role == Qt.ItemDataRole.UserRole:
            return model
        if role == Qt.ItemDataRole.ToolTipRole:
            return str(self._display(model, col))
        if role == Qt.ItemDataRole.BackgroundRole:
            return self._highlighted.get(model.match.match_id)
        return None

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable

    @staticmethod
    def _display(model: Any, col: int) -> Any:
        m = model.match
        summary = m.match_summary
        status_name = get_global_event_status_name(summary.event_status_code, AppLang.code)
        current_time = summary.current_time

        if col == 0:
            return m.match_id
        if col == 1:
            return summary.match_datetime.strftime("%d.%m.%Y %H:%M")
        if col == 2:
            return m.league.country_name
        if col == 3:
            return m.league.league_name
        if col == 4:
            return m.home_team.name
        if col == 5:
            return m.away_team.name
        if col == 6:
            return get_match_status_name(summary.match_status_code, AppLang.code)
        if col == 7:
            return current_time if current_time != -1 else status_name
        return None

    def set_items(self, items: list[Any]) -> None:
        self.beginResetModel()
        self._items = list(items)
        self._highlighted.clear()
        self._rebuild_index()
        self.endResetModel()

    def add_items(self, items: list[Any]) -> None:
        if not items:
            return None

        start = len(self._items)
        self.beginInsertRows(QModelIndex(), start, start + len(items) - 1)
        self._items.extend(items)
        for offset, item in enumerate(items):
            self._index[item.match.match_id] = start + offset

        self.endInsertRows()

    def update_items(self, items: list[Any]) -> None:
        if not items:
            return None
        changed_rows: list[int] = []
        for item in items:
            row = self._index.get(item.match.match_id)
            if row is None:
                continue
            self._items[row] = item
            changed_rows.append(row)
        if not changed_rows:
            return None

        self.dataChanged.emit(
            self.index(min(changed_rows), 0),
            self.index(max(changed_rows), self.columnCount() - 1),
            [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.UserRole, Qt.ItemDataRole.ToolTipRole],
        )

    def delete_items(self, items: list[Any]) -> None:
        rows = sorted(
            (self._index[i.match.match_id] for i in items if i.match.match_id in self._index),
            reverse=True,
        )
        if not rows:
            return None

        for row in rows:
            self.beginRemoveRows(QModelIndex(), row, row)
            del self._items[row]
            self.endRemoveRows()

        self._rebuild_index()

    def clear(self) -> None:
        self.beginResetModel()
        self._items.clear()
        self._index.clear()
        self._highlighted.clear()
        self.endResetModel()

    def get_item(self, match_id: str) -> Optional[Any]:
        row = self._index.get(match_id)
        return None if row is None else self._items[row]

    def row_of(self, match_id: str) -> Optional[int]:
        return self._index.get(match_id)

    @property
    def items(self) -> list[Any]:
        return self._items

    def highlight(self, match_ids: set[str]) -> None:
        changed: list[str] = []
        for mid in match_ids:
            if mid in self._index:
                self._highlighted[mid] = self.highlight_color
                changed.append(mid)
        self._emit_background_for(changed)

    def clear_highlight(self, match_ids: set[str]) -> None:
        changed = [mid for mid in match_ids if self._highlighted.pop(mid, None) is not None]
        self._emit_background_for(changed)

    def _emit_background_for(self, match_ids: list[str]) -> None:
        for mid in match_ids:
            row = self._index.get(mid)
            if row is not None:
                self.dataChanged.emit(
                    self.index(row, 0),
                    self.index(row, self.columnCount() - 1),
                    [Qt.ItemDataRole.BackgroundRole]
                )

    def _rebuild_index(self) -> None:
        self._index = {item.match.match_id: row for row, item in enumerate(self._items)}


class MatchFilterProxyModel(QSortFilterProxyModel):
    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._league_filter = None
        self._details_filter = None
        self._search_text = str()
        self.setDynamicSortFilter(True)

    def set_search_text(self, text: str) -> None:
        self._search_text = text.strip().lower()
        self.invalidateFilter()

    def clear_search(self) -> None:
        self._search_text = str()
        self.invalidateFilter()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        source = self.sourceModel()
        if source is None:
            return True
        index = source.index(source_row, 0, source_parent)
        data = source.data(index, Qt.ItemDataRole.UserRole)
        if data is None:
            return False

        if self._league_filter is not None and not self._league_filter.validate_league(data):
            return False
        if self._details_filter is not None and not self._details_filter.validate_match_details(data):
            return False

        if self._search_text:
            for col in range(source.columnCount()):
                value = source.data(source.index(source_row, col, source_parent), Qt.ItemDataRole.DisplayRole)
                if value is not None and self._search_text in str(value).lower():
                    return True
            return False

        return True

    def set_filters(
            self,
            league_filter: Optional[LeagueFilter],
            details_filter: Optional[MatchDetailsFilter],
    ) -> None:
        self._league_filter = league_filter
        self._details_filter = details_filter
        self.invalidateFilter()

    def clear_filters(self) -> None:
        self._league_filter = None
        self._details_filter = None
        self.invalidateFilter()


class MatchTableWidget(QTableView):
    update_progress = Signal(int, int)
    show_message = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._highlight_ms = 3000

        self.setSortingEnabled(True)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

        self._model = MatchTableModel(self)
        self._proxy = MatchFilterProxyModel(self)
        self._proxy.setSourceModel(self._model)
        self.setModel(self._proxy)

    def _schedule_highlight_clear(self, ids: set[str]) -> None:
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.setInterval(self._highlight_ms)
        timer.timeout.connect(lambda: self._clear_highlight_safe(ids))
        timer.timeout.connect(timer.deleteLater)
        timer.start()

    def _clear_highlight_safe(self, ids: set[str]) -> None:
        try:
            self._model.clear_highlight(ids)
        except RuntimeError:
            pass

    def set_items(self, items: list[Any]) -> None:
        self._model.set_items(items)

    def add_items(self, items: list[Any]) -> None:
        self._model.add_items(items)

    def add_item(self, item: Any) -> None:
        self.add_items([item])

    def update_items(self, items: list[Any]) -> None:
        if not items:
            return None
        ids = {item.match.match_id for item in items}
        self._model.update_items(items)
        self._model.highlight(ids)
        self._schedule_highlight_clear(ids)

    def update_item(self, item: Any) -> None:
        self.update_items([item])

    def delete_items(self, items: list[Any]) -> None:
        self._model.delete_items(items)

    def delete_item(self, item: Any) -> None:
        self.delete_items([item])

    def clear(self) -> None:
        self._model.clear()

    def set_search_text(self, text: str) -> None:
        self._proxy.set_search_text(text)

    def clear_search(self) -> None:
        self._proxy.clear_search()

    def show_all_matches(self) -> None:
        self._proxy.clear_filters()

    def filter_matches(self, model: Any) -> None:
        league_filter = LeagueFilter.decompress(model.league_filter)
        details_filter = MatchDetailsFilter.decompress(model.match_details_filter)
        self._proxy.set_filters(league_filter, details_filter)

    @property
    def models(self) -> list[Any]:
        return self._model.items

    def get_selected_models(self) -> list[Any]:
        rows = {idx.row() for idx in self.selectionModel().selectedRows()}
        result: list[Any] = []
        for proxy_row in rows:
            source_index = self._proxy.mapToSource(self._proxy.index(proxy_row, 0))
            result.append(self._model.items[source_index.row()])
        return result

    def get_row_index(self, model: Any) -> Optional[int]:
        return self._model.row_of(model.match.match_id)

    def check_model(self, model: Any) -> bool:
        return self._model.row_of(model.match.match_id) is not None


class BaseTableWidget(QTableWidget):
    update_progress = Signal(int, int)
    show_message = Signal(str)

    def __init__(self, labels: list[str], *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._labels = labels

        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)

        self.setSortingEnabled(True)

        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.verticalHeader().setVisible(False)

        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)

        self._set_header_labels(self._labels)

    @property
    def models(self) -> list[Any]:
        models = []
        for row_index in range(self.rowCount()):
            item = self.item(row_index, 0)
            models.append(item.data(Qt.ItemDataRole.UserRole))
        return models

    def _set_header_labels(self, labels: list[str]) -> None:
        self.setColumnCount(len(labels))
        self.setRowCount(0)
        self.setHorizontalHeaderLabels(labels)

    def clear(self) -> None:
        super().clear()

        self._set_header_labels(self._labels)

    def get_selected_models(self) -> list[Any]:
        models = []
        for ranges in self.selectedRanges():
            for row in range(ranges.topRow(), ranges.bottomRow() + 1):
                if self.isRowHidden(row):
                    continue
                item = self.item(row, 0)
                if item:
                    models.append(item.data(Qt.ItemDataRole.UserRole))
                else:
                    _logger.error(f"Item not found (row index {row})")
        return models

    def get_row_index(self, model: Any) -> Optional[int]:
        for row in range(self.rowCount()):
            item = self.item(row, 0)
            if item:
                if item.data(Qt.ItemDataRole.UserRole).id == model.id:
                    return row
            else:
                _logger.error(f"Item not found (row index {row})")

    def set_items(self, models: list[Any]) -> None:
        self.setSortingEnabled(False)

        self.clear()

        for index, model in enumerate(models, start=1):
            self.add_item(model)

            if index == 1 or index % 10 == 0 or index == len(models):
                self.update_progress.emit(index, len(models))

        self.setSortingEnabled(True)

    def check_model(self, model: Any) -> bool:
        for row_index in range(self.rowCount()):
            item = self.item(row_index, 0)
            if item.data(Qt.ItemDataRole.DisplayRole) == model.id:
                return True

        return False

    def filter_table_rows(self, search_text: str) -> None:
        self.setSortingEnabled(False)

        for row in range(self.rowCount()):
            found = False
            for col in range(self.columnCount()):
                item = self.item(row, col)
                if item and search_text.lower() in item.text().lower():
                    found = True
                    break

            self.setRowHidden(row, not found)

        self.setSortingEnabled(True)

    def show_all_rows(self) -> None:
        for row in range(self.rowCount()):
            self.setRowHidden(row, False)

    def delete_item(self, model: Any) -> None:
        row_index = self.get_row_index(model)
        if row_index is not None:
            self.removeRow(row_index)

            self.show_message.emit(self.tr("Модель [{}] удалена").format(model.id))

    def add_item(self, model: Any) -> None:
        ...

    def update_item(self, model: Any) -> None:
        ...


class ScriptTableWidget(BaseTableWidget):

    def __init__(self, *args, **kwargs) -> None:
        labels = [
            self.tr("Идентификатор"),
            self.tr("Описание"),
            self.tr("Тип игры"),
            self.tr("Тип ставки"),
            self.tr("Тип сигнала"),
            self.tr("Активность")
        ]

        super().__init__(labels, *args, **kwargs)

    def add_item(self, model: ScriptDBModel) -> None:
        self.setSortingEnabled(False)

        self.insertRow(self.rowCount())

        for index, value in enumerate(
                [
                    model.id,
                    model.description,
                    get_match_name(model.match_code, AppLang.code),
                    get_total_bet_name(model.bet_code, AppLang.code),
                    get_signal_type_name(model.signal_type_code, AppLang.code),
                    self.tr("Да") if model.is_active else self.tr("Нет")
                ]
        ):
            item = QTableWidgetItem(value)
            item.setToolTip(value)
            item.setData(Qt.ItemDataRole.DisplayRole, value)
            item.setData(Qt.ItemDataRole.UserRole, model)

            self.setItem(self.rowCount() - 1, index, item)

        self.setSortingEnabled(True)

        self.show_message.emit(self.tr("Модель [{}] добавлена").format(model.id))

    def update_item(self, model: ScriptDBModel) -> None:
        row_index = self.get_row_index(model)
        if row_index is not None:
            for column_index, value in enumerate(
                    [
                        model.id,
                        model.description,
                        get_match_name(model.match_code, AppLang.code),
                        get_total_bet_name(model.bet_code, AppLang.code),
                        get_signal_type_name(model.signal_type_code, AppLang.code),
                        self.tr("Да") if model.is_active else self.tr("Нет")
                    ]
            ):
                item = self.item(row_index, column_index)
                item.setToolTip(value)
                item.setData(Qt.ItemDataRole.DisplayRole, value)
                item.setData(Qt.ItemDataRole.UserRole, model)

            self.show_message.emit(self.tr("Модель [{}] обновлена").format(model.id))


class PromptTableWidget(BaseTableWidget):

    def __init__(self, *args, **kwargs) -> None:
        labels = [
            self.tr("Идентификатор"),
            self.tr("Номер"),
            self.tr("Тип игры"),
            self.tr("Тип ставки"),
            self.tr("Тип сигнала")
        ]

        super().__init__(labels, *args, **kwargs)

    def add_item(self, model: AIPromptDBModel) -> None:
        self.setSortingEnabled(False)

        self.insertRow(self.rowCount())

        for index, value in enumerate(
                [
                    model.id,
                    model.number,
                    get_match_name(model.match_code, AppLang.code),
                    get_total_bet_name(model.bet_code, AppLang.code),
                    get_signal_type_name(model.signal_type_code, AppLang.code)
                ]
        ):
            item = QTableWidgetItem(value)
            item.setToolTip(str(value))
            item.setData(Qt.ItemDataRole.DisplayRole, value)
            item.setData(Qt.ItemDataRole.UserRole, model)

            self.setItem(self.rowCount() - 1, index, item)

        self.setSortingEnabled(True)

        self.show_message.emit(self.tr("Модель [{}] добавлена").format(model.id))

    def update_item(self, model: AIPromptDBModel) -> None:
        row_index = self.get_row_index(model)
        if row_index is not None:
            for column_index, value in enumerate(
                    [
                        model.id,
                        model.number,
                        get_match_name(model.match_code, AppLang.code),
                        get_total_bet_name(model.bet_code, AppLang.code),
                        get_signal_type_name(model.signal_type_code, AppLang.code)
                    ]
            ):
                item = self.item(row_index, column_index)
                item.setToolTip(str(value))
                item.setData(Qt.ItemDataRole.DisplayRole, value)
                item.setData(Qt.ItemDataRole.UserRole, model)

            self.show_message.emit(self.tr("Модель [{}] обновлена").format(model.id))


class MatchFilterTableWidget(BaseTableWidget):

    def __init__(self, *args, **kwargs) -> None:
        labels = [
            self.tr("Идентификатор"),
            self.tr("Тип игры"),
            self.tr("Описание")
        ]

        super().__init__(labels, *args, **kwargs)

    def add_item(self, model: MatchFilterDBModel) -> None:
        self.setSortingEnabled(False)

        self.insertRow(self.rowCount())

        for index, value in enumerate(
                [
                    model.id,
                    get_match_name(model.match_code, AppLang.code),
                    model.description
                ]
        ):
            item = QTableWidgetItem(value)
            item.setToolTip(str(value))
            item.setData(Qt.ItemDataRole.DisplayRole, value)
            item.setData(Qt.ItemDataRole.UserRole, model)

            self.setItem(self.rowCount() - 1, index, item)

        self.setSortingEnabled(True)

        self.show_message.emit(self.tr("Модель [{}] добавлена").format(model.id))

    def update_item(self, model: MatchFilterDBModel) -> None:
        row_index = self.get_row_index(model)
        if row_index is not None:
            for column_index, value in enumerate(
                    [
                        model.id,
                        get_match_name(model.match_code, AppLang.code),
                        model.description
                    ]
            ):
                item = self.item(row_index, column_index)
                item.setToolTip(str(value))
                item.setData(Qt.ItemDataRole.DisplayRole, value)
                item.setData(Qt.ItemDataRole.UserRole, model)

            self.show_message.emit(self.tr("Модель [{}] обновлена").format(model.id))


class TableWidget(BaseTableWidget):

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(get_table_headers(AppLang.code), *args, **kwargs)

        self.setItemDelegateForColumn(len(self._labels) - 1, ResultDelegate(self))

    def add_item(self, row: Row) -> None:
        self.setSortingEnabled(False)

        self.insertRow(self.rowCount())

        for index, value in enumerate(
                [
                    row.position,
                    row.team_name,
                    row.total_matches,
                    row.win_matches,
                    row.draw_matches,
                    row.loss_matches,
                    row.goals_scored,
                    row.goals_conceded,
                    row.points,
                    [form.result_code for form in row.team_form]
                ]
        ):
            if index != len(self._labels) - 1:
                item = QTableWidgetItem(value)
                item.setToolTip(str(value))
            else:
                item = QTableWidgetItem()

            item.setData(Qt.ItemDataRole.DisplayRole, value)
            item.setData(Qt.ItemDataRole.UserRole, value)

            self.setItem(self.rowCount() - 1, index, item)

        self.setSortingEnabled(True)

        header_height = self.horizontalHeader().height()
        rows_height = sum(self.rowHeight(index) for index in range(self.rowCount()))
        total_height = header_height + rows_height + 10

        self.setMinimumHeight(total_height)
        self.setMaximumHeight(total_height)


class H2HWidget(BaseTableWidget):

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(get_h2h_headers(AppLang.code), *args, **kwargs)

        self.setItemDelegateForColumn(len(self._labels) - 1, ResultDelegate(self))

    def add_item(self, report: MatchReport) -> None:
        self.setSortingEnabled(False)

        self.insertRow(self.rowCount())

        for index, value in enumerate(
                [
                    report.home_team_name,
                    report.away_team_name,
                    report.match_datetime.strftime("%d/%m/%Y"),
                    report.league_name,
                    report.home_team_score,
                    report.away_team_score,
                    [report.result_code]
                ]
        ):
            if index != len(self._labels) - 1:
                item = QTableWidgetItem(value)
                item.setToolTip(str(value))
            else:
                item = QTableWidgetItem()

            item.setData(Qt.ItemDataRole.DisplayRole, value)
            item.setData(Qt.ItemDataRole.UserRole, value)

            self.setItem(self.rowCount() - 1, index, item)

        self.setSortingEnabled(True)

        header_height = self.horizontalHeader().height()
        rows_height = sum(self.rowHeight(index) for index in range(self.rowCount()))
        total_height = header_height + rows_height + 10

        self.setMinimumHeight(total_height)
        self.setMaximumHeight(total_height)


class TeamWidget(BaseTableWidget):

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(get_team_headers(AppLang.code), *args, **kwargs)

    def add_item(self, player: Player) -> None:
        self.setSortingEnabled(False)

        self.insertRow(self.rowCount())

        for index, value in enumerate(
                [
                    player.name,
                    player.rating
                ]
        ):
            item = QTableWidgetItem(value)
            item.setToolTip(str(value))
            item.setData(Qt.ItemDataRole.DisplayRole, value)
            item.setData(Qt.ItemDataRole.UserRole, value)

            self.setItem(self.rowCount() - 1, index, item)

        self.setSortingEnabled(True)

        header_height = self.horizontalHeader().height()
        rows_height = sum(self.rowHeight(index) for index in range(self.rowCount()))
        total_height = header_height + rows_height + 10

        self.setMinimumHeight(total_height)
        self.setMaximumHeight(total_height)


class StatisticWidget(BaseTableWidget):

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(get_statistic_headers(AppLang.code), *args, **kwargs)

    def add_item(self, statistic: Statistic) -> None:
        self.setSortingEnabled(False)

        self.insertRow(self.rowCount())

        for index, value in enumerate(
                [
                    get_statistic_name(statistic.statistic_code, AppLang.code),
                    statistic.home_team_value,
                    statistic.away_team_value
                ]
        ):
            item = QTableWidgetItem(value)
            item.setToolTip(str(value))
            item.setData(Qt.ItemDataRole.DisplayRole, value)
            item.setData(Qt.ItemDataRole.UserRole, value)

            self.setItem(self.rowCount() - 1, index, item)

            if index in (1, 2):
                if index == 1:
                    if statistic.home_team_value < statistic.away_team_value:
                        item.setBackground(RED)
                    elif statistic.home_team_value > statistic.away_team_value:
                        item.setBackground(GREEN)
                    else:
                        item.setBackground(GREY)

                elif index == 2:
                    if statistic.away_team_value < statistic.home_team_value:
                        item.setBackground(RED)
                    elif statistic.away_team_value > statistic.home_team_value:
                        item.setBackground(GREEN)
                    else:
                        item.setBackground(GREY)

                item.setForeground(Qt.GlobalColor.black)

        self.setSortingEnabled(True)

        header_height = self.horizontalHeader().height()
        rows_height = sum(self.rowHeight(index) for index in range(self.rowCount()))
        total_height = header_height + rows_height + 10

        self.setMinimumHeight(total_height)
        self.setMaximumHeight(total_height)


class ScoreStatisticWidget(BaseTableWidget):

    def __init__(self, *args, **kwargs) -> None:
        super().__init__([self.tr("Время"), self.tr("Хозяева"), self.tr("Гости")], *args, **kwargs)

    def add_item(self, statistic: ScoreStatistic) -> None:
        self.setSortingEnabled(False)

        self.insertRow(self.rowCount())

        for index, value in enumerate(
                [
                    str(statistic.score_time),
                    statistic.home_team_score,
                    statistic.away_team_score
                ]
        ):
            item = QTableWidgetItem(value)
            item.setToolTip(str(value))
            item.setData(Qt.ItemDataRole.DisplayRole, value)
            item.setData(Qt.ItemDataRole.UserRole, value)

            self.setItem(self.rowCount() - 1, index, item)

        self.setSortingEnabled(True)

        header_height = self.horizontalHeader().height()
        rows_height = sum(self.rowHeight(index) for index in range(self.rowCount()))
        total_height = header_height + rows_height + 10

        self.setMinimumHeight(total_height)
        self.setMaximumHeight(total_height)
