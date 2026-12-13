from typing import Optional

from PySide6.QtCore import QRect, QSize, Qt, QPoint
from PySide6.QtWidgets import QLayout, QWidget, QLayoutItem, QLabel


class FlowLayout(QLayout):
    def __init__(self, parent: Optional[QWidget] = None, *args, **kwargs) -> None:
        super().__init__(parent, *args, **kwargs)
        self.items: list[QLayoutItem] = []

        self._max_widgets_in_row = 3

        self._query = str()

    def set_max_widgets_in_row(self, value: int) -> None:
        self._max_widgets_in_row = value
        self.invalidate()
        self.activate()

    def text_changed(self, query: str) -> None:
        self._query = query.lower().strip()

        for index in range(self.count()):
            item = self.itemAt(index)
            if item is None:
                continue

            widget = item.widget()
            if widget is None:
                continue

            labels = widget.findChildren(QLabel)
            match = any(self._query in lbl.text().lower() for lbl in labels) if self._query else True

            widget.setVisible(match)

        self.sort_items()

    def addItem(self, item: QLayoutItem) -> None:
        self.items.append(item)

        if self._query:
            self.text_changed(self._query)
        else:
            self.sort_items()

    def count(self) -> int:
        return len(self.items)

    def itemAt(self, index: int) -> Optional[QLayoutItem]:
        return self.items[index] if 0 <= index < len(self.items) else None

    def takeAt(self, index: int) -> Optional[QLayoutItem]:
        return self.items.pop(index) if 0 <= index < len(self.items) else None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(Qt.Orientation.Horizontal)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        left, top, right, bottom = self.getContentsMargins()
        return self.do_layout(QRect(0, 0, width, 0), True) + top + bottom

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self.do_layout(rect, False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._visible_items():
            size = size.expandedTo(item.minimumSize())
        return size

    def sort_items(self, attr: str = "datetime", reverse: bool = False) -> None:
        def get_sort_datetime_key(item: QLayoutItem) -> int:
            widget = item.widget()
            if widget and hasattr(widget, attr):
                val = getattr(widget, attr)
                if val is not None and hasattr(val, "timestamp"):
                    return val.timestamp()
            return 0

        def get_sort_visible_key(item: QLayoutItem) -> int:
            widget = item.widget()
            if widget is not None and not widget.isHidden():
                return 1
            return 0

        self.items.sort(key=get_sort_datetime_key, reverse=reverse)
        self.items.sort(key=get_sort_visible_key, reverse=True)

        self.invalidate()

    def _visible_items(self) -> list[QLayoutItem]:
        return [it for it in self.items if it.widget() is not None and not it.widget().isHidden()]

    def do_layout(self, rect: QRect, is_test: bool) -> int:
        if not self.items:
            return 0

        visible_items = self._visible_items()
        if not visible_items:
            return 0

        left, top, right, bottom = self.getContentsMargins()
        available_rect = rect.adjusted(left, top, -right, -bottom)

        if available_rect.width() <= 0:
            return top + bottom

        spacing = self.spacing()

        max_per_row = 0
        for count in range(1, min(self._max_widgets_in_row, len(visible_items)) + 1):
            total_width = sum(it.sizeHint().width() for it in visible_items[:count])
            total_width += spacing * (count - 1)
            if total_width <= available_rect.width():
                max_per_row = count
            else:
                break

        if max_per_row == 0:
            max_per_row = 1

        lines = [
            visible_items[i:i + max_per_row]
            for i in range(0, len(visible_items), max_per_row)
        ]

        total_spacing = spacing * (max_per_row - 1)
        item_width = (available_rect.width() - total_spacing) // max_per_row

        y = available_rect.y()
        for line in lines:
            x = available_rect.x()
            line_height = 0

            for item in line:
                if not is_test:
                    item.setGeometry(
                        QRect(QPoint(x, y), QSize(item_width, item.sizeHint().height()))
                    )

                x += item_width + spacing
                line_height = max(line_height, item.sizeHint().height())

            y += line_height + spacing

        return y - spacing + bottom + top

    def clear(self) -> None:
        for item in self.items[:]:
            widget = item.widget()
            self.removeItem(item)
            if widget is not None:
                widget.deleteLater()

        self.items.clear()

        self.update()
        self.invalidate()
        self.activate()
