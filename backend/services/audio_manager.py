from __future__ import annotations

import time
from enum import Enum
from pathlib import Path

import pygame


class SoundEvent(Enum):
    """Eventos do Focus Time que têm som. Quem decide QUANDO tocar é a ViewModel."""

    START = "start"                        # iniciar foco (manual ou vindo de uma pausa)
    RESUME = "resume"                      # retomar uma sessão pausada
    PAUSE = "pause"                        # pausar manualmente
    FOCUS_COMPLETE = "focus_complete"      # foco concluído (→ pausa curta, ou fim no Foco Livre)
    LONG_BREAK = "long_break"              # foco concluído → pausa longa
    POMODORO_COMPLETE = "pomodoro_complete"  # conjunto Pomodoro inteiro concluído
    FINISH_EARLY = "finish_early"          # Finalizar antes da hora


class AudioManager:
    """Toca os efeitos sonoros do Focus Time.

    Usa pygame.mixer. Os arquivos ficam em assets/audio/normalized/ (cópias
    com nível equalizado, cauda cortada e fade-out; os originais em
    assets/audio/ ficam intactos e servem de reserva se a cópia faltar).

    Garantias:
    - um único canal: um som novo interrompe o anterior (nunca sobrepõe);
    - o mesmo evento repetido em poucos milissegundos é ignorado;
    - desativado (`set_enabled(False)`), nada toca;
    - sem dispositivo de áudio, tudo vira no-op em vez de derrubar a tela.

    Responsabilidade única: carregar e reproduzir sons de evento.
    Nenhuma lógica de estado do timer, nenhum PyQt aqui.
    """

    # Este arquivo está em backend/services/audio_manager.py.
    # backend/services -> backend -> raiz do projeto -> assets/audio
    _AUDIO_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "audio"
    _NORMALIZED_DIR = _AUDIO_DIR / "normalized"

    # chave -> (arquivo normalizado, arquivo original de reserva)
    _FILES: dict[str, tuple[str, str]] = {
        "start": ("start.wav", "start.mp3"),
        "note": ("pianonote.wav", "pianonote.mp3"),
        "stop": ("pianostop.wav", "pianostop.mp3"),
        "pause": ("pause_sond.wav", "pause_sond.mp3"),
    }

    # Evento -> sequência de sons. Sequências de 2 usam a fila do canal
    # (o segundo começa quando o primeiro termina, sem sobrepor).
    _SEQUENCES: dict[SoundEvent, tuple[str, ...]] = {
        SoundEvent.START: ("start",),
        SoundEvent.RESUME: ("note",),
        SoundEvent.PAUSE: ("pause",),
        SoundEvent.FOCUS_COMPLETE: ("stop",),
        SoundEvent.LONG_BREAK: ("stop", "note"),
        SoundEvent.POMODORO_COMPLETE: ("start", "stop"),
        SoundEvent.FINISH_EARLY: ("stop",),
    }

    MASTER_VOLUME = 0.85
    # Mesmo evento dentro desta janela é tratado como repetição acidental.
    _DEBOUNCE_SECONDS = 0.35

    def __init__(self, enabled: bool = True) -> None:
        self._enabled = enabled
        self._available = False
        self._sounds: dict[str, pygame.mixer.Sound | None] = {}
        self._channel: pygame.mixer.Channel | None = None
        self._last_event: SoundEvent | None = None
        self._last_event_at = 0.0

        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            self._channel = pygame.mixer.Channel(0)
            self._available = True
        except pygame.error as exc:
            print(f"[AudioManager] Áudio indisponível, sons desativados: {exc}")
            return

        self._load_all()

    # ---- configuração ----

    @property
    def enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        if not enabled:
            self.stop_all()

    # ---- carregamento ----

    def _load_all(self) -> None:
        for key, (normalized_name, original_name) in self._FILES.items():
            self._sounds[key] = self._load(normalized_name, original_name)

    def _load(self, normalized_name: str, original_name: str) -> pygame.mixer.Sound | None:
        for path in (self._NORMALIZED_DIR / normalized_name, self._AUDIO_DIR / original_name):
            if not path.exists():
                continue
            try:
                sound = pygame.mixer.Sound(str(path))
                sound.set_volume(self.MASTER_VOLUME)
                return sound
            except pygame.error as exc:
                print(f"[AudioManager] Erro ao carregar '{path.name}': {exc}")
        print(f"[AudioManager] Áudio não encontrado: {normalized_name} / {original_name}")
        return None

    # ---- reprodução ----

    def play(self, event: SoundEvent) -> None:
        if not (self._enabled and self._available) or self._channel is None:
            return

        now = time.monotonic()
        if event is self._last_event and now - self._last_event_at < self._DEBOUNCE_SECONDS:
            return
        self._last_event, self._last_event_at = event, now

        sequence = [self._sounds.get(key) for key in self._SEQUENCES[event]]
        sequence = [sound for sound in sequence if sound is not None]
        if not sequence:
            return

        try:
            self._channel.stop()
            self._channel.play(sequence[0])
            for follow_up in sequence[1:]:
                self._channel.queue(follow_up)
        except pygame.error as exc:
            print(f"[AudioManager] Erro ao reproduzir '{event.value}': {exc}")

    def stop_all(self) -> None:
        """Para qualquer som em reprodução no mixer."""
        if not self._available:
            return
        try:
            pygame.mixer.stop()
        except pygame.error:
            pass