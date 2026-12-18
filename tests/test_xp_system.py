"""
Testes do sistema de XP (Etapa 1: regras, persistência, tarefas e cursos).

Todos usam um banco temporário (variável WORK_ORGANIZER_DB apontando para
tmp_path). O banco real do app nunca é aberto.

Executar a partir da raiz do projeto:
    python -m pytest tests/test_xp_system.py -v
"""

from __future__ import annotations

import sqlite3

import pytest

from backend.database import xp_repository
from backend.database.conexao import conectar, get_db_path, transacao
from backend.services.task_service import TaskService
from backend.services.xp_service import (
    XP_COURSE_LESSON,
    XP_POMODORO_FOCUS,
    XP_TASK_COMPLETED,
    XPService,
    level_progress,
)

pytestmark = pytest.mark.usefixtures("sem_conquistas")

FAR_FUTURE = "9999-12-31 00:00:00"


# ----------------------------------------------------------------------
# Infra
# ----------------------------------------------------------------------

@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "teste_xp.db"
    monkeypatch.setenv("WORK_ORGANIZER_DB", str(path))
    # Trava de segurança: nunca rodar contra o banco real.
    assert get_db_path() == path.resolve()
    return path


@pytest.fixture
def xp(db_path):
    return XPService()


@pytest.fixture
def svc(db_path, xp):
    return TaskService(xp_service=xp)


def total_xp() -> int:
    return XPService().get_progress().total_xp


def paid_events(activity_type: str | None = None) -> int:
    conn = conectar()
    try:
        if activity_type:
            row = conn.execute(
                "SELECT COUNT(*) FROM xp_events WHERE xp > 0 AND activity_type = ?",
                (activity_type,),
            ).fetchone()
        else:
            row = conn.execute("SELECT COUNT(*) FROM xp_events WHERE xp > 0").fetchone()
        return int(row[0])
    finally:
        conn.close()


# ----------------------------------------------------------------------
# 8. Níveis e progresso
# ----------------------------------------------------------------------

@pytest.mark.parametrize(
    "total, level, in_level, needed",
    [
        (0, 1, 0, 100),
        (65, 1, 65, 100),
        (99, 1, 99, 100),
        (100, 2, 0, 150),
        (249, 2, 149, 150),
        (250, 3, 0, 200),
        (449, 3, 199, 200),
        (450, 4, 0, 250),
        (700, 5, 0, 300),
    ],
)
def test_level_math(total, level, in_level, needed):
    progress = level_progress(total)
    assert progress.total_xp == total
    assert progress.level == level
    assert progress.xp_in_level == in_level
    assert progress.xp_for_next_level == needed


def test_level_percent_and_text():
    progress = level_progress(65)
    assert progress.percent == pytest.approx(65.0)
    assert progress.text == "65 / 100 XP"
    assert level_progress(125).percent == pytest.approx(25 / 150 * 100)


def test_total_xp_is_not_confused_with_xp_in_level():
    progress = level_progress(260)  # nível 3, 10 XP dentro do nível
    assert progress.total_xp == 260
    assert progress.xp_in_level == 10


# ----------------------------------------------------------------------
# 1-4. Tarefas
# ----------------------------------------------------------------------

def test_task_completion_grants_correct_xp(svc):
    task_id = svc.create_task("Tarefa A")
    assert total_xp() == 0
    svc.set_completed(task_id, True)
    assert total_xp() == XP_TASK_COMPLETED
    assert paid_events("task_completed") == 1


def test_same_task_does_not_grant_twice(svc):
    task_id = svc.create_task("Tarefa A")
    svc.set_completed(task_id, True)
    svc.set_completed(task_id, True)
    svc.update_status(task_id, "concluida")
    assert total_xp() == XP_TASK_COMPLETED
    assert paid_events() == 1


def test_editing_completed_task_grants_nothing(svc):
    task_id = svc.create_task("Tarefa A")
    svc.set_completed(task_id, True)
    svc.update_title(task_id, "Tarefa A (editada)")
    assert total_xp() == XP_TASK_COMPLETED


def test_reopen_and_complete_again_does_not_duplicate(svc):
    task_id = svc.create_task("Tarefa A")
    svc.set_completed(task_id, True)
    svc.set_completed(task_id, False)
    assert svc.get_task(task_id)["status"] == "pendente"
    svc.set_completed(task_id, True)
    assert total_xp() == XP_TASK_COMPLETED
    assert paid_events() == 1


def test_status_cycle_pays_only_once(svc):
    task_id = svc.create_task("Tarefa A")
    for _ in range(5):  # pendente>pausada>concluida>pendente>pausada>concluida
        svc.toggle_status(task_id)
    assert svc.get_task(task_id)["status"] == "concluida"
    assert total_xp() == XP_TASK_COMPLETED


def test_creating_task_grants_nothing(svc):
    svc.create_task("Tarefa A", subtasks=["a", "b"])
    assert total_xp() == 0


def test_completing_last_subtask_pays_once(svc):
    task_id = svc.create_task("Com subtarefas", subtasks=["s1", "s2"])
    subtasks = svc.get_task(task_id)["subtasks"]
    svc.set_subtask_completed(subtasks[0]["id"], True)
    assert total_xp() == 0
    svc.set_subtask_completed(subtasks[1]["id"], True)
    assert total_xp() == XP_TASK_COMPLETED
    svc.set_subtask_completed(subtasks[1]["id"], False)
    svc.set_subtask_completed(subtasks[1]["id"], True)
    assert total_xp() == XP_TASK_COMPLETED


def test_reused_task_id_after_history_cleanup_still_pays(svc):
    first = svc.create_task("Primeira")
    svc.set_completed(first, True)
    assert svc.move_completed_to_history(FAR_FUTURE) == 1  # apaga a linha de tasks
    second = svc.create_task("Segunda")
    assert second == first  # SQLite reaproveitou o id (sem AUTOINCREMENT)
    svc.set_completed(second, True)
    assert total_xp() == 2 * XP_TASK_COMPLETED
    assert paid_events("task_completed") == 2


# ----------------------------------------------------------------------
# Cursos (XP por aula assistida)
# ----------------------------------------------------------------------

def test_course_pays_per_lesson_and_never_twice(svc):
    course_id = svc.create_course("Curso X", 5)
    svc.update_course_progress(course_id, 2, "Aula 3", 5)
    assert total_xp() == 2 * XP_COURSE_LESSON
    svc.update_course_progress(course_id, 2, "Aula 3", 5)  # repetido
    assert total_xp() == 2 * XP_COURSE_LESSON
    svc.update_course_progress(course_id, 1, "Aula 2", 5)  # desmarcou uma
    assert total_xp() == 2 * XP_COURSE_LESSON
    svc.update_course_progress(course_id, 2, "Aula 3", 5)  # remarcou
    assert total_xp() == 2 * XP_COURSE_LESSON
    svc.update_course_progress(course_id, 5, "Aula 5", 5)  # pulou para o fim
    assert total_xp() == 5 * XP_COURSE_LESSON


def test_course_completion_has_no_extra_bonus(svc):
    course_id = svc.create_course("Curso X", 3)
    svc.update_course_progress(course_id, 3, "Aula 3", 3)
    assert svc.get_task(course_id)["status"] == "concluida"
    assert total_xp() == 3 * XP_COURSE_LESSON


def test_course_status_changes_do_not_pay_task_xp(svc):
    course_id = svc.create_course("Curso X", 3)
    svc.set_completed(course_id, True)
    svc.update_status(course_id, "concluida")
    assert total_xp() == 0


# ----------------------------------------------------------------------
# 5. Pomodoro (nível de serviço; a ligação com o PomodoroService vem na Etapa 2)
# ----------------------------------------------------------------------

def test_pomodoro_focus_event_pays_once_per_session(xp):
    xp.ensure_ready()
    with transacao() as conn:
        first = xp.grant_pomodoro_focus(conn, 10)
        again = xp.grant_pomodoro_focus(conn, 10)
        other = xp.grant_pomodoro_focus(conn, 11)
    assert first is not None and first.xp_gained == XP_POMODORO_FOCUS
    assert again is None
    assert other is not None
    assert total_xp() == 2 * XP_POMODORO_FOCUS
    assert paid_events("pomodoro_focus") == 2


# ----------------------------------------------------------------------
# 7. Persistência após reiniciar
# ----------------------------------------------------------------------

def test_xp_survives_restart_and_is_not_regranted(db_path):
    first_xp = XPService()
    first_svc = TaskService(xp_service=first_xp)
    task_id = first_svc.create_task("Tarefa A")
    first_svc.set_completed(task_id, True)
    assert total_xp() == XP_TASK_COMPLETED

    # "Reinício": objetos novos, mesmo arquivo de banco.
    second_xp = XPService()
    second_svc = TaskService(xp_service=second_xp)
    assert second_xp.get_progress().total_xp == XP_TASK_COMPLETED
    second_svc.set_completed(task_id, True)
    second_svc.list_tasks()
    assert second_xp.get_progress().total_xp == XP_TASK_COMPLETED


def test_profile_matches_event_history(svc, xp):
    a = svc.create_task("A")
    b = svc.create_task("B")
    svc.set_completed(a, True)
    svc.set_completed(b, True)
    course = svc.create_course("C", 4)
    svc.update_course_progress(course, 3, "Aula 4", 4)
    before = xp.get_progress()
    after = xp.reconcile()
    assert before.total_xp == after.total_xp == 2 * XP_TASK_COMPLETED + 3 * XP_COURSE_LESSON


def test_ensure_ready_is_idempotent(db_path, xp):
    for _ in range(3):
        xp.ensure_ready()
    conn = conectar()
    try:
        assert conn.execute("SELECT COUNT(*) FROM xp_events").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM xp_profile").fetchone()[0] == 1
    finally:
        conn.close()
    assert total_xp() == 0


# ----------------------------------------------------------------------
# Atomicidade e listeners
# ----------------------------------------------------------------------

def test_failed_grant_rolls_back_task_status(svc, xp, monkeypatch):
    task_id = svc.create_task("Tarefa A")

    def boom(*args, **kwargs):
        raise RuntimeError("falha simulada na concessão")

    monkeypatch.setattr(xp, "grant_task_completion", boom)
    with pytest.raises(RuntimeError):
        svc.set_completed(task_id, True)

    assert svc.get_task(task_id)["status"] == "pendente"
    assert total_xp() == 0


def test_listener_runs_after_commit_and_only_for_real_grants(db_path):
    xp = XPService()
    svc = TaskService(xp_service=xp)
    received = []
    seen_in_db = []

    def on_xp(result):
        received.append(result)
        seen_in_db.append(XPService().get_progress().total_xp)  # dado já confirmado

    xp.add_listener(on_xp)
    task_id = svc.create_task("A")
    svc.set_completed(task_id, True)
    svc.set_completed(task_id, True)  # duplicado: não avisa

    assert len(received) == 1
    assert received[0].xp_gained == XP_TASK_COMPLETED
    assert received[0].total_xp == XP_TASK_COMPLETED
    assert seen_in_db == [XP_TASK_COMPLETED]


def test_level_up_is_reported(db_path):
    xp = XPService()
    svc = TaskService(xp_service=xp)
    results = []
    xp.add_listener(results.append)
    for name in ("A", "B"):
        svc.set_completed(svc.create_task(name), True)
    assert [r.leveled_up for r in results] == [False, True]
    assert results[-1].level_before == 1
    assert results[-1].level_after == 2
    assert results[-1].progress.xp_in_level == 0


def test_broken_listener_does_not_break_the_grant(db_path):
    xp = XPService()
    svc = TaskService(xp_service=xp)

    def bad(_result):
        raise ValueError("listener quebrado")

    xp.add_listener(bad)
    task_id = svc.create_task("A")
    svc.set_completed(task_id, True)
    assert total_xp() == XP_TASK_COMPLETED


# ----------------------------------------------------------------------
# 9. Migração preserva registros existentes
# ----------------------------------------------------------------------

def _build_legacy_db(path):
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE tasks (
            id INTEGER PRIMARY KEY, title TEXT, type TEXT, status TEXT,
            prioridade INTEGER DEFAULT 1, concluida INTEGER DEFAULT 0,
            created_at TEXT, updated_at TEXT
        );
        CREATE TABLE subtasks (id INTEGER PRIMARY KEY, task_id INTEGER, description TEXT, completed INTEGER);
        CREATE TABLE courses (id INTEGER PRIMARY KEY, task_id INTEGER, current_lesson TEXT, total_lessons INTEGER, progress INTEGER);
        CREATE TABLE history (id INTEGER PRIMARY KEY, task_id INTEGER, title TEXT, completed_at TEXT);
        CREATE TABLE pomodoro (
            id INTEGER PRIMARY KEY AUTOINCREMENT, tarefa_id INTEGER,
            inicio TIMESTAMP NOT NULL, fim TIMESTAMP NOT NULL,
            duracao_min INTEGER NOT NULL, observacao TEXT
        );
        INSERT INTO tasks VALUES (1,'Concluida antiga','task','concluida',2,1,'2026-01-01 10:00:00','2026-01-02 10:00:00');
        INSERT INTO tasks VALUES (2,'Pendente antiga','task','pendente',1,0,'2026-01-03 10:00:00','2026-01-03 10:00:00');
        INSERT INTO tasks VALUES (3,'Curso antigo','course','pendente',1,0,'2026-01-04 10:00:00','2026-01-04 10:00:00');
        INSERT INTO subtasks VALUES (1,2,'sub antiga',0);
        INSERT INTO courses VALUES (1,3,'Aula 5',10,40);
        INSERT INTO history VALUES (1,99,'Velha','2025-12-01 10:00:00');
        INSERT INTO pomodoro (tarefa_id, inicio, fim, duracao_min, observacao)
            VALUES (1,'2026-01-05 09:00:00','2026-01-05 09:25:00',25,'a');
        INSERT INTO pomodoro (tarefa_id, inicio, fim, duracao_min, observacao)
            VALUES (1,'2026-01-05 10:00:00','2026-01-05 10:25:00',25,'b');
        """
    )
    conn.commit()
    conn.close()


def test_migration_preserves_existing_records_and_avoids_retroactive_xp(db_path):
    _build_legacy_db(db_path)

    xp = XPService()
    svc = TaskService(xp_service=xp)  # dispara a migração

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        tasks = [dict(r) for r in conn.execute(
            "SELECT id, title, type, status, prioridade, concluida, created_at FROM tasks ORDER BY id"
        )]
        assert tasks == [
            {"id": 1, "title": "Concluida antiga", "type": "task", "status": "concluida",
             "prioridade": 2, "concluida": 1, "created_at": "2026-01-01 10:00:00"},
            {"id": 2, "title": "Pendente antiga", "type": "task", "status": "pendente",
             "prioridade": 1, "concluida": 0, "created_at": "2026-01-03 10:00:00"},
            {"id": 3, "title": "Curso antigo", "type": "course", "status": "pendente",
             "prioridade": 1, "concluida": 0, "created_at": "2026-01-04 10:00:00"},
        ]
        uids = [r[0] for r in conn.execute("SELECT xp_uid FROM tasks ORDER BY id")]
        assert all(uids) and len(set(uids)) == 3
        assert conn.execute("SELECT COUNT(*) FROM subtasks").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM history").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM pomodoro").fetchone()[0] == 2
        course = conn.execute("SELECT current_lesson, total_lessons, progress FROM courses").fetchone()
        assert tuple(course) == ("Aula 5", 10, 40)
    finally:
        conn.close()

    # Sem XP retroativo.
    assert xp.get_progress().total_xp == 0

    # Reabrir e reconcluir tarefa antiga já concluída não paga.
    svc.set_completed(1, False)
    svc.set_completed(1, True)
    assert total_xp() == 0

    # Tarefa pendente antiga paga normalmente.
    svc.set_completed(2, True)
    assert total_xp() == XP_TASK_COMPLETED

    # Curso com 4 de 10 aulas já assistidas: só a aula nova (5ª) paga.
    svc.update_course_progress(3, 4, "Aula 5", 10)
    assert total_xp() == XP_TASK_COMPLETED
    svc.update_course_progress(3, 5, "Aula 6", 10)
    assert total_xp() == XP_TASK_COMPLETED + XP_COURSE_LESSON


def test_migration_runs_once_and_is_repeatable(db_path):
    _build_legacy_db(db_path)
    TaskService(xp_service=XPService())
    TaskService(xp_service=XPService())
    TaskService(xp_service=XPService())
    conn = conectar()
    try:
        # 1 tarefa concluída + 4 aulas de curso, todas com 0 XP, sem duplicar.
        assert conn.execute("SELECT COUNT(*) FROM xp_events").fetchone()[0] == 5
        assert conn.execute("SELECT COUNT(*) FROM xp_events WHERE xp > 0").fetchone()[0] == 0
    finally:
        conn.close()


def test_xp_initialization_uses_central_migration(db_path):
    """Se o XP for preparado antes do tasks_db migrar, o baseline não se perde."""
    _build_legacy_db(db_path)
    XPService().ensure_ready()
    conn = conectar()
    try:
        assert xp_repository.is_ready(conn) is True
        assert conn.execute("SELECT COUNT(*) FROM tasks WHERE xp_uid IS NULL").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM xp_events WHERE xp = 0").fetchone()[0] == 5
    finally:
        conn.close()
    svc = TaskService(xp_service=XPService())
    svc.set_completed(1, False)
    svc.set_completed(1, True)
    assert total_xp() == 0


# ----------------------------------------------------------------------
# 11. Funcionalidades de tarefas continuam funcionando
# ----------------------------------------------------------------------

def test_existing_task_features_still_work(svc):
    task_id = svc.create_task("Com subtarefas", ["a", "b"], prioridade=3)
    task = svc.get_task(task_id)
    assert task["title"] == "Com subtarefas"
    assert task["prioridade"] == 3
    assert [s["description"] for s in task["subtasks"]] == ["a", "b"]

    assert svc.update_title(task_id, "Novo título")["title"] == "Novo título"
    assert svc.toggle_status(task_id)["status"] == "pausada"
    assert [t["id"] for t in svc.list_tasks("pausada")] == [task_id]
    assert svc.list_tasks("pendente") == []

    svc.update_status(task_id, "concluida")
    assert svc.move_completed_to_history(FAR_FUTURE) == 1
    assert svc.get_task(task_id) is None
    assert [h["title"] for h in svc.get_history_items()] == ["Novo título"]

    with pytest.raises(ValueError):
        svc.create_task("   ")