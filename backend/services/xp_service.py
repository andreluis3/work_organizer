"""
Serviço de XP — único lugar com as regras de pontuação e de nível.

- Valores de XP e fórmula de nível ficam nas constantes abaixo (fáceis de mudar).
- A concessão é idempotente: cada evento tem uma chave persistente única
  (activity_type + source_key) protegida por UNIQUE no banco.
- As concessões recebem a conexão da transação do chamador, para que a
  conclusão da atividade e o XP sejam gravados juntos (ou nenhum dos dois).
- Sem Qt aqui. A UI se inscreve com add_listener(); os listeners só são
  chamados DEPOIS do commit, via publish().
"""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from typing import Callable

from backend.database import xp_repository
from backend.database.xp_repository import (
    ACTIVITY_ACHIEVEMENT,
    ACTIVITY_COURSE_COMPLETED,
    ACTIVITY_COURSE_LESSON,
    ACTIVITY_POMODORO_FOCUS,
    ACTIVITY_TASK_COMPLETED,
)
from backend.services.xp_catalog import (
    ACHIEVEMENTS,
    CATEGORY_COURSES,
    CATEGORY_FOCUS,
    CATEGORY_TASKS,
    Achievement,
    patente_for_level,
)

logger = logging.getLogger(__name__)

# ----------------------------------------------------------------------
# Configuração (mude aqui)
# ----------------------------------------------------------------------
XP_TASK_COMPLETED = 50          # tarefa concluída
XP_POMODORO_FOCUS = 20          # bloco de foco concluído (pausa não pontua)
XP_COURSE_LESSON = 10           # cada aula de curso marcada como assistida
XP_GOAL_COMPLETED = 100         # reservado: ainda não há gatilho de meta concluída

LEVEL_BASE_XP = 100             # XP para sair do nível 1
LEVEL_STEP_XP = 50              # acréscimo de XP a cada nível


# ----------------------------------------------------------------------
# Níveis
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class LevelProgress:
    total_xp: int
    level: int
    xp_in_level: int
    xp_for_next_level: int

    @property
    def percent(self) -> float:
        if self.xp_for_next_level <= 0:
            return 0.0
        return (self.xp_in_level / self.xp_for_next_level) * 100.0

    @property
    def text(self) -> str:
        return f"{self.xp_in_level} / {self.xp_for_next_level} XP"


def xp_needed_for_level(level: int) -> int:
    """XP necessário para avançar DO nível `level` para o seguinte."""
    return LEVEL_BASE_XP + (max(1, int(level)) - 1) * LEVEL_STEP_XP


def level_progress(total_xp: int) -> LevelProgress:
    total = max(0, int(total_xp))
    level = 1
    remaining = total
    needed = xp_needed_for_level(level)
    while remaining >= needed:
        remaining -= needed
        level += 1
        needed = xp_needed_for_level(level)
    return LevelProgress(
        total_xp=total,
        level=level,
        xp_in_level=remaining,
        xp_for_next_level=needed,
    )


# ----------------------------------------------------------------------
# Resultado de uma concessão
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class XPGrantResult:
    activity_type: str
    xp_gained: int
    awarded_events: int
    total_xp: int
    level_before: int
    level_after: int
    title: str | None = None
    achievements: tuple[Achievement, ...] = ()
    # xp_gained é só o XP da atividade; o bônus das conquistas vem em reward_xp.

    @property
    def reward_xp(self) -> int:
        return sum(item.xp for item in self.achievements)

    @property
    def patente(self) -> str:
        return patente_for_level(self.level_after)

    @property
    def leveled_up(self) -> bool:
        return self.level_after > self.level_before

    @property
    def progress(self) -> LevelProgress:
        return level_progress(self.total_xp)


# ----------------------------------------------------------------------
# Serviço
# ----------------------------------------------------------------------
class XPService:
    def __init__(self, repository=xp_repository) -> None:
        self._repo = repository
        self._listeners: list[Callable[[XPGrantResult], None]] = []

    # ---- ciclo de vida ----

    def ensure_ready(self) -> None:
        self._repo.ensure_ready()
        if not self._repo.achievements_active():
            self._activate_achievements()

    def _activate_achievements(self) -> None:
        """Reconhecimento retroativo: desbloqueia sem pagar XP, uma única vez."""
        with self._repo.transaction() as conn:
            if self._repo.achievements_active(conn):
                return
            self._repo.backfill_completed_courses(conn)
            self._unlock(conn, reward=False)
            self._repo.mark_achievements_active(conn)

    # ---- listeners (UI se inscreve; chamados após o commit) ----

    def add_listener(self, callback: Callable[[XPGrantResult], None]) -> None:
        if callback not in self._listeners:
            self._listeners.append(callback)

    def remove_listener(self, callback: Callable[[XPGrantResult], None]) -> None:
        if callback in self._listeners:
            self._listeners.remove(callback)

    def publish(self, result: XPGrantResult | None) -> None:
        """Avisa os listeners. Chamar somente depois do commit da transação."""
        if result is None:
            return
        for callback in list(self._listeners):
            try:
                callback(result)
            except Exception:
                logger.exception("Listener de XP falhou.")

    # ---- consultas ----

    def get_progress(self) -> LevelProgress:
        self.ensure_ready()
        return level_progress(self._repo.fetch_profile()["total_xp"])

    def get_recent_activity(self, limit: int = 8) -> list[dict]:
        self.ensure_ready()
        return self._repo.fetch_recent_events(limit)

    def reconcile(self) -> LevelProgress:
        """Recalcula total e nível a partir do histórico de eventos."""
        self.ensure_ready()
        with self._repo.transaction() as conn:
            total = self._repo.sum_events_xp(conn)
            progress = level_progress(total)
            self._repo.set_profile(conn, progress.total_xp, progress.level)
        return progress

    # ---- concessões (dentro da transação do chamador) ----

    def grant_task_completion(
        self,
        conn: sqlite3.Connection,
        xp_uid: str | None,
        task_id: int | None,
        title: str | None,
        task_type: str | None = "task",
    ) -> XPGrantResult | None:
        # Cursos pontuam por aula assistida, não pela conclusão.
        if str(task_type or "task") == "course":
            return None
        if not xp_uid:
            logger.warning("Tarefa %s sem xp_uid: XP não concedido.", task_id)
            return None
        return self._grant_one(
            conn, ACTIVITY_TASK_COMPLETED, xp_uid, XP_TASK_COMPLETED, task_id, title
        )

    def grant_pomodoro_focus(
        self,
        conn: sqlite3.Connection,
        session_id: int,
        title: str | None = "Sessão de foco",
    ) -> XPGrantResult | None:
        return self._grant_one(
            conn,
            ACTIVITY_POMODORO_FOCUS,
            str(session_id),
            XP_POMODORO_FOCUS,
            int(session_id),
            title,
        )

    def grant_course_lessons(
        self,
        conn: sqlite3.Connection,
        xp_uid: str | None,
        task_id: int | None,
        title: str | None,
        completed_lessons: int,
        total_lessons: int | None = None,
    ) -> XPGrantResult | None:
        """Concede XP pelas aulas 1..completed_lessons que ainda não pontuaram.

        Cada aula tem a própria chave (uid-do-curso:número), então desmarcar e
        marcar de novo nunca paga duas vezes, e avançar várias aulas de uma vez
        paga só as novas.
        """
        if not xp_uid or XP_COURSE_LESSON <= 0:
            return None
        new_events = 0
        for lesson in range(1, max(0, int(completed_lessons)) + 1):
            event_id = self._repo.insert_event(
                conn,
                ACTIVITY_COURSE_LESSON,
                f"{xp_uid}:{lesson}",
                XP_COURSE_LESSON,
                task_id,
                f"Aula {lesson} · {title}" if title else f"Aula {lesson}",
            )
            if event_id is not None:
                new_events += 1
        completed_course = False
        if total_lessons and completed_lessons >= total_lessons:
            completed_course = self._repo.insert_event(
                conn, ACTIVITY_COURSE_COMPLETED, xp_uid, 0, task_id, title
            ) is not None
        if new_events == 0 and not completed_course:
            return None
        return self._apply_to_profile(
            conn, ACTIVITY_COURSE_LESSON, new_events * XP_COURSE_LESSON, new_events, title
        )

    def sync_achievements(self, conn: sqlite3.Connection) -> XPGrantResult | None:
        """Para atividades sem XP próprio (ex.: foco parcial, que soma horas)."""
        return self._apply_to_profile(conn, ACTIVITY_ACHIEVEMENT, 0, 0, None)

    # ---- internos ----

    def _grant_one(
        self,
        conn: sqlite3.Connection,
        activity_type: str,
        source_key: str,
        xp: int,
        source_id: int | None,
        title: str | None,
    ) -> XPGrantResult | None:
        if xp <= 0:
            return None
        event_id = self._repo.insert_event(
            conn, activity_type, source_key, xp, source_id, title
        )
        if event_id is None:
            return None  # evento já existia: sem XP duplicado
        return self._apply_to_profile(conn, activity_type, xp, 1, title)

    def _apply_to_profile(
        self,
        conn: sqlite3.Connection,
        activity_type: str,
        xp_total: int,
        events: int,
        title: str | None,
    ) -> XPGrantResult | None:
        unlocked = self._unlock(conn, reward=True)
        if not events and not unlocked:
            return None
        before = self._repo.get_total_xp(conn)
        after = before + xp_total + sum(item.xp for item in unlocked)
        level_before = level_progress(before).level
        level_after = level_progress(after).level
        self._repo.set_profile(conn, after, level_after)
        return XPGrantResult(
            activity_type=activity_type,
            xp_gained=xp_total,
            awarded_events=events,
            total_xp=after,
            level_before=level_before,
            level_after=level_after,
            title=title,
            achievements=unlocked,
        )

    def _unlock(self, conn: sqlite3.Connection, reward: bool) -> tuple[Achievement, ...]:
        # Antes do reconhecimento inicial nada paga: evita XP retroativo.
        if reward and not self._repo.achievements_active(conn):
            return ()
        metrics = self._repo.fetch_metrics(conn)
        current = {
            CATEGORY_TASKS: metrics["tasks"],
            CATEGORY_FOCUS: metrics["focus_minutes"] / 60,
            CATEGORY_COURSES: metrics["courses"],
        }
        unlocked = []
        for item in ACHIEVEMENTS:
            if current[item.category] < item.target:
                continue
            event_id = self._repo.insert_event(
                conn, ACTIVITY_ACHIEVEMENT, item.id,
                item.xp if reward else 0, None, item.name,
            )
            if event_id is not None:
                unlocked.append(item)
        return tuple(unlocked)


# Instância compartilhada (os listeners precisam ser os mesmos em todo o app).
_default_service: XPService | None = None


def get_xp_service() -> XPService:
    global _default_service
    if _default_service is None:
        _default_service = XPService()
    return _default_service