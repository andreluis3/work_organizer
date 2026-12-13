from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from backend.database.pomodoro_repository import (
    OBS_SESSAO_COMPLETA,
    OBS_SESSAO_PARCIAL,
)
from backend.services.pomodoro_service import (
    SUSPEND_GAP_SECONDS,
    FocusState,
    PomodoroService,
    SessionKind,
)
from tests.conftest import rows


@pytest.fixture
def service(repository, clock, wall) -> PomodoroService:
    return PomodoroService(repository=repository, clock=clock, now=wall)


def run(service, clock, wall, seconds: int, step: float = 0.25) -> None:
    """Deixa `seconds` passar, tickando a cada `step` (como o QTimer da UI)."""
    elapsed = 0.0
    while elapsed < seconds - 1e-9:
        clock.advance(step)
        wall.advance(step)
        elapsed += step
        service.tick()


# ---------------------------------------------------------------- contagem

def test_contagem_segue_o_prazo_e_nao_o_numero_de_ticks(service, clock, wall):
    service.start(25)
    assert service.remaining_seconds == 1500

    # um único tick atrasado (3 s de uma vez) ainda reflete o tempo real
    clock.advance(3.0)
    service.tick()
    assert service.remaining_seconds == 1497

    # ticks extras sem tempo passando não mudam nada
    service.tick()
    service.tick()
    assert service.remaining_seconds == 1497


def test_pausa_congela_e_retomada_continua_de_onde_parou(service, clock, wall):
    service.start(10)
    run(service, clock, wall, 120)
    service.pause()
    restante = service.remaining_seconds
    assert restante == 480

    clock.advance(3600)  # uma hora parado não pode custar nada
    service.tick()
    assert service.remaining_seconds == restante
    assert service.state is FocusState.PAUSED

    service.resume()
    run(service, clock, wall, 60)
    assert service.remaining_seconds == 420


def test_pause_resume_rapidos_nao_perdem_segundos(service, clock, wall):
    service.start(1)
    run(service, clock, wall, 10)
    for _ in range(5):
        service.pause()
        service.resume()
    run(service, clock, wall, 10)
    assert service.remaining_seconds == 40


# ---------------------------------------------------------------- conclusão

def test_conclusao_de_foco_grava_o_tempo_total_como_completa(service, clock, wall, db_path):
    service.start(2)
    completed = False
    for _ in range(2 * 60 * 4 + 8):
        clock.advance(0.25); wall.advance(0.25)
        if service.tick():
            completed = True
            break
    assert completed
    assert service.state is FocusState.STOPPED
    assert rows(db_path) == [(2, OBS_SESSAO_COMPLETA)]
    assert service.last_finished.completed is True
    assert service.last_finished.credited_minutes == 2
    assert service.metrics.completed_sessions == 1
    assert service.metrics.total_minutes == 2


def test_pausa_concluida_nao_grava_nada(service, clock, wall, db_path):
    service.start(1, counts_as_focus=False)
    assert service.session_kind is SessionKind.BREAK
    for _ in range(80 * 4):
        clock.advance(0.25); wall.advance(0.25)
        if service.tick():
            break
    assert service.state is FocusState.STOPPED
    assert rows(db_path) == []
    assert service.last_finished.kind is SessionKind.BREAK
    assert service.last_finished.credited_minutes == 0
    assert service.metrics.total_minutes == 0
    assert service.metrics.completed_sessions == 0


def test_tempo_pausado_nao_entra_nos_minutos_gravados(service, clock, wall, db_path):
    service.start(25)
    run(service, clock, wall, 5 * 60)
    service.pause()
    clock.advance(10 * 60); wall.advance(10 * 60)       # 10 min parado
    service.resume()
    run(service, clock, wall, 2 * 60)
    credited = service.finish_early()
    assert credited == 7                                   # 5 + 2, nunca 17
    assert rows(db_path) == [(7, OBS_SESSAO_PARCIAL)]


# ---------------------------------------------------------------- Finalizar

def test_finalizar_grava_parcial_e_encerra(service, clock, wall, db_path):
    service.start(25)
    run(service, clock, wall, 10 * 60 + 30)
    assert service.finish_early() == 10                    # 10 min cheios, 30 s descartados
    assert service.state is FocusState.STOPPED
    assert rows(db_path) == [(10, OBS_SESSAO_PARCIAL)]
    # parcial soma minutos, mas NÃO conta como sessão concluída
    assert service.metrics.total_minutes == 10
    assert service.metrics.completed_sessions == 0
    assert service.last_finished.completed is False


def test_finalizar_abaixo_de_um_minuto_nao_grava(service, clock, wall, db_path):
    service.start(25)
    run(service, clock, wall, 59)
    assert service.finish_early() == 0
    assert rows(db_path) == []
    assert service.state is FocusState.STOPPED


def test_finalizar_em_pausa_de_descanso_nao_faz_nada(service, clock, wall, db_path):
    service.start(5, counts_as_focus=False)
    run(service, clock, wall, 120)
    assert service.get_view_state().can_finish is False
    assert service.finish_early() == 0
    assert service.state is FocusState.RUNNING             # intacta
    assert rows(db_path) == []


def test_finalizar_parado_nao_faz_nada(service, db_path):
    assert service.finish_early() == 0
    assert rows(db_path) == []


# ---------------------------------------------------------------- Reset

def test_reset_cancela_sem_gravar_e_mantem_a_duracao_escolhida(service, clock, wall, db_path):
    service.start(40)
    run(service, clock, wall, 15 * 60)
    service.reset()
    assert service.state is FocusState.STOPPED
    assert rows(db_path) == []
    assert service.session_minutes == 40
    assert service.remaining_seconds == 40 * 60
    assert service.last_finished is None


def test_preview_so_muda_o_relogio_parado(service, clock, wall):
    service.preview_minutes(50)
    assert service.remaining_seconds == 3000
    service.start(50)
    service.preview_minutes(10)
    assert service.session_minutes == 50 and service.total_seconds == 3000


# ---------------------------------------------------------------- suspensão

def test_lacuna_longa_pausa_sem_contar_nem_concluir(service, clock, wall, db_path):
    service.start(25)
    run(service, clock, wall, 60)
    assert service.remaining_seconds == 1440

    clock.advance(8 * 3600)                                # notebook dormiu 8 h
    wall.advance(8 * 3600)
    assert service.tick() is False                         # não conclui sozinha
    assert service.state is FocusState.PAUSED
    assert service.suspended is True
    assert service.remaining_seconds == 1440               # tempo congelado não conta
    assert rows(db_path) == []

    service.resume()
    assert service.suspended is False
    run(service, clock, wall, 30)
    assert service.remaining_seconds == 1410


def test_lacuna_logo_abaixo_do_limite_nao_pausa(service, clock, wall):
    service.start(25)
    clock.advance(SUSPEND_GAP_SECONDS - 0.5)
    service.tick()
    assert service.state is FocusState.RUNNING


def test_registrar_falha_do_banco_nao_derruba_a_sessao(clock, wall):
    class RepoQuebrado:
        def obter_totais(self): return (0, 0)
        def contar_sessoes_do_mes(self, ref): return 0
        def obter_resumo_do_dia(self, ref): return (0, 0)
        def minutos_por_dia(self, a, b): return {}
        def registrar_sessao(self, **kw): raise RuntimeError("disco cheio")

    service = PomodoroService(repository=RepoQuebrado(), clock=clock, now=wall)
    service.start(1)
    completed = False
    for _ in range(62 * 4):
        clock.advance(0.25); wall.advance(0.25)
        if service.tick():
            completed = True
            break
    assert completed
    assert service.last_finished.credited_minutes == 0
    assert service.state is FocusState.STOPPED


# ---------------------------------------------------------------- métricas / árvore

def test_resumo_do_dia_e_serie_de_7_dias(service, repository, db_path):
    hoje = date.today()
    ontem = hoje - timedelta(days=1)
    velho = hoje - timedelta(days=30)

    def grava(dia: date, minutos: int, obs: str | None):
        inicio = datetime.combine(dia, datetime.min.time()).replace(hour=10)
        repository.registrar_sessao(1, inicio, inicio + timedelta(minutes=minutos), minutos, obs)

    grava(hoje, 25, OBS_SESSAO_COMPLETA)
    grava(hoje, 25, None)                      # linha antiga, sem marcador: conta como concluída
    grava(hoje, 10, OBS_SESSAO_PARCIAL)
    grava(ontem, 30, OBS_SESSAO_COMPLETA)
    grava(velho, 99, OBS_SESSAO_COMPLETA)

    service.refresh_metrics()
    m = service.metrics
    assert (m.today_sessions, m.today_minutes) == (2, 60)     # parcial: minutos sim, sessão não
    assert len(m.week_minutes) == 7
    assert m.week_minutes[-1] == 60 and m.week_minutes[-2] == 30
    assert sum(m.week_minutes) == 90                           # o de 30 dias atrás fica fora
    assert m.completed_sessions == 4                           # 2 hoje + ontem + antigo
    assert m.total_minutes == 25 + 25 + 10 + 30 + 99


@pytest.mark.parametrize(
    "minutos, estagio, nome, faltam",
    [
        (0, 0, "Muda", 300),
        (299, 0, "Muda", 1),
        (300, 1, "Planta jovem", 900),
        (1199, 1, "Planta jovem", 1),
        (1200, 2, "Árvore madura", None),
        (99999, 2, "Árvore madura", None),
    ],
)
def test_estagios_da_arvore_por_minutos_acumulados(service, minutos, estagio, nome, faltam):
    service.metrics.total_minutes = minutos
    state = service.get_view_state()
    assert state.tree_stage == estagio
    assert state.tree_stage_name == nome
    assert state.minutes_to_next_tree_stage == faltam


def test_progresso_dentro_do_estagio(service):
    service.metrics.total_minutes = 150
    assert service.get_view_state().tree_stage_progress == pytest.approx(0.5)
    service.metrics.total_minutes = 5000
    assert service.get_view_state().tree_stage_progress == 1.0