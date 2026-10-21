"""
Testes de interface do Dashboard e dos avisos de XP (Qt offscreen).

Pulados automaticamente se o PyQt6 não estiver instalado. Banco temporário via
WORK_ORGANIZER_DB; o banco real nunca é aberto.

    python -m pytest tests/test_dashboard_ui.py -v
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PyQt6")

from datetime import date
from types import SimpleNamespace

from PyQt6.QtWidgets import QApplication, QWidget

from backend.database.conexao import get_db_path
from backend.services.dashboard_service import DashboardService
from backend.services.task_service import TaskService
from backend.services.xp_service import XP_TASK_COMPLETED, get_xp_service
from backend.controllers.dashboard_controller import DashboardController
from frontend.pyqt_ui.pages.dashboard_page import DashboardPage
from frontend.pyqt_ui.viewmodels.dashboard_viewmodel import DashboardViewModel
from frontend.pyqt_ui.viewmodels.xp_notifier import describe_activity, get_xp_notifier
from frontend.pyqt_ui.widgets.dashboard.dashboard_charts import (
    AreaChart,
    BarChart,
    DashboardChartsWidget,
)
from frontend.pyqt_ui.widgets.dashboard.dashboard_common import ElidedLabel
from frontend.pyqt_ui.widgets.xp_toast import XpToastHost


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


class FakeRepository:
    def get_today_sessions(self): return (50, 2)
    def get_totals(self): return (760, 31)
    def get_week_sessions(self):
        labels = ["Ter", "Qua", "Qui", "Sex", "Sáb", "Dom", "Seg"]
        return [{"label": l, "minutes": m, "sessions": s}
                for l, m, s in zip(labels, [75, 0, 120, 50, 95, 25, 50], [3, 0, 5, 2, 4, 1, 2])]
    def get_last_session(self): return None
    def resolve_task_name(self, task_id): return None
    def get_session_days(self): return [date.today().isoformat()]
    def get_active_goal_target(self): return 5
    def get_legacy_task_counts(self): return (0, 0)
    def get_task_focus_totals(self, limit=4): return []


class FakeForest:
    def build(self, total_sessions):
        return SimpleNamespace(trees=["🌳"] * 3, message="Sua floresta está crescendo")


@pytest.fixture
def env(qapp, tmp_path, monkeypatch):
    path = tmp_path / "ui.db"
    monkeypatch.setenv("WORK_ORGANIZER_DB", str(path))
    assert get_db_path() == path.resolve()
    xp = get_xp_service()
    get_xp_notifier()  # garante a ponte Qt inscrita no serviço compartilhado
    tasks = TaskService()  # usa o XPService compartilhado, como o app real
    service = DashboardService(
        repository=FakeRepository(), forest_service=FakeForest(),
        task_service=tasks, xp_service=xp,
    )
    return SimpleNamespace(xp=xp, tasks=tasks, controller=DashboardController(service))


def test_page_renders_all_sections_and_real_xp(env, qapp):
    env.tasks.set_completed(env.tasks.create_task("Relatório"), True)
    page = DashboardPage(viewmodel=DashboardViewModel(env.controller))
    page.resize(1200, 900)
    page.show()
    page.on_show()
    qapp.processEvents()

    header = page.header_widget
    assert header.xp_value_label.text() == "50 / 100 XP"
    assert header.xp_total_label.text() == "50 XP no total"
    assert header.level_badge.text() == "1"
    assert header.level_title_label.text().startswith("Nível 1")
    assert header.xp_caption.text() == "Faltam 50 XP para o nível 2"
    assert page.goal_widget.goal_label.text() == "2/5 sessões"
    assert page.charts_widget.minutes_card.summary_label.text() == "6h 55m na semana"
    assert page.charts_widget.sessions_card.summary_label.text() == "17 sessões na semana"
    page.deleteLater()


def test_page_refreshes_live_when_xp_is_granted(env, qapp):
    page = DashboardPage(viewmodel=DashboardViewModel(env.controller))
    page.resize(1200, 900)
    page.show()
    page.on_show()
    qapp.processEvents()
    assert page.header_widget.xp_total_label.text() == "0 XP no total"

    env.tasks.set_completed(env.tasks.create_task("Ao vivo"), True)  # sem reabrir a tela
    qapp.processEvents()

    assert page.header_widget.xp_total_label.text() == f"{XP_TASK_COMPLETED} XP no total"
    assert page.viewmodel.header.recent_xp[0].title == "Ao vivo"
    assert page.viewmodel.header.recent_xp[0].xp_text == "+50"
    page.deleteLater()


def test_hidden_page_does_not_refresh_but_does_on_show(env, qapp):
    page = DashboardPage(viewmodel=DashboardViewModel(env.controller))  # nunca exibida
    env.tasks.set_completed(env.tasks.create_task("Fora da tela"), True)
    qapp.processEvents()
    assert page.viewmodel.header is None  # não recalculou escondida
    page.on_show()
    assert page.viewmodel.header.xp_total_text == "50 XP no total"
    page.deleteLater()


def test_notifier_emits_gain_and_level_up(env, qapp):
    notifier = get_xp_notifier()
    gains, ups = [], []
    notifier.xp_gained.connect(gains.append)
    notifier.level_up.connect(ups.append)
    try:
        env.tasks.set_completed(env.tasks.create_task("A"), True)
        assert len(gains) == 1 and ups == []
        env.tasks.set_completed(env.tasks.create_task("B"), True)  # 100 XP: nível 2
        assert len(gains) == 2 and len(ups) == 1
        assert ups[0].level_after == 2
        env.tasks.set_completed(env.tasks.create_task("C"), True)
        assert len(ups) == 1
    finally:
        notifier.xp_gained.disconnect(gains.append)
        notifier.level_up.disconnect(ups.append)


def test_toast_host_shows_stacks_and_dismisses(env, qapp):
    parent = QWidget()
    parent.resize(900, 600)
    parent.show()
    host = XpToastHost(parent)
    result = SimpleNamespace(
        xp_gained=50, awarded_events=1, activity_type="task_completed",
        title="Relatório", level_after=2,
    )
    host.show_xp(result)
    host.show_level_up(result)
    qapp.processEvents()
    assert len(host._toasts) == 2
    first, second = host._toasts
    assert first.title_label.text() == "+50 XP"
    assert second.title_label.text() == "Subiu de nível!"
    assert first.geometry().right() <= parent.width()      # dentro da janela
    assert first.geometry().bottom() < second.geometry().top()  # o mais novo fica no canto; o antigo sobe
    for toast in list(host._toasts):
        toast.dismiss()
    qapp.processEvents()
    assert host._toasts == []
    parent.deleteLater()


def test_toast_stack_is_capped(env, qapp):
    parent = QWidget()
    parent.resize(900, 600)
    parent.show()
    host = XpToastHost(parent)
    result = SimpleNamespace(xp_gained=10, awarded_events=1, activity_type="pomodoro_focus",
                             title=None, level_after=1)
    for _ in range(10):
        host.show_xp(result)
    qapp.processEvents()
    assert len(host._toasts) <= 4
    parent.deleteLater()


def test_charts_paint_with_data_empty_and_single_point(qapp):
    widget = DashboardChartsWidget()
    widget.resize(900, 320)
    widget.show()
    for labels, minutes in [
        (["Ter", "Qua", "Qui"], [10, 0, 30]),
        (["Seg"], [0]),                       # tudo zero -> estado vazio
        (["Seg"], [45]),                      # um ponto só
        ([], []),
    ]:
        widget.minutes_chart.set_data(labels, minutes, [f"{m} min" for m in minutes])
        widget.sessions_chart.set_data(labels, minutes, [str(m) for m in minutes])
        assert not widget.grab().isNull()
    widget.deleteLater()


def test_chart_hover_updates_index(qapp):
    chart = BarChart(__import__("PyQt6.QtGui", fromlist=["QColor"]).QColor("#8B5CF6"), "vazio")
    chart.resize(400, 220)
    chart.set_data(["a", "b", "c", "d"], [1, 2, 3, 4], ["1", "2", "3", "4"])
    assert chart._index_at(20) == 0
    assert chart._index_at(chart.width() - 20) == 3
    assert chart._index_at(2) == -1      # no padding, fora da área do gráfico
    assert chart._index_at(-50) == -1
    area = AreaChart(__import__("PyQt6.QtGui", fromlist=["QColor"]).QColor("#00F5FF"), "vazio")
    area.resize(400, 220)
    area.set_data([], [], [])
    assert area._index_at(100) == -1


def test_elided_label_cuts_long_text_and_keeps_full_text(qapp):
    label = ElidedLabel()
    label.resize(120, 24)
    label.set_full_text("Curso de Python Avançado com um nome extremamente longo")
    label.show()
    qapp.processEvents()
    assert label.text().endswith("…")
    assert label.full_text().startswith("Curso de Python")
    assert label.toolTip() == label.full_text()
    label.resize(900, 24)
    qapp.processEvents()
    assert label.text() == label.full_text()


def test_activity_descriptions():
    assert describe_activity("task_completed") == "Tarefa concluída"
    assert describe_activity("pomodoro_focus") == "Sessão de foco"
    assert describe_activity("course_lesson") == "Aula assistida"
    assert describe_activity("course_lesson", 3) == "3 aulas assistidas"
    assert describe_activity("x") == "Atividade"