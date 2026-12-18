"""
Testes do DashboardService com XP real e do contrato JSON (to_dict).

Sem Qt. Banco temporário via WORK_ORGANIZER_DB; o banco real nunca é aberto.

    python -m pytest tests/test_dashboard_xp.py -v
"""

from __future__ import annotations

import json
from datetime import date
from types import SimpleNamespace

import pytest

from backend.database.conexao import get_db_path
from backend.services.dashboard_service import (
    SNAPSHOT_SCHEMA_VERSION,
    DashboardService,
)
from backend.services.task_service import TaskService
from backend.services.xp_service import (
    XP_COURSE_LESSON,
    XP_TASK_COMPLETED,
    XPService,
)


pytestmark = pytest.mark.usefixtures("sem_conquistas")

class FakeRepository:
    """Só o que o DashboardService precisa, sem tocar no banco real."""

    def get_today_sessions(self):
        return (25, 1)

    def get_totals(self):
        return (125, 5)

    def get_week_sessions(self):
        return [{"label": "Seg", "minutes": 25, "sessions": 1}]

    def get_last_session(self):
        return None

    def resolve_task_name(self, task_id):
        return None

    def get_session_days(self):
        return [date.today().isoformat()]

    def get_active_goal_target(self):
        return 5

    def get_legacy_task_counts(self):
        return (0, 0)

    def get_task_focus_totals(self, limit=4):
        return []


class FakeForest:
    def build(self, total_sessions):
        return SimpleNamespace(trees=["🌱"] * min(total_sessions, 3), message="Crescendo")


@pytest.fixture
def env(tmp_path, monkeypatch):
    path = tmp_path / "dash.db"
    monkeypatch.setenv("WORK_ORGANIZER_DB", str(path))
    assert get_db_path() == path.resolve()
    xp = XPService()
    tasks = TaskService(xp_service=xp)
    dashboard = DashboardService(
        repository=FakeRepository(),
        forest_service=FakeForest(),
        task_service=tasks,
        xp_service=xp,
    )
    return SimpleNamespace(xp=xp, tasks=tasks, dashboard=dashboard)


def test_snapshot_starts_at_level_1_with_zero_xp(env):
    snap = env.dashboard.get_snapshot()
    assert (snap.level, snap.xp, snap.xp_goal, snap.xp_total) == (1, 0, 100, 0)
    assert snap.xp_progress == 0.0
    assert snap.recent_xp == []


def test_snapshot_reflects_real_xp_not_session_count(env):
    # 5 sessões no repositório falso NÃO podem virar XP/nível.
    task_id = env.tasks.create_task("Relatório")
    env.tasks.set_completed(task_id, True)
    snap = env.dashboard.get_snapshot()
    assert snap.total_sessions == 5
    assert snap.xp_total == XP_TASK_COMPLETED
    assert (snap.level, snap.xp, snap.xp_goal) == (1, 50, 100)
    assert snap.xp_progress == pytest.approx(0.5)


def test_snapshot_levels_up_with_total_xp(env):
    for name in ("A", "B", "C"):
        env.tasks.set_completed(env.tasks.create_task(name), True)  # 150 XP
    snap = env.dashboard.get_snapshot()
    assert snap.xp_total == 150
    assert snap.level == 2
    assert snap.xp == 50
    assert snap.xp_goal == 150


def test_recent_xp_is_newest_first_and_limited(env):
    for name in ("A", "B", "C", "D"):
        env.tasks.set_completed(env.tasks.create_task(name), True)
    recent = env.dashboard.get_snapshot().recent_xp
    assert len(recent) == 3
    assert [item["title"] for item in recent] == ["D", "C", "B"]
    assert all(item["xp"] == XP_TASK_COMPLETED for item in recent)
    assert all(item["activity_type"] == "task_completed" for item in recent)


def test_course_lessons_show_up_with_lesson_first(env):
    course = env.tasks.create_course("Curso Python", 5)
    env.tasks.update_course_progress(course, 2, "Aula 3", 5)
    snap = env.dashboard.get_snapshot()
    assert snap.xp_total == 2 * XP_COURSE_LESSON
    assert snap.recent_xp[0]["title"] == "Aula 2 · Curso Python"


def test_snapshot_to_dict_is_json_serializable_and_versioned(env):
    env.tasks.set_completed(env.tasks.create_task("Relatório"), True)
    data = env.dashboard.get_snapshot().to_dict()

    restored = json.loads(json.dumps(data))  # não pode levantar
    assert restored["schema_version"] == SNAPSHOT_SCHEMA_VERSION
    assert restored["xp"]["total"] == XP_TASK_COMPLETED
    assert restored["xp"]["in_level"] == 50
    assert restored["xp"]["for_next_level"] == 100
    assert restored["xp"]["percent"] == 50.0
    assert restored["xp"]["level"] == 1
    assert restored["xp"]["recent"][0]["title"] == "Relatório"
    assert restored["forest"]["message"] == "Crescendo"
    assert restored["last_session"] is None
    assert restored["goal"] == {"target": 5, "current": 1, "percent": 20.0}


def test_completed_task_label_is_100_percent_and_pending_has_no_subtasks_label(env):
    done = env.tasks.create_task("Concluída sem subtarefas")
    env.tasks.set_completed(done, True)
    snap = env.dashboard.get_snapshot()
    assert snap.last_task_progress_label == "100%"
    assert snap.last_task_status_label == "Concluída"

    env.tasks.create_task("Pendente sem subtarefas")
    snap = env.dashboard.get_snapshot()
    assert snap.last_task_progress_label == "Sem subtarefas"


def test_dynamic_message_uses_accents(env):
    snap = env.dashboard.get_snapshot()  # 1 sessão hoje, meta 5
    assert env.dashboard.get_dynamic_message(snap) == "Você já fez 1 sessão hoje."