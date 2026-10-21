# frontend/pyqt_ui/widgets/dashboard/dashboard_common.py
"""
Blocos compartilhados dos widgets do Dashboard.

- PALETTE: tokens de cor usados pelos gráficos desenhados em QPainter. São os
  mesmos valores do dashboard_modern.qss. Se for mudar o tema, mude nos dois.
- ElidedLabel: QLabel de uma linha que corta com "…" em vez de estourar o card.
- MetricCard: card compacto (título pequeno, valor grande, subtítulo).
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFontMetrics
from PyQt6.QtWidgets import QFrame, QLabel, QLayout, QSizePolicy, QVBoxLayout, QWidget

PALETTE = {
    "cyan": QColor("#00F5FF"),
    "violet": QColor("#8B5CF6"),
    "orange": QColor("#FB923C"),
    "green": QColor("#22C55E"),
    "text": QColor("#E6ECF5"),
    "text_muted": QColor("#9AA6B8"),
    "text_faint": QColor("#6B778A"),
    "grid": QColor("#222731"),
    "baseline": QColor("#2D3340"),
    "bar_empty": QColor("#262B36"),
    "surface": QColor("#15181E"),
}


def refresh_style(widget: QWidget) -> None:
    """Reaplica o QSS depois de mudar uma propriedade dinâmica."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def clear_layout(layout: QLayout) -> None:
    """Remove (e destrói) tudo que está dentro de um layout."""
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


class ElidedLabel(QLabel):
    """Rótulo de uma linha que corta o texto com "…" conforme a largura."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full_text = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.set_full_text(text)

    def set_full_text(self, text: str) -> None:
        self._full_text = text or ""
        self.setToolTip(self._full_text)
        self._apply_elide()

    def full_text(self) -> str:
        return self._full_text

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_elide()

    def _apply_elide(self) -> None:
        metrics = QFontMetrics(self.font())
        width = self.width()
        if width <= 0:
            QLabel.setText(self, self._full_text)
            return
        QLabel.setText(
            self,
            metrics.elidedText(self._full_text, Qt.TextElideMode.ElideRight, width),
        )


class MetricCard(QFrame):
    """Card compacto: TÍTULO pequeno, valor grande, subtítulo discreto."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dbMetricCard")
        self.setMinimumHeight(104)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(5)

        self.title_label = QLabel(title.upper())
        self.title_label.setObjectName("dbMetricTitle")
        layout.addWidget(self.title_label)

        self.value_label = ElidedLabel("--")
        self.value_label.setObjectName("dbMetricValue")
        layout.addWidget(self.value_label)

        self.subtitle_label = ElidedLabel("")
        self.subtitle_label.setObjectName("dbMetricSubtitle")
        layout.addWidget(self.subtitle_label)

        layout.addStretch(1)

    def set_value(self, text: str) -> None:
        self.value_label.set_full_text(text)

    def set_subtitle(self, text: str) -> None:
        self.subtitle_label.set_full_text(text)