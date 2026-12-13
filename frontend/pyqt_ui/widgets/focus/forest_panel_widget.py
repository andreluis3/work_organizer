from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PyQt6.QtGui import QColor, QPainter, QPixmap, QRadialGradient
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from frontend.pyqt_ui.widgets.focus import focus_theme as theme

# frontend/pyqt_ui/widgets/focus/forest_panel_widget.py -> raiz do projeto
_ASSETS_DIR = Path(__file__).resolve().parents[4] / "assets"
_TREES_DIR = _ASSETS_DIR / "trees"

# estágio -> (arquivo normalizado, arquivo original de reserva)
_STAGE_FILES = (
    ("tree_stage_1.png", "png2.png"),
    ("tree_stage_2.png", "png3.png"),
    ("tree_stage_3.png", "png4.png"),
)

GROWTH_MS = 1100
PULSE_MS = 1400


def _load_stage_pixmaps() -> list[QPixmap]:
    pixmaps: list[QPixmap] = []
    for normalized, original in _STAGE_FILES:
        pixmap = QPixmap()
        for path in (_TREES_DIR / normalized, _ASSETS_DIR / original):
            if path.exists() and pixmap.load(str(path)):
                break
        pixmaps.append(pixmap)  # pode ficar vazio: o desenho simplesmente pula
    return pixmaps


class TreeStageWidget(QWidget):
    """Árvore principal: troca de estágio com transição gradual (fade + crescimento).

    Nunca amplia além do tamanho nativo das imagens (evita borrar).
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("treeStage")
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._pixmaps = _load_stage_pixmaps()
        self._stage = 0
        self._previous_stage = 0
        self._growth = 1.0
        self._pulse = 0.0

        self._growth_anim = QVariantAnimation(self)
        self._growth_anim.setDuration(GROWTH_MS)
        self._growth_anim.setStartValue(0.0)
        self._growth_anim.setEndValue(1.0)
        self._growth_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._growth_anim.valueChanged.connect(self._on_growth)

        self._pulse_anim = QVariantAnimation(self)
        self._pulse_anim.setDuration(PULSE_MS)
        self._pulse_anim.setKeyValueAt(0.0, 0.0)
        self._pulse_anim.setKeyValueAt(0.25, 1.0)
        self._pulse_anim.setKeyValueAt(1.0, 0.0)
        self._pulse_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._pulse_anim.valueChanged.connect(self._on_pulse)

    @property
    def stage(self) -> int:
        return self._stage

    def pixmap_for(self, stage: int) -> QPixmap:
        return self._pixmaps[max(0, min(stage, len(self._pixmaps) - 1))]

    def set_stage(self, stage: int, animate: bool = True) -> None:
        stage = max(0, min(stage, len(self._pixmaps) - 1))
        if stage == self._stage:
            return
        self._growth_anim.stop()
        if animate:
            self._previous_stage = self._stage
            self._stage = stage
            self._growth = 0.0
            self._growth_anim.start()
        else:
            self._previous_stage = self._stage = stage
            self._growth = 1.0
        self.update()

    def celebrate(self) -> None:
        """Pulso de brilho discreto (sessão de foco gravada)."""
        self._pulse_anim.stop()
        self._pulse_anim.start()

    def _on_growth(self, value) -> None:
        self._growth = float(value)
        self.update()

    def _on_pulse(self, value) -> None:
        self._pulse = float(value)
        self.update()

    def _target_rect(self, pixmap: QPixmap, scale: float = 1.0) -> QRectF:
        native_w = pixmap.width() / max(1.0, pixmap.devicePixelRatio())
        native_h = pixmap.height() / max(1.0, pixmap.devicePixelRatio())
        fit = min(1.0, (self.width() - 8) / native_w, (self.height() - 4) / native_h)
        w, h = native_w * fit * scale, native_h * fit * scale
        return QRectF((self.width() - w) / 2, self.height() - 2 - h, w, h)  # ancorada no chão

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        # brilho suave atrás da árvore (pulsa quando uma sessão é gravada)
        center = QPointF(self.width() / 2, self.height() * 0.58)
        radius = min(self.width(), self.height()) * (0.62 + 0.10 * self._pulse)
        glow = QRadialGradient(center, radius)
        glow.setColorAt(0.0, theme.with_alpha(theme.CYAN, 0.10 + 0.20 * self._pulse))
        glow.setColorAt(1.0, theme.with_alpha(theme.CYAN, 0.0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(center, radius, radius)

        current = self.pixmap_for(self._stage)
        if self._growth < 1.0 and self._previous_stage != self._stage:
            old = self.pixmap_for(self._previous_stage)
            painter.setOpacity(1.0 - self._growth)
            painter.drawPixmap(self._target_rect(old, 1.0 + 0.03 * self._growth), old, QRectF(old.rect()))
            painter.setOpacity(self._growth)
            painter.drawPixmap(self._target_rect(current, 0.90 + 0.10 * self._growth), current, QRectF(current.rect()))
            painter.setOpacity(1.0)
        elif not current.isNull():
            painter.drawPixmap(self._target_rect(current), current, QRectF(current.rect()))


class _StageChip(QFrame):
    """Miniatura de um estágio: concluído, atual ou bloqueado."""

    def __init__(self, pixmap: QPixmap, name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("stageChip")
        self.setFixedSize(42, 42)
        self.setToolTip(name)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        self._image = QLabel()
        self._image.setObjectName("stageChipImage")
        self._image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if not pixmap.isNull():
            self._image.setPixmap(
                pixmap.scaled(32, 32, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        layout.addWidget(self._image)
        self.set_state("locked")

    def set_state(self, state: str) -> None:
        if self.property("stageState") == state:
            return
        self.setProperty("stageState", state)
        self.style().unpolish(self)
        self.style().polish(self)
        # imagem esmaecida quando bloqueada (o QSS não consegue escurecer pixmap)
        from PyQt6.QtWidgets import QGraphicsOpacityEffect

        if state == "locked":
            effect = QGraphicsOpacityEffect(self._image)
            effect.setOpacity(0.28)
            self._image.setGraphicsEffect(effect)
        else:
            self._image.setGraphicsEffect(None)


class _ProgressBar(QWidget):
    """Barra fina de progresso do estágio, com transição suave."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(8)
        self._value = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(700)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_value)

    def set_value(self, value: float, animate: bool = True) -> None:
        value = max(0.0, min(1.0, value))
        self._anim.stop()
        if animate and abs(value - self._value) > 0.001:
            self._anim.setStartValue(self._value)
            self._anim.setEndValue(value)
            self._anim.start()
        else:
            self._value = value
            self.update()

    def _on_value(self, value) -> None:
        self._value = float(value)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 20))
        painter.drawRoundedRect(rect, 4, 4)
        if self._value > 0:
            painter.setBrush(theme.CYAN)
            painter.drawRoundedRect(QRectF(rect.left(), rect.top(), max(8.0, rect.width() * self._value), rect.height()), 4, 4)


class ForestPanelWidget(QFrame):
    """Ecossistema: árvore principal em destaque + progresso até o próximo marco.

    "Burro": recebe valores prontos em `update_data()`. O estágio vem do
    progresso ACUMULADO (minutos de foco), calculado fora daqui.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("forestPanel")
        self.setMinimumWidth(170)
        self._has_data = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        header = QLabel("ECOSSISTEMA")
        header.setObjectName("panelHeader")
        layout.addWidget(header)

        self._tree = TreeStageWidget()
        layout.addWidget(self._tree, stretch=1)

        self._stage_name = QLabel("Muda")
        self._stage_name.setObjectName("treeStageName")
        self._stage_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._stage_name)

        self._stage_caption = QLabel("")
        self._stage_caption.setObjectName("treeStageCaption")
        self._stage_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._stage_caption.setWordWrap(True)
        layout.addWidget(self._stage_caption)

        self._progress = _ProgressBar()
        layout.addWidget(self._progress)

        self._chips: list[_StageChip] = []
        chips_row = QHBoxLayout()
        chips_row.setContentsMargins(0, 4, 0, 0)
        chips_row.setSpacing(8)
        chips_row.addStretch(1)
        names = ("Muda", "Planta jovem", "Árvore madura")
        for index, name in enumerate(names):
            chip = _StageChip(self._tree.pixmap_for(index), name)
            self._chips.append(chip)
            chips_row.addWidget(chip)
        chips_row.addStretch(1)
        layout.addLayout(chips_row)

        self._milestone = QLabel("")
        self._milestone.setObjectName("milestoneCard")
        self._milestone.setWordWrap(True)
        layout.addWidget(self._milestone)

    def update_data(
        self,
        stage: int,
        stage_name: str,
        stage_progress: float,
        minutes_to_next: int | None,
        next_stage_name: str | None,
    ) -> None:
        animate = self._has_data
        self._tree.set_stage(stage, animate=animate)
        self._stage_name.setText(stage_name)
        self._stage_caption.setText(f"Estágio {stage + 1} de {len(self._chips)}")
        self._progress.set_value(stage_progress, animate=animate)

        for index, chip in enumerate(self._chips):
            chip.set_state("done" if index < stage else "current" if index == stage else "locked")

        if minutes_to_next is None:
            self._milestone.setText("Marco máximo alcançado.\nSua árvore está madura.")
        else:
            self._milestone.setText(
                f"Próximo marco: {next_stage_name}\nFaltam {theme.format_minutes(minutes_to_next)} de foco"
            )
        self._has_data = True

    def celebrate(self) -> None:
        self._tree.celebrate()