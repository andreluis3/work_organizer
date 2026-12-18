"""
Card "Foco": floresta (uma árvore por dia), barras de minutos e de sessões,
trocadas por abas. Tudo desenhado com QPainter.

Widgets burros: recebem os DTOs do ViewModel (tamanhos já como razão 0 a 1 e
textos de dica prontos). Ao passar o mouse sobre uma árvore ou barra aparece
uma dica pequena; na entrada, árvores e barras crescem em cascata.
"""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from frontend.pyqt_ui.viewmodels.dashboard_viewmodel import (
    BarViewData,
    FocusViewData,
    TreeViewData,
)
from frontend.pyqt_ui.widgets.dashboard.dashboard_anim import Reveal, staggered
from frontend.pyqt_ui.widgets.dashboard.dashboard_common import PALETTE

TAB_NAMES = ("Floresta", "Minutos", "Sessões")
CANVAS_MIN_HEIGHT = 190
TRUNK = QColor("#4A3B2E")
SPROUT = QColor("#3F4B45")
GREEN = QColor("#22C55E")
BAR_IDLE = QColor("#2F3A4F")


class _HoverCanvas(QWidget):
    """Base: animação de entrada, slots clicáveis e dica ao passar o mouse."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumHeight(CANVAS_MIN_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._progress = 1.0
        self._hover = -1
        self._tips: list[str] = []
        self._reveal = Reveal(self, self._set_progress, 1100)

    def _set_progress(self, value: float) -> None:
        self._progress = value
        self.update()

    def play(self) -> None:
        self._reveal.play()

    def hovered_index(self) -> int:
        return self._hover

    def _slot_index(self, x: float) -> int:
        count = len(self._tips)
        if not count or self.width() <= 0:
            return -1
        index = int(x // (self.width() / count))
        return index if 0 <= index < count else -1

    def mouseMoveEvent(self, event) -> None:
        index = self._slot_index(event.position().x())
        if index != self._hover:
            self._hover = index
            self.update()
        if index >= 0:
            QToolTip.showText(event.globalPosition().toPoint(), self._tips[index], self)
        else:
            QToolTip.hideText()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = -1
        QToolTip.hideText()
        self.update()
        super().leaveEvent(event)

    def _paint_empty(self, painter: QPainter, text: str) -> None:
        painter.setPen(PALETTE["text_faint"])
        painter.drawText(self.rect().adjusted(16, 0, -16, 0),
                         Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, text)


class ForestCanvas(_HoverCanvas):
    """Uma árvore por dia: quanto mais foco, maior ela cresce."""

    TOP_PAD = 8.0
    BOTTOM_PAD = 6.0

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._trees: tuple[TreeViewData, ...] = ()
        self._empty_text = ""
        self._has_focus = False

    def set_data(self, trees: tuple[TreeViewData, ...], empty_text: str, has_focus: bool) -> None:
        self._trees = trees
        self._tips = [tree.tip for tree in trees]
        self._empty_text = empty_text
        self._has_focus = has_focus
        self._hover = -1
        self.update()

    def tree_height(self, index: int) -> float:
        """Altura final da árvore (sem animação), em pixels. Usada na pintura e nos testes."""
        tree = self._trees[index]
        available = self.height() - self.TOP_PAD - self.BOTTOM_PAD
        if not tree.has_focus:
            return 16.0
        return available * (0.22 + 0.78 * tree.ratio)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        ground = self.height() - self.BOTTOM_PAD
        painter.setPen(QPen(PALETTE["grid"], 1.0))
        painter.drawLine(QPointF(0, ground), QPointF(self.width(), ground))

        if not self._has_focus:
            self._paint_empty(painter, self._empty_text)
            painter.end()
            return

        count = len(self._trees)
        slot = self.width() / max(1, count)
        for index, tree in enumerate(self._trees):
            grow = staggered(self._progress, index, count, 0.05)
            if grow <= 0:
                continue
            height = self.tree_height(index) * grow * (1.08 if index == self._hover else 1.0)
            self._paint_tree(painter, (index + 0.5) * slot, ground, height, tree, slot)
        painter.end()

    def _paint_tree(self, painter: QPainter, cx: float, ground: float, height: float,
                    tree: TreeViewData, slot: float) -> None:
        # O desenho tem 28 x 56 unidades. A altura segue o foco; a largura é
        # limitada pelo espaço do dia, então árvores altas ficam mais finas.
        ky = max(height / 56.0, 0.01)
        kx = max(min(ky, slot * 0.95 / 28.0), 0.01)
        origin_y = ground - 12 * ky

        def at(x: float, y: float) -> QPointF:
            return QPointF(cx + x * kx, origin_y + y * ky)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(TRUNK if tree.has_focus else SPROUT))
        painter.drawRect(QRectF(at(-2, 0), at(2, 12)))
        color = QColor(GREEN if tree.has_focus else SPROUT)
        color.setAlpha(int(110 + 145 * tree.ratio) if tree.has_focus else 120)
        for apex, half, base in ((-30, 13, 0), (-42, 9, -18)):
            crown = QPainterPath()
            crown.moveTo(at(0, apex))
            crown.lineTo(at(half, base))
            crown.lineTo(at(-half, base))
            crown.closeSubpath()
            painter.fillPath(crown, QBrush(color))


class BarsCanvas(_HoverCanvas):
    """Barras dos últimos 7 dias; a de hoje fica em ciano."""

    LABEL_HEIGHT = 22.0
    TOP_PAD = 10.0

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._bars: tuple[BarViewData, ...] = ()

    def set_data(self, bars: tuple[BarViewData, ...]) -> None:
        self._bars = bars
        self._tips = [bar.tip for bar in bars]
        self._hover = -1
        self.update()

    def bar_height(self, index: int) -> float:
        available = self.height() - self.LABEL_HEIGHT - self.TOP_PAD
        return max(3.0, available * self._bars[index].ratio)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        count = len(self._bars)
        base = self.height() - self.LABEL_HEIGHT
        painter.setPen(QPen(PALETTE["grid"], 1.0))
        painter.drawLine(QPointF(0, base), QPointF(self.width(), base))

        slot = self.width() / max(1, count)
        bar_width = min(36.0, slot * 0.5)
        font = QFont(self.font())
        font.setPixelSize(12)
        for index, bar in enumerate(self._bars):
            center = (index + 0.5) * slot
            height = self.bar_height(index) * staggered(self._progress, index, count, 0.07)
            color = QColor(PALETTE["cyan"] if bar.is_today else BAR_IDLE)
            if index == self._hover:
                color = color.lighter(125)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(color))
            painter.drawRoundedRect(QRectF(center - bar_width / 2, base - height, bar_width, height), 6, 6)
            font.setBold(bar.is_today or index == self._hover)
            painter.setFont(font)
            painter.setPen(PALETTE["text"] if bar.is_today or index == self._hover else PALETTE["text_muted"])
            painter.drawText(QRectF(center - slot / 2, base + 4, slot, 16),
                             Qt.AlignmentFlag.AlignCenter, bar.label)
        painter.end()


class DashboardFocusWidget(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dbCard")

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 16)
        root.setSpacing(8)

        top = QHBoxLayout()
        heading = QVBoxLayout()
        heading.setSpacing(2)
        title = QLabel("Foco")
        title.setObjectName("dbSectionTitle")
        self.summary_label = QLabel("")
        self.summary_label.setObjectName("dbHint")
        heading.addWidget(title)
        heading.addWidget(self.summary_label)
        top.addLayout(heading, 1)

        segment = QFrame()
        segment.setObjectName("dbSegment")
        segment_layout = QHBoxLayout(segment)
        segment_layout.setContentsMargins(3, 3, 3, 3)
        segment_layout.setSpacing(2)
        self.tab_group = QButtonGroup(self)
        self.tab_group.setExclusive(True)
        self.tab_buttons: list[QPushButton] = []
        for index, name in enumerate(TAB_NAMES):
            button = QPushButton(name)
            button.setObjectName("dbTab")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.tab_group.addButton(button, index)
            segment_layout.addWidget(button)
            self.tab_buttons.append(button)
        self.tab_buttons[0].setChecked(True)
        top.addWidget(segment, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(top)

        self.forest = ForestCanvas()
        self.minutes = BarsCanvas()
        self.sessions = BarsCanvas()
        self.stack = QStackedWidget()
        for canvas in (self.forest, self.minutes, self.sessions):
            self.stack.addWidget(canvas)
        root.addWidget(self.stack, 1)

        self.caption_label = QLabel("")
        self.caption_label.setObjectName("dbHint")
        root.addWidget(self.caption_label)

        self.tab_group.idClicked.connect(self._select_tab)

    def current_canvas(self) -> _HoverCanvas:
        return self.stack.currentWidget()

    def _select_tab(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.current_canvas().play()

    def update_data(self, data: FocusViewData) -> None:
        self.summary_label.setText(data.summary)
        self.caption_label.setText(data.caption)
        self.forest.set_data(data.trees, data.empty_text, data.has_focus)
        self.minutes.set_data(data.minutes_bars)
        self.sessions.set_data(data.sessions_bars)

    def play(self) -> None:
        self.current_canvas().play()