"""
Catálogo de patentes e conquistas. Só dados: sem SQL e sem Qt.

Uma patente por nível (posição na tupla = nível). As conquistas são marcos
independentes; o XP de cada uma vem da raridade.
"""

from __future__ import annotations

from dataclasses import dataclass

PATENTES: tuple[str, ...] = (
    "Novato", "Iniciante", "Aluno", "Estudante", "Aprendiz",
    "Explorador", "Aspirante", "Discípulo", "Guerreiro", "Guerreiro de Aço",
    "Combatente de Elite", "Guerreiro Espartano", "Genin", "Chunin", "Jonin",
    "ANBU", "Samurai", "Ronin", "Mestre Samurai", "Shogun",
    "Sargento", "Subtenente", "Tenente", "Primeiro-Tenente", "Capitão",
    "Major", "Tenente-Coronel", "Coronel", "Comandante", "General",
    "Marechal", "Almirante", "Almirante de Frota", "Comandante Supremo", "Professor dos Generais",
    "Estrategista Supremo", "Conselheiro Imperial", "Embaixador", "Juiz Supremo", "Desembargador",
    "Chanceler", "Regente", "Mestre Sábio", "Professor de Aristóteles", "Professor de Platão",
    "Cavaleiro Imperial", "Guardião Real", "Duque", "Arquiduque", "Príncipe",
    "Rei", "Majestade", "Imperador", "Rei dos Caídos", "Rei dos Grandes",
    "Rei dos Exaltados", "Mutante", "Mutante Alfa", "Mutante Ômega", "Guerreiro Z",
    "Super Saiyajin", "Cavaleiro do Zodíaco", "Guardião Celestial", "Titã", "Grão-Mestre",
    "Alienígena Sábio", "Oráculo Ancestral", "Eremita Celestial", "Mago Implacável", "Mago Supremo",
    "Semi Deus", "Sábio Universal", "Arconte", "Divindade", "Soberano Celestial",
    "Aquele que Venceu a Si Mesmo", "O Mestre da Própria Alma", "O Iluminado",
    "O Escolhido dos Céus", "O Homem Mais Próximo de Deus",
)
MAX_LEVEL = len(PATENTES)


def patente_for_level(level: int) -> str:
    return PATENTES[max(1, min(int(level), MAX_LEVEL)) - 1]


def next_patente(level: int) -> str | None:
    return PATENTES[max(1, int(level))] if int(level) < MAX_LEVEL else None


# ----------------------------------------------------------------------
# Conquistas
# ----------------------------------------------------------------------
RARITY_XP: dict[str, int] = {
    "Comum": 50,
    "Incomum": 100,
    "Rara": 250,
    "Épica": 500,
    "Lendária": 1000,
    "Divino": 2000,
}

CATEGORY_TASKS = "Produtividade"
CATEGORY_FOCUS = "Foco"
CATEGORY_COURSES = "Conhecimento"


@dataclass(frozen=True)
class Achievement:
    id: str            # estável: é a chave gravada no banco, nunca renomear
    name: str
    category: str
    rarity: str
    target: int        # tarefas, horas de foco ou cursos, conforme a categoria

    @property
    def xp(self) -> int:
        return RARITY_XP[self.rarity]

    @property
    def unit(self) -> str:
        return {CATEGORY_TASKS: "tarefas", CATEGORY_FOCUS: "horas de foco",
                CATEGORY_COURSES: "cursos"}[self.category]

    @property
    def description(self) -> str:
        if self.category == CATEGORY_FOCUS:
            return f"Acumular {self.target} horas de foco"
        noun = "tarefa" if self.category == CATEGORY_TASKS else "curso"
        ending = "concluída" if self.category == CATEGORY_TASKS else "concluído"
        if self.target != 1:
            noun, ending = noun + "s", ending + "s"
        return f"{self.target} {noun} {ending}"


def _a(key: str, name: str, category: str, rarity: str, target: int) -> Achievement:
    return Achievement(key, name, category, rarity, target)


ACHIEVEMENTS: tuple[Achievement, ...] = (
    _a("tasks_1", "Primeiro Passo", CATEGORY_TASKS, "Comum", 1),
    _a("tasks_25", "Persistência", CATEGORY_TASKS, "Incomum", 25),
    _a("tasks_100", "Produtividade em Ascensão", CATEGORY_TASKS, "Rara", 100),
    _a("tasks_250", "Executor", CATEGORY_TASKS, "Épica", 250),
    _a("tasks_500", "Máquina de Produtividade", CATEGORY_TASKS, "Lendária", 500),
    _a("tasks_1000", "Lenda da Produtividade", CATEGORY_TASKS, "Divino", 1000),
    _a("focus_10h", "Primeiro Momento de Foco", CATEGORY_FOCUS, "Comum", 10),
    _a("focus_50h", "Mente Concentrada", CATEGORY_FOCUS, "Incomum", 50),
    _a("focus_100h", "Mestre da Montanha", CATEGORY_FOCUS, "Rara", 100),
    _a("focus_250h", "Guardião do Foco", CATEGORY_FOCUS, "Épica", 250),
    _a("focus_500h", "Senhor da Concentração", CATEGORY_FOCUS, "Lendária", 500),
    _a("courses_1", "Primeiro Conhecimento", CATEGORY_COURSES, "Comum", 1),
    _a("courses_5", "Aprendiz Dedicado", CATEGORY_COURSES, "Rara", 5),
    _a("courses_10", "Colecionador de Conhecimento", CATEGORY_COURSES, "Épica", 10),
    _a("courses_25", "Caçador de Certificados", CATEGORY_COURSES, "Divino", 25),
)