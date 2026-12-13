from __future__ import annotations

import time

import pytest

from backend.services.audio_manager import AudioManager, SoundEvent


@pytest.fixture
def audio():
    return AudioManager(enabled=True)


class _Spy:
    """Registra o que o canal do pygame recebeu, sem precisar de placa de som."""

    def __init__(self, audio: AudioManager) -> None:
        self.calls: list[tuple[str, str]] = []
        channel = audio._channel
        names = {id(sound): key for key, sound in audio._sounds.items()}
        original_play, original_queue, original_stop = channel.play, channel.queue, channel.stop
        self._names = names
        self._channel = channel
        self._patch = (channel, original_play, original_queue, original_stop)

        class Wrapper:
            def __init__(w, ch): w._ch = ch
            def play(w, sound): self.calls.append(("play", names.get(id(sound), "?"))); return w._ch.play(sound)
            def queue(w, sound): self.calls.append(("queue", names.get(id(sound), "?"))); return w._ch.queue(sound)
            def stop(w): self.calls.append(("stop", "")); return w._ch.stop()
        audio._channel = Wrapper(channel)


def test_arquivos_normalizados_sao_carregados(audio):
    assert set(audio._sounds) == {"start", "note", "stop", "pause"}
    assert all(sound is not None for sound in audio._sounds.values())


def test_um_som_interrompe_o_anterior_em_vez_de_sobrepor(audio):
    spy = _Spy(audio)
    audio.play(SoundEvent.START)
    audio.play(SoundEvent.PAUSE)
    assert spy.calls == [("stop", ""), ("play", "start"), ("stop", ""), ("play", "pause")]


def test_sequencias_usam_a_fila_do_canal(audio):
    spy = _Spy(audio)
    audio.play(SoundEvent.LONG_BREAK)
    assert spy.calls == [("stop", ""), ("play", "stop"), ("queue", "note")]
    audio.play(SoundEvent.POMODORO_COMPLETE)
    assert spy.calls[-3:] == [("stop", ""), ("play", "start"), ("queue", "stop")]


def test_mesmo_evento_repetido_rapido_e_ignorado(audio):
    spy = _Spy(audio)
    audio.play(SoundEvent.RESUME)
    audio.play(SoundEvent.RESUME)
    assert spy.calls.count(("play", "note")) == 1
    time.sleep(AudioManager._DEBOUNCE_SECONDS + 0.05)
    audio.play(SoundEvent.RESUME)
    assert spy.calls.count(("play", "note")) == 2


def test_desativado_nao_toca_nada_e_para_o_que_estava_tocando(audio):
    spy = _Spy(audio)
    audio.set_enabled(False)
    audio.play(SoundEvent.START)
    assert spy.calls == []
    audio.set_enabled(True)
    audio.play(SoundEvent.START)
    assert ("play", "start") in spy.calls


def test_sem_dispositivo_de_audio_vira_no_op(monkeypatch):
    import pygame

    def broken_init(*args, **kwargs):
        raise pygame.error("sem dispositivo")

    monkeypatch.setattr(pygame.mixer, "get_init", lambda: None)
    monkeypatch.setattr(pygame.mixer, "init", broken_init)
    quiet = AudioManager(enabled=True)
    quiet.play(SoundEvent.START)   # não pode levantar exceção
    quiet.stop_all()
    quiet.set_enabled(False)