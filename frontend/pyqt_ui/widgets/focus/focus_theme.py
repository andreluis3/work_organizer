from __future__ import annotations

from PyQt6.QtGui import QColor

# Paleta de acentos da tela Focus. As superfícies são translúcidas (branco com
# pouca opacidade) para que o fundo atual do Work Organizer continue aparecendo.
# Os mesmos valores aparecem em styles/focus.qss — mantenha os dois em sincronia.
TEXT = QColor("#E5EAF2")
TEXT_MUTED = QColor("#8B95A7")
BLUE = QColor("#5B8DEF")      # interação / controles
CYAN = QColor("#39C6B4")      # progresso / foco ativo
AMBER = QColor("#E8B14F")     # pausado
DANGER = QColor("#E5736B")    # descartar

FLAP_TOP = QColor("#222833")
FLAP_BOTTOM = QColor("#171C25")
FLAP_EDGE = QColor(255, 255, 255, 18)
FLAP_LINE = QColor("#07090d")


def with_alpha(color: QColor, alpha: float) -> QColor:
    result = QColor(color)
    result.setAlphaF(max(0.0, min(1.0, alpha)))
    return result


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def lerp_color(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(
        round(lerp(a.red(), b.red(), t)),
        round(lerp(a.green(), b.green(), t)),
        round(lerp(a.blue(), b.blue(), t)),
        round(lerp(a.alpha(), b.alpha(), t)),
    )


def format_minutes(minutes: int) -> str:
    """'45 min' abaixo de 1 h, '2h 05m' a partir dela (mesmo formato do legado)."""
    minutes = max(0, int(minutes))
    hours, rest = divmod(minutes, 60)
    return f"{hours}h {rest:02d}m" if hours else f"{minutes} min"