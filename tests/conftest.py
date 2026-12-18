"""Configuração comum dos testes da tela Focus.

Rodar da raiz do projeto:  python -m pytest tests -q
Os testes são headless: Qt em modo offscreen e pygame com driver de áudio "dummy".
"""
from __future__ import annotations

import os
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest

from backend.database import pomodoro_repository as repo_module
from backend.database.pomodoro_repository import PomodoroRepository


class FakeClock:
    """Relógio monotônico controlável: o teste decide quanto tempo passou."""

    def __init__(self, start: float = 1000.0) -> None:
        self.value = start

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


class FakeWallClock:
    def __init__(self, start: datetime | None = None) -> None:
        self.value = start or datetime(2026, 12, 9, 9, 0, 0)

    def __call__(self) -> datetime:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += timedelta(seconds=seconds)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def wall() -> FakeWallClock:
    return FakeWallClock()


@pytest.fixture(autouse=True)
def banco_isolado(tmp_path, monkeypatch):
    """Trava de segurança: nenhum teste pode tocar no organizador.db real."""
    monkeypatch.setenv("WORK_ORGANIZER_DB", str(tmp_path / "isolado.db"))


@pytest.fixture
def sem_conquistas(monkeypatch):
    """Para testar as regras base de XP sem o bônus das conquistas."""
    from backend.services import xp_service

    monkeypatch.setattr(xp_service, "ACHIEVEMENTS", ())


@pytest.fixture
def db_path(tmp_path, monkeypatch) -> Path:
    """Banco SQLite temporário com a tabela `pomodoro`, ligado ao repositório."""
    path = tmp_path / "focus_test.db"
    conn = sqlite3.connect(path)
    conn.execute(
        """
        CREATE TABLE pomodoro (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tarefa_id INTEGER,
            inicio TIMESTAMP,
            fim TIMESTAMP,
            duracao_min INTEGER,
            observacao TEXT
        )
        """
    )
    conn.commit()
    conn.close()
    monkeypatch.setattr(repo_module, "conectar", lambda: sqlite3.connect(path))
    return path


@pytest.fixture
def repository(db_path) -> PomodoroRepository:
    return PomodoroRepository()


def rows(db_path: Path) -> list[tuple]:
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(
            "SELECT duracao_min, observacao FROM pomodoro ORDER BY id"
        ).fetchall()
    finally:
        conn.close()