from __future__ import annotations

from frontend.pyqt_ui.viewmodels.pomodoro_manager import (
    PomodoroConfig,
    PomodoroManager,
    PomodoroPhase,
)


def percorrer_conjunto(manager: PomodoroManager) -> list[tuple[PomodoroPhase, int]]:
    """Avança até o fim do conjunto, devolvendo (fase, ciclo) de cada sessão."""
    vistas = [(manager.get_snapshot().phase, manager.get_snapshot().current_cycle)]
    for _ in range(100):
        if manager.advance():
            return vistas
        snap = manager.get_snapshot()
        vistas.append((snap.phase, snap.current_cycle))
    raise AssertionError("o conjunto nunca terminou")


def test_sequencia_padrao_de_quatro_ciclos():
    m = PomodoroManager(); m.enable()
    assert percorrer_conjunto(m) == [
        (PomodoroPhase.FOCUS, 1), (PomodoroPhase.SHORT_BREAK, 1),
        (PomodoroPhase.FOCUS, 2), (PomodoroPhase.SHORT_BREAK, 2),
        (PomodoroPhase.FOCUS, 3), (PomodoroPhase.SHORT_BREAK, 3),
        (PomodoroPhase.FOCUS, 4), (PomodoroPhase.LONG_BREAK, 4),
    ]
    snap = m.get_snapshot()                       # ao concluir, volta ao começo
    assert snap.phase is PomodoroPhase.FOCUS and snap.current_cycle == 1


def test_ultimo_foco_vai_direto_para_a_pausa_longa():
    m = PomodoroManager(PomodoroConfig(cycles_until_long_break=1)); m.enable()
    assert percorrer_conjunto(m) == [(PomodoroPhase.FOCUS, 1), (PomodoroPhase.LONG_BREAK, 1)]


def test_minutos_por_fase_e_rotulos():
    m = PomodoroManager(); m.enable()
    m.update_config(30, 6, 20, 3)
    s = m.get_snapshot()
    assert s.session_minutes_for_phase == 30 and s.phase_label == "Foco · Ciclo 1/3"
    m.advance()
    s = m.get_snapshot()
    assert s.session_minutes_for_phase == 6 and s.phase_label == "Pausa curta · Ciclo 1/3"
    for _ in range(4):
        m.advance()
    s = m.get_snapshot()
    assert s.phase is PomodoroPhase.LONG_BREAK
    assert s.session_minutes_for_phase == 20 and s.phase_label == "Pausa longa"


def test_desativado_nao_avanca_e_nao_tem_rotulo():
    m = PomodoroManager()
    assert m.advance() is False
    assert m.get_snapshot().phase_label == ""


def test_config_invalida_mantem_o_valor_anterior():
    m = PomodoroManager()
    m.update_config(0, -3, 10, 0)
    c = m.get_snapshot().config
    assert (c.focus_minutes, c.short_break_minutes, c.long_break_minutes, c.cycles_until_long_break) == (25, 5, 10, 4)


def test_reset_e_disable_voltam_ao_foco_1():
    m = PomodoroManager(); m.enable()
    m.advance(); m.advance()
    m.reset()
    s = m.get_snapshot()
    assert s.enabled and s.phase is PomodoroPhase.FOCUS and s.current_cycle == 1
    m.advance(); m.disable()
    s = m.get_snapshot()
    assert not s.enabled and s.phase is PomodoroPhase.FOCUS and s.current_cycle == 1