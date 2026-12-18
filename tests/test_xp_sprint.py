"""
Sprint de XP: Pomodoro com XP, patentes, conquistas, retroatividade, fila de
avisos, ciclo de vida do notificador e a página XP & Evolução.

Todos os testes usam banco temporário (conftest.banco_isolado).
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QEvent
from PyQt6.QtWidgets import QApplication, QWidget

from backend.database.conexao import conectar, get_db_path, transacao
from backend.database.pomodoro_repository import (
    OBS_SESSAO_COMPLETA,
    OBS_SESSAO_PARCIAL,
    PomodoroRepository,
)
from backend.services.evolution_service import EvolutionService
from backend.services.pomodoro_service import PomodoroService
from backend.services.task_service import TaskService
from backend.services.xp_catalog import (
    ACHIEVEMENTS,
    PATENTES,
    RARITY_XP,
    next_patente,
    patente_for_level,
)
from backend.services.xp_service import (
    XP_COURSE_LESSON,
    XP_POMODORO_FOCUS,
    XP_TASK_COMPLETED,
    XPService,
    level_progress,
)
from tests.conftest import FakeClock, FakeWallClock

FAR_FUTURE = "9999-12-31 00:00:00"


# ----------------------------------------------------------------------
# Infra
# ----------------------------------------------------------------------

@pytest.fixture
def xp():
    assert "organizador.db" not in str(get_db_path())
    service = XPService()
    service.ensure_ready()
    return service


@pytest.fixture
def tasks(xp):
    return TaskService(xp_service=xp)


@pytest.fixture
def tasks_ui(qapp):
    """TaskService com o XPService compartilhado, o mesmo que o notificador escuta."""
    from backend.services.xp_service import get_xp_service
    from frontend.pyqt_ui.viewmodels.xp_notifier import get_xp_notifier

    get_xp_service().ensure_ready()
    get_xp_notifier()
    return TaskService()


@pytest.fixture
def focus(xp):
    clock, wall = FakeClock(), FakeWallClock()
    service = PomodoroService(repository=PomodoroRepository(), clock=clock, now=wall, xp_service=xp)
    return SimpleNamespace(service=service, clock=clock, wall=wall)


def advance(focus, seconds: int) -> bool:
    for _ in range(seconds * 4):
        focus.clock.advance(0.25)
        focus.wall.advance(0.25)
        if focus.service.tick():
            return True
    return False


def scalar(sql: str, params=()) -> int:
    conn = conectar()
    try:
        return conn.execute(sql, params).fetchone()[0]
    finally:
        conn.close()


def xp_total() -> int:
    return XPService().get_progress().total_xp


def add_session(minutes: int, obs: str = OBS_SESSAO_COMPLETA) -> None:
    start = datetime.now().replace(microsecond=0)
    PomodoroRepository().registrar_sessao(None, start, start + timedelta(minutes=minutes), minutes, obs)


def unlocked_ids() -> set[str]:
    conn = conectar()
    try:
        rows = conn.execute("SELECT source_key FROM xp_events WHERE activity_type='achievement'").fetchall()
    finally:
        conn.close()
    return {row[0] for row in rows}


def complete_tasks(tasks, count: int) -> None:
    for index in range(count):
        tasks.set_completed(tasks.create_task(f"T{index}"), True)


# ----------------------------------------------------------------------
# Pomodoro e XP (itens 3, 4, 5, 6)
# ----------------------------------------------------------------------

def test_foco_integral_paga_20_xp_uma_vez_e_grava_a_sessao(focus, xp):
    focus.service.start(1)
    assert advance(focus, 62)
    # +50 do "Primeiro Passo" não entra: nenhuma tarefa foi concluída aqui
    assert xp_total() == XP_POMODORO_FOCUS
    assert scalar("SELECT COUNT(*) FROM pomodoro WHERE observacao = ?", (OBS_SESSAO_COMPLETA,)) == 1
    assert scalar("SELECT COUNT(*) FROM xp_events WHERE activity_type='pomodoro_focus'") == 1
    assert scalar("SELECT tarefa_id IS NULL FROM pomodoro") == 1  # sem FK para `tarefas`


def test_repositorio_devolve_o_id_da_sessao(xp):
    first = PomodoroRepository().registrar_sessao(None, datetime.now(), datetime.now(), 5, "x")
    second = PomodoroRepository().registrar_sessao(None, datetime.now(), datetime.now(), 5, "x")
    assert second == first + 1


def test_foco_parcial_pausa_e_reset_nao_pagam_xp(focus):
    focus.service.start(25)
    advance(focus, 300)
    focus.service.pause()
    advance(focus, 600)           # pausa não conta
    focus.service.resume()
    advance(focus, 60)
    focus.service.finish_early()  # parcial: grava minutos, não paga
    assert scalar("SELECT COUNT(*) FROM pomodoro WHERE observacao = ?", (OBS_SESSAO_PARCIAL,)) == 1
    assert xp_total() == 0

    focus.service.start(25)
    advance(focus, 120)
    focus.service.reset()         # reset cancela sem gravar
    assert scalar("SELECT COUNT(*) FROM pomodoro") == 1
    assert xp_total() == 0


def test_falha_do_xp_desfaz_a_sessao_e_nao_notifica(focus, xp, monkeypatch):
    received = []
    xp.add_listener(received.append)

    def boom(*args, **kwargs):
        raise RuntimeError("falha simulada")

    monkeypatch.setattr(xp, "grant_pomodoro_focus", boom)
    focus.service.start(1)
    advance(focus, 62)
    assert scalar("SELECT COUNT(*) FROM pomodoro") == 0   # nada de sessão sem XP
    assert scalar("SELECT COUNT(*) FROM xp_events") == 0
    assert received == []
    assert focus.service.last_finished.credited_minutes == 0


def test_falha_ao_gravar_nao_deixa_xp_sem_sessao(focus, xp, monkeypatch):
    received = []
    xp.add_listener(received.append)
    monkeypatch.setattr(PomodoroRepository, "registrar_sessao",
                        lambda self, *a, **k: (_ for _ in ()).throw(RuntimeError("disco cheio")))
    focus.service.start(1)
    advance(focus, 62)
    assert xp_total() == 0 and received == []


def test_listener_so_roda_depois_do_commit(focus, xp):
    seen = []
    xp.add_listener(lambda result: seen.append((
        result.xp_gained,
        scalar("SELECT COUNT(*) FROM pomodoro"),
        scalar("SELECT total_xp FROM xp_profile"),
    )))
    focus.service.start(1)
    advance(focus, 62)
    assert seen == [(XP_POMODORO_FOCUS, 1, XP_POMODORO_FOCUS)]


def test_task_e_aula_continuam_pagando_uma_vez(tasks):
    task_id = tasks.create_task("A")
    tasks.set_completed(task_id, True)
    tasks.set_completed(task_id, False)
    tasks.set_completed(task_id, True)
    course = tasks.create_course("Curso", 5)
    tasks.update_course_progress(course, 2, "Aula 3", 5)
    tasks.update_course_progress(course, 1, "Aula 2", 5)   # desmarcou
    tasks.update_course_progress(course, 2, "Aula 3", 5)   # remarcou
    expected = XP_TASK_COMPLETED + 2 * XP_COURSE_LESSON + RARITY_XP["Comum"]  # + Primeiro Passo
    assert xp_total() == expected


# ----------------------------------------------------------------------
# Níveis e patentes (itens 7)
# ----------------------------------------------------------------------

def test_catalogo_tem_80_patentes_e_o_titulo_final():
    assert len(PATENTES) == 80 and len(set(PATENTES)) == 80
    assert patente_for_level(80) == "O Homem Mais Próximo de Deus"
    assert patente_for_level(65) == "Grão-Mestre" and patente_for_level(71) == "Semi Deus"
    assert patente_for_level(1) == "Novato" and patente_for_level(20) == "Shogun"
    assert patente_for_level(500) == PATENTES[-1] and patente_for_level(0) == "Novato"
    assert next_patente(80) is None and next_patente(1) == "Iniciante"


@pytest.mark.parametrize("level", [1, 2, 5, 20, 50, 79, 80])
def test_limites_de_nivel_e_progresso(level):
    needed = 100 * (level - 1) + 25 * (level - 1) * (level - 2)   # XP acumulado para chegar ao nível
    at = level_progress(needed)
    assert at.level == level and at.xp_in_level == 0
    assert level_progress(max(needed - 1, 0)).level == max(level - 1, 1)
    if level < 80:
        cost = 100 + (level - 1) * 50
        assert at.xp_for_next_level == cost
        assert level_progress(needed + cost // 2).percent == pytest.approx(50, abs=1)
    assert level_progress(161_950).level == 80


# ----------------------------------------------------------------------
# Conquistas (itens 8 a 11)
# ----------------------------------------------------------------------

def test_catalogo_de_conquistas_segue_a_especificacao():
    assert len(ACHIEVEMENTS) == 15
    assert len({item.id for item in ACHIEVEMENTS}) == 15
    by_name = {item.name: item for item in ACHIEVEMENTS}
    assert by_name["Lenda da Produtividade"].rarity == "Divino" and by_name["Lenda da Produtividade"].xp == 2000
    assert by_name["Caçador de Certificados"].target == 25
    assert by_name["Mestre da Montanha"].target == 100


def test_conquista_desbloqueia_no_limiar_paga_uma_vez(tasks):
    assert unlocked_ids() == set()
    tasks.set_completed(tasks.create_task("A"), True)
    assert unlocked_ids() == {"tasks_1"}
    assert xp_total() == XP_TASK_COMPLETED + RARITY_XP["Comum"]
    assert scalar("SELECT xp FROM xp_events WHERE source_key='tasks_1'") == 50


def test_conquista_nao_desbloqueia_antes_nem_duas_vezes(tasks):
    complete_tasks(tasks, 24)
    assert "tasks_25" not in unlocked_ids()
    complete_tasks(tasks, 1)
    assert "tasks_25" in unlocked_ids()
    before = xp_total()
    complete_tasks(tasks, 3)
    assert scalar("SELECT COUNT(*) FROM xp_events WHERE source_key='tasks_25'") == 1
    assert xp_total() == before + 3 * XP_TASK_COMPLETED


def test_resultado_traz_a_conquista_e_o_bonus_separado(tasks, xp):
    results = []
    xp.add_listener(results.append)
    tasks.set_completed(tasks.create_task("A"), True)
    result = results[0]
    assert result.xp_gained == XP_TASK_COMPLETED
    assert [item.id for item in result.achievements] == ["tasks_1"]
    assert result.reward_xp == 50 and result.total_xp == 100 and result.patente == "Iniciante"


def test_horas_de_foco_incluem_sessoes_parciais(xp):
    add_session(300)                                  # 5 h
    add_session(299, OBS_SESSAO_PARCIAL)              # 4h59 parcial
    with transacao() as conn:
        xp.sync_achievements(conn)
    assert "focus_10h" not in unlocked_ids()          # 9h59: ainda não
    add_session(1, OBS_SESSAO_PARCIAL)
    with transacao() as conn:
        result = xp.sync_achievements(conn)
    assert "focus_10h" in unlocked_ids()
    assert result.xp_gained == 0 and result.reward_xp == 50   # parcial não paga XP por sessão
    assert xp_total() == 50


def test_foco_parcial_pelo_timer_pode_desbloquear_horas(focus):
    add_session(595)                                  # 9h55
    focus.service.start(25)
    advance(focus, 300)
    focus.service.finish_early()                      # +5 min parcial = 10 h
    assert "focus_10h" in unlocked_ids()
    assert xp_total() == RARITY_XP["Comum"]           # só o bônus; nenhum XP por sessão


def _estado_anterior_as_conquistas() -> None:
    """Simula um banco antigo: 1 tarefa (baseline, 0 XP) e 11 h de foco, sem conquistas."""
    conn = conectar()
    conn.execute(
        "INSERT INTO xp_events (activity_type, source_key, source_id, title, xp, created_at) "
        "VALUES ('task_completed', 'uid-antigo', 1, 'Antiga', 0, '2026-01-01 10:00:00')"
    )
    conn.execute("DELETE FROM xp_meta WHERE key = 'achievements_v1'")
    conn.commit()
    conn.close()
    add_session(660)


def test_reconhecimento_retroativo_sem_xp_e_idempotente(xp):
    _estado_anterior_as_conquistas()
    assert unlocked_ids() == set()

    XPService().ensure_ready()
    assert unlocked_ids() == {"tasks_1", "focus_10h"}
    assert xp_total() == 0                         # nenhum XP retroativo
    assert scalar("SELECT COALESCE(SUM(xp),0) FROM xp_events WHERE activity_type='achievement'") == 0
    for _ in range(3):
        XPService().ensure_ready()
    assert scalar("SELECT COUNT(*) FROM xp_events WHERE activity_type='achievement'") == 2

    # depois da ativação, o que vier novo paga normalmente
    complete_tasks(TaskService(xp_service=XPService()), 24)   # 25 no total
    assert scalar("SELECT xp FROM xp_events WHERE source_key='tasks_25'") == RARITY_XP["Incomum"]


def test_nada_paga_antes_da_ativacao(xp):
    conn = conectar()
    conn.execute("DELETE FROM xp_meta WHERE key = 'achievements_v1'")
    conn.commit()
    conn.close()
    with transacao() as c:                         # sem passar por ensure_ready
        result = xp.grant_task_completion(c, "uid-x", 1, "A")
    assert result.achievements == ()
    assert result.total_xp == XP_TASK_COMPLETED
    assert unlocked_ids() == set()


def test_curso_concluido_e_contado_mesmo_depois_de_arquivado(tasks):
    course = tasks.create_course("Curso", 3)
    tasks.update_course_progress(course, 3, "Fim", 3)
    assert "courses_1" in unlocked_ids()
    assert tasks.move_completed_to_history(FAR_FUTURE) == 1       # a linha do curso some do banco
    assert scalar("SELECT COUNT(*) FROM courses") == 0
    assert scalar("SELECT COUNT(*) FROM xp_events WHERE activity_type='course_completed'") == 1
    assert scalar("SELECT COUNT(*) FROM xp_events WHERE source_key='courses_1'") == 1


def test_curso_reaberto_e_concluido_de_novo_conta_uma_vez(tasks):
    course = tasks.create_course("Curso", 3)
    for done in (3, 1, 3):
        tasks.update_course_progress(course, done, "x", 3)
    assert scalar("SELECT COUNT(*) FROM xp_events WHERE activity_type='course_completed'") == 1
    assert xp_total() == 3 * XP_COURSE_LESSON + RARITY_XP["Comum"]


def test_tarefa_arquivada_ou_removida_nao_conta_duas_vezes(tasks):
    ids = [tasks.create_task(f"T{i}") for i in range(3)]
    for task_id in ids:
        tasks.set_completed(task_id, True)
    tasks.move_completed_to_history(FAR_FUTURE)
    assert scalar("SELECT COUNT(*) FROM tasks") == 0
    assert scalar("SELECT COUNT(*) FROM xp_events WHERE activity_type='task_completed'") == 3
    complete_tasks(tasks, 22)
    assert "tasks_25" in unlocked_ids()


# ----------------------------------------------------------------------
# Dashboard: parciais não contam como sessão concluída
# ----------------------------------------------------------------------

def test_dashboard_nao_conta_parcial_como_sessao(xp):
    from backend.database.dashboard_repository import DashboardRepository

    add_session(25)
    add_session(5, OBS_SESSAO_PARCIAL)
    minutes, sessions = DashboardRepository().get_today_sessions()
    assert (minutes, sessions) == (30, 1)


# ----------------------------------------------------------------------
# Notificador, fila e página (itens 12, 13)
# ----------------------------------------------------------------------

@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def limpar_widgets(qapp):
    yield
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()


def test_notifier_e_recriado_quando_o_qt_destroi_o_objeto(qapp):
    from PyQt6 import sip
    from frontend.pyqt_ui.viewmodels.xp_notifier import get_xp_notifier

    first = get_xp_notifier()
    sip.delete(first)
    second = get_xp_notifier()
    assert second is not first and not sip.isdeleted(second)
    assert get_xp_notifier() is second


def test_notifier_destruido_nao_derruba_a_concessao(qapp, tasks, xp):
    from PyQt6 import sip
    from frontend.pyqt_ui.viewmodels.xp_notifier import get_xp_notifier

    notifier = get_xp_notifier()
    sip.delete(notifier)                       # listener ficou registrado no serviço
    tasks.set_completed(tasks.create_task("A"), True)   # não pode levantar
    assert xp_total() == XP_TASK_COMPLETED + 50


def _nova_janela(tmp_path):
    from frontend.app_state import AppState
    from frontend.config.settings import SettingsStore
    from frontend.pyqt_ui.main_window import MainWindow

    return MainWindow(AppState(), SettingsStore(tmp_path / "settings.json"), controllers={})


def test_recriar_a_janela_nao_duplica_avisos(qapp, tasks_ui, tmp_path):
    for _ in range(2):                         # janelas antigas destruídas
        _nova_janela(tmp_path).deleteLater()
        qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    window = _nova_janela(tmp_path)
    window.show()
    tasks_ui.set_completed(tasks_ui.create_task("A"), True)
    qapp.processEvents()
    host = window.toast_host
    # 50 XP + conquista (+50) = nível 2: XP, conquista, nível e patente, uma vez cada.
    # Janelas antigas ainda conectadas multiplicariam isso.
    titles = [host._toasts[0].title_label.text()] + [spec["title"] for spec in host._queue]
    assert titles == ["+50 XP", "Conquista desbloqueada", "Subiu de nível!", "Nova patente"]
    window.close()
    window.deleteLater()


def test_pagina_evolucao_esta_na_navegacao(qapp, tmp_path):
    from frontend.pyqt_ui.pages.evolution_page import EvolutionPage

    window = _nova_janela(tmp_path)
    window.register_page("evolution", "XP & Evolução", EvolutionPage())
    window.show_page("evolution")
    qapp.processEvents()
    assert "evolution" in window.sidebar._buttons
    assert window.sidebar._buttons["evolution"].text() == "XP && Evolução"  # & escapado no Qt
    window.close()
    window.deleteLater()


def test_evolution_page_estado_vazio_e_dados_reais(qapp, tasks_ui):
    from frontend.pyqt_ui.pages.evolution_page import EvolutionPage

    page = EvolutionPage()
    page.resize(1100, 760)
    page.show()
    page.on_show()
    qapp.processEvents()
    assert page.patente_label.text() == "Novato"
    assert page.indicators["total"].text() == "0"
    assert not page.history_empty.isHidden() and page.table.rowCount() == 0
    assert "Faltam 100 XP para o nível 2: Iniciante" in page.next_label.text()

    complete_tasks(tasks_ui, 2)       # +100 de tarefas +50 da conquista = nível 2
    qapp.processEvents()              # a página visível se atualiza pelo notificador
    assert page.patente_label.text() == "Iniciante"
    assert page.indicators["total"].text() == "150"
    assert page.indicators["today"].text() == "150"
    assert page.table.rowCount() == 3
    page.history_filter.setCurrentText("Conquistas")
    assert page.table.rowCount() == 1 and page.table.item(0, 1).text() == "Primeiro Passo"
    page.history_filter.setCurrentText("Objetivos")
    assert page.table.rowCount() == 0 and not page.history_empty.isHidden()
    snap = page.viewmodel.snapshot
    assert snap.tasks_done == 2
    assert [s.achievement.id for s in snap.achievements if s.unlocked] == ["tasks_1"]
    assert [level for level, _n, _d in snap.reached] == [2, 1]
    page.close()
    page.deleteLater()


def test_snapshot_semana_e_mes_usam_o_historico(xp, tasks):
    complete_tasks(tasks, 1)
    conn = conectar()
    old = (datetime.now() - timedelta(days=40)).strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("UPDATE xp_events SET created_at = ? WHERE activity_type='achievement'", (old,))
    conn.commit()
    conn.close()
    snap = EvolutionService(xp_service=xp).get_snapshot()
    assert snap.xp_today == XP_TASK_COMPLETED
    assert snap.progress.total_xp == XP_TASK_COMPLETED + 50   # total conta tudo; hoje, só o de hoje