from __future__ import annotations

import math
import random
from dataclasses import dataclass

from PyQt6.QtCore import QEasingCurve, QPointF, Qt, QVariantAnimation
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QWidget

from frontend.pyqt_ui.widgets.focus import focus_theme as theme

BURST_DURATION_MS = 1100
PARTICLE_COUNT = 26


@dataclass(frozen=True)
class _Particle:
    angle: float      # radianos
    speed: float      # px por "unidade de tempo" (distância total percorrida)
    size: float
    color: QColor
    delay: float      # 0..0.25 do tempo total


class ParticleBurstOverlay(QWidget):
    """Camada transparente que solta partículas discretas (fim de sessão).

    Não captura mouse, não usa timers próprios além da animação do Qt e se
    esconde sozinha quando termina.
    """

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.hide()
        self._origin = QPointF()
        self._particles: list[_Particle] = []
        self._t = 0.0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(BURST_DURATION_MS)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setEasingCurve(QEasingCurve.Type.OutQuad)
        self._animation.valueChanged.connect(self._on_value)
        self._animation.finished.connect(self.hide)

    def burst(self, origin: QPointF) -> None:
        self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self._origin = origin
        rng = random.Random()
        palette = (theme.CYAN, theme.BLUE, QColor("#EAF6FF"))
        self._particles = [
            _Particle(
                angle=rng.uniform(0, math.tau),
                speed=rng.uniform(70, 190),
                size=rng.uniform(2.0, 4.2),
                color=rng.choice(palette),
                delay=rng.uniform(0.0, 0.2),
            )
            for _ in range(PARTICLE_COUNT)
        ]
        self._t = 0.0
        self.show()
        self._animation.stop()
        self._animation.start()

    def _on_value(self, value) -> None:
        self._t = float(value)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        for particle in self._particles:
            local = (self._t - particle.delay) / (1.0 - particle.delay)
            if local <= 0.0:
                continue
            local = min(1.0, local)
            distance = particle.speed * local
            x = self._origin.x() + math.cos(particle.angle) * distance
            y = self._origin.y() + math.sin(particle.angle) * distance + 26.0 * local * local  # leve gravidade
            alpha = (1.0 - local) ** 1.4
            color = theme.with_alpha(particle.color, alpha * 0.9)
            painter.setBrush(color)
            radius = particle.size * (1.0 - 0.4 * local)
            painter.drawEllipse(QPointF(x, y), radius, radius)