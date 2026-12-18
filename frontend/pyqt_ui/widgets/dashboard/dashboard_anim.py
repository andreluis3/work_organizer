"""
Animações do Dashboard.

Tudo passa por aqui para existir um único interruptor: a variável de ambiente
WORK_ORGANIZER_REDUCE_MOTION=1 desliga todas as animações (acessibilidade e
testes). Sem animação, cada widget já nasce no estado final.
"""

from __future__ import annotations

import os
from collections.abc import Callable

from PyQt6.QtCore import (
    QEasingCurve,
    QObject,
    QPropertyAnimation,
    QSequentialAnimationGroup,
    QVariantAnimation,
)
from PyQt6.QtWidgets import QGraphicsOpacityEffect, QProgressBar, QWidget

ENV_REDUCE_MOTION = "WORK_ORGANIZER_REDUCE_MOTION"
BAR_RESOLUTION = 1000


def motion_enabled() -> bool:
    return os.environ.get(ENV_REDUCE_MOTION, "").strip().lower() not in ("1", "true", "yes")


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def staggered(progress: float, index: int, count: int, spread: float = 0.08) -> float:
    """Progresso (0 a 1) do item `index` quando o conjunto anima em cascata."""
    total = 1.0 + spread * count
    return ease_out_cubic(progress * total - index * spread)


class Reveal(QObject):
    """Progresso 0 -> 1 com easing; chama `on_step(valor)` a cada quadro."""

    def __init__(self, parent: QObject, on_step: Callable[[float], None],
                 duration_ms: int = 900) -> None:
        super().__init__(parent)
        self._on_step = on_step
        self._animation = QVariantAnimation(self)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setDuration(duration_ms)
        self._animation.setEasingCurve(QEasingCurve.Type.Linear)
        self._animation.valueChanged.connect(lambda value: self._on_step(float(value)))

    def play(self) -> None:
        self._animation.stop()
        if not motion_enabled():
            self._on_step(1.0)
            return
        self._on_step(0.0)
        self._animation.start()

    def finish(self) -> None:
        self._animation.stop()
        self._on_step(1.0)


def fade_in(widget: QWidget, delay_ms: int = 0, duration_ms: int = 560) -> None:
    """Aparece com fade, depois de `delay_ms`. O efeito sai no fim (sem custo)."""
    if not motion_enabled():
        return
    previous = getattr(widget, "_fade_group", None)
    if previous is not None:
        previous.stop()
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)

    fade = QPropertyAnimation(effect, b"opacity")
    fade.setStartValue(0.0)
    fade.setEndValue(1.0)
    fade.setDuration(duration_ms)
    fade.setEasingCurve(QEasingCurve.Type.OutCubic)

    group = QSequentialAnimationGroup(widget)
    group.addPause(max(0, delay_ms))
    group.addAnimation(fade)
    group.finished.connect(lambda: widget.setGraphicsEffect(None))
    widget._fade_group = group
    group.start()


class AnimatedBar(QProgressBar):
    """Barra de progresso (0 a 1) que enche com easing quando `play()` é chamado."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dbBar")
        self.setRange(0, BAR_RESOLUTION)
        self.setTextVisible(False)
        self.setFixedHeight(8)
        self._target = 0
        self._group: QSequentialAnimationGroup | None = None

    def set_progress(self, ratio: float) -> None:
        """Define o valor final e mostra já (sem animar)."""
        self._target = int(round(max(0.0, min(1.0, ratio)) * BAR_RESOLUTION))
        self._stop()
        self.setValue(self._target)

    def play(self, delay_ms: int = 0, duration_ms: int = 1000) -> None:
        self._stop()
        if not motion_enabled():
            self.setValue(self._target)
            return
        self.setValue(0)
        fill = QPropertyAnimation(self, b"value")
        fill.setStartValue(0)
        fill.setEndValue(self._target)
        fill.setDuration(duration_ms)
        fill.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._group = QSequentialAnimationGroup(self)
        self._group.addPause(max(0, delay_ms))
        self._group.addAnimation(fill)
        self._group.start()

    def _stop(self) -> None:
        if self._group is not None:
            self._group.stop()
            self._group = None