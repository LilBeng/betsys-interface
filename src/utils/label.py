from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QResizeEvent, QFontMetrics
from PySide6.QtWidgets import QLabel, QWidget, QSizePolicy


class Label(QLabel):
    def __init__(self, text: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._full_text = text
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setWordWrap(False)

        self.setText(text)

        self.setToolTip(text)

    def setText(self, text: str) -> None:
        self._full_text = text
        self._update_elision()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._update_elision()

    def _update_elision(self) -> None:
        if not self._full_text or self.width() <= 0:
            return None

        metrics = QFontMetrics(self.font())
        elided = metrics.elidedText(self._full_text, Qt.TextElideMode.ElideRight, self.width())
        super().setText(elided)
