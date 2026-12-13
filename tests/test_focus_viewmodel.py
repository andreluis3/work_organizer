from __future__ import annotations

import json

import pytest
from PyQt6.QtCore import QCoreApplication

from backend.controllers.pomodoro_controller import PomodoroController
from backend.database.pomodoro_repository import OBS_SESSAO_COMPLETA, OBS_SESSAO_PARCIAL
from backend.services.audio_manager import SoundEvent
from backend.services.pomodoro_service import FocusState, PomodoroService
from frontend.app_state import AppState
from frontend.config.settings import SettingsStore
from frontend.pyqt_ui.viewmodels.focus_viewmodel import FocusViewModel
from tests.conftest import rows


@pytest.fixture(scope="module")
def qapp():
    return QCoreApplication.instance() or QCoreApplication([])


class FakeAudio:
    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self.events: list[SoundEvent] = []

    def play(self, event: SoundEvent) -> None:
        if self.enabled:
            self.events.append(event)

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled

    def stop_all(self) -> None:
        pass


@pytest.fixture
def vm(qapp, repository, clock, wall):
    service = PomodoroService(repository=repository, clock=clock, now=wall)
    return FocusViewModel(PomodoroController(service), audio=FakeAudio())


def passar(vm, clock, wall, seconds: float, step: float = 0.25) -> None:
    """Deixa o tempo passar, chamando o tick da ViewModel como o QTimer faria."""
    elapsed = 0.0
    while elapsed < seconds - 1e-9 and vm.get_current_state().state is FocusState.RUNNING:
        clock.advance(step); wall.advance(step)
        elapsed += step
        vm._on_tick()


def captura(signal) -> list:
    got: list = []
    signal.connect(lambda *a: got.append(a[0] if a else None))
    return got


# ---------------------------------------------------------------- Foco Livre

def test_foco_livre_inicia_pausa_retoma_e_toca_os_sons_certos(vm, clock, wall):
    vm.set_free_minutes(30)
    assert vm.get_current_state().remaining_seconds == 1800     # prévia no relógio parado

    vm.handle_primary_action()
    assert vm.get_current_state().is_running and vm._timer.isActive()
    passar(vm, clock, wall, 10)
    vm.handle_primary_action()                                   # pausa
    assert vm.get_current_state().is_paused and not vm._timer.isActive()
    vm.handle_primary_action()                                   # retoma
    assert vm.get_current_state().is_running
    assert vm._audio.events == [SoundEvent.START, SoundEvent.PAUSE, SoundEvent.RESUME]


def test_signal_so_dispara_quando_o_segundo_muda(vm, clock, wall):
    estados = captura(vm.view_state_changed)
    vm.handle_primary_action()
    n0 = len(estados)
    passar(vm, clock, wall, 3)                    # 12 ticks de 250 ms = 3 mudanças de segundo
    assert len(estados) - n0 == 3


def test_conclusao_no_foco_livre(vm, clock, wall, db_path):
    gravados = captura(vm.focus_session_recorded)
    vm.set_free_minutes(1)
    vm.handle_primary_action()
    passar(vm, clock, wall, 70)
    assert vm.get_current_state().is_stopped
    assert not vm._timer.isActive()
    assert gravados == [1]
    assert rows(db_path) == [(1, OBS_SESSAO_COMPLETA)]
    assert vm._audio.events[-1] is SoundEvent.FOCUS_COMPLETE


# ---------------------------------------------------------------- Finalizar / Reset

def test_finalizar_grava_parcial_e_reseta_o_conjunto(vm, clock, wall, db_path):
    gravados = captura(vm.focus_session_recorded)
    vm.set_pomodoro_enabled(True)
    vm.update_pomodoro_config(25, 5, 15, 4)
    vm.handle_primary_action()
    passar(vm, clock, wall, 8 * 60)
    vm.finish_session()

    assert vm.get_current_state().is_stopped and not vm._timer.isActive()
    assert rows(db_path) == [(8, OBS_SESSAO_PARCIAL)]
    assert gravados == [8]
    snap = vm.get_pomodoro_state()
    assert snap.enabled and snap.current_cycle == 1 and snap.is_focus_phase
    assert vm._audio.events[-1] is SoundEvent.FINISH_EARLY


def test_finalizar_nao_faz_nada_durante_pausa_de_descanso(vm, clock, wall, db_path):
    vm.set_pomodoro_enabled(True)
    vm.update_pomodoro_config(1, 5, 15, 4)
    vm.handle_primary_action()
    passar(vm, clock, wall, 61)                   # foco acaba -> pausa curta começa sozinha
    state = vm.get_current_state()
    assert state.is_running and not state.is_focus_session and not state.can_finish
    vm.finish_session()
    assert vm.get_current_state().is_running      # intacta
    assert rows(db_path) == [(1, OBS_SESSAO_COMPLETA)]


def test_reset_descarta_sem_gravar_e_sem_som(vm, clock, wall, db_path):
    vm.set_free_minutes(40)
    vm.handle_primary_action()
    passar(vm, clock, wall, 5 * 60)
    n = len(vm._audio.events)
    vm.reset_session()
    assert vm.get_current_state().is_stopped
    assert vm.get_current_state().remaining_seconds == 40 * 60
    assert rows(db_path) == []
    assert len(vm._audio.events) == n


# ---------------------------------------------------------------- Pomodoro completo

def test_conjunto_pomodoro_completo_com_pausa_longa_e_sons(vm, clock, wall, db_path):
    concluido = captura(vm.pomodoro_completed)
    vm.set_pomodoro_enabled(True)
    vm.update_pomodoro_config(1, 1, 2, 2)         # foco 1, curta 1, longa 2, 2 ciclos
    vm.handle_primary_action()

    fases = []
    for _ in range(20):
        passar(vm, clock, wall, 130)
        snap = vm.get_pomodoro_state()
        fases.append(snap.phase_title)
        if concluido:
            break

    assert concluido == [None]
    # F1 -> pausa curta -> F2 -> pausa longa -> fim: só os 2 focos são gravados
    assert rows(db_path) == [(1, OBS_SESSAO_COMPLETA), (1, OBS_SESSAO_COMPLETA)]
    assert vm._audio.events == [
        SoundEvent.START,             # iniciar foco 1
        SoundEvent.FOCUS_COMPLETE,    # foco 1 -> pausa curta
        SoundEvent.START,             # pausa curta -> foco 2
        SoundEvent.LONG_BREAK,        # foco 2 -> pausa longa
        SoundEvent.POMODORO_COMPLETE,  # conjunto concluído
    ]
    assert vm.get_current_state().is_stopped and not vm._timer.isActive()
    assert vm.get_pomodoro_state().current_cycle == 1


def test_trocar_de_modo_durante_sessao_e_ignorado(vm):
    vm.handle_primary_action()
    estados = captura(vm.pomodoro_state_changed)
    vm.set_pomodoro_enabled(True)
    assert not vm.get_pomodoro_state().enabled
    assert len(estados) == 1                       # re-sincroniza a UI com o estado real


# ---------------------------------------------------------------- suspensão

def test_suspensao_pausa_sozinha_e_avisa(vm, clock, wall, db_path):
    avisos = captura(vm.session_interrupted)
    vm.set_free_minutes(25)
    vm.handle_primary_action()
    passar(vm, clock, wall, 30)
    clock.advance(6 * 3600); wall.advance(6 * 3600)          # sistema suspenso
    vm._on_tick()

    state = vm.get_current_state()
    assert state.is_paused and state.suspended
    assert state.remaining_seconds == 25 * 60 - 30
    assert not vm._timer.isActive()
    assert len(avisos) == 1
    assert rows(db_path) == []


# ---------------------------------------------------------------- som

def test_preferencia_de_som_e_persistida_sem_perder_tema(qapp, repository, clock, wall, tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"theme": "light", "accent": "green"}), encoding="utf-8")
    store, app_state = SettingsStore(path), AppState(theme="light")
    service = PomodoroService(repository=repository, clock=clock, now=wall)
    vm = FocusViewModel(PomodoroController(service), settings_store=store, app_state=app_state, audio=FakeAudio())
    mudancas = captura(vm.sound_enabled_changed)

    vm.set_sound_enabled(False)
    assert app_state.sound_enabled is False and mudancas == [False]
    salvo = store.load()
    assert (salvo.theme, salvo.accent, salvo.sound_enabled) == ("light", "green", False)

    vm.handle_primary_action()
    assert vm._audio.events == []                  # mudo: nada toca


def test_som_inicial_vem_do_app_state(qapp, repository, clock, wall):
    service = PomodoroService(repository=repository, clock=clock, now=wall)
    vm = FocusViewModel(PomodoroController(service), app_state=AppState(sound_enabled=False))
    assert vm.sound_enabled is False