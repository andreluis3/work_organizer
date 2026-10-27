"""Barra de formatação compacta do editor de Notes.

Todos os botões chamam ações reais do `NotesEditor`. Os botões não roubam o
foco do editor (NoFocus), para a seleção de texto permanecer ativa.
"""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from frontend.pyqt_ui.widgets.notes.notes_editor import NotesEditor


class NotesToolbar(QFrame):
    def __init__(self, editor: NotesEditor, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("notesToolbar")
        self._editor = editor
        self._buttons: dict[str, QPushButton] = {}

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 5, 12, 5)
        layout.setSpacing(2)

        self._add("undo", "\u21B6", "Desfazer (Ctrl+Z)", editor.undo, layout, glyph="symbol")
        self._add("redo", "\u21B7", "Refazer (Ctrl+Y)", editor.redo, layout, glyph="symbol")
        self._separator(layout)
        self._add("bold", "B", "Negrito (Ctrl+B)", editor.toggle_bold, layout, glyph="bold", checkable=True)
        self._add("italic", "I", "Itálico (Ctrl+I)", editor.toggle_italic, layout, glyph="italic", checkable=True)
        self._separator(layout)
        self._add("bullet", "\u2022\u2261", "Lista com marcadores", lambda: editor.toggle_list("bullet"), layout, checkable=True)
        self._add("number", "1.", "Lista numerada", lambda: editor.toggle_list("number"), layout, checkable=True)
        self._add("check", "\u2611", "Checklist", lambda: editor.toggle_list("check"), layout, glyph="symbol", checkable=True)
        self._separator(layout)
        self._add("h1", "H1", "Título grande", lambda: editor.set_heading(1), layout, checkable=True)
        self._add("h2", "H2", "Título médio", lambda: editor.set_heading(2), layout, checkable=True)
        self._add("h3", "H3", "Título pequeno", lambda: editor.set_heading(3), layout, checkable=True)
        self._separator(layout)
        self._add("link", "Link", "Inserir link (Ctrl+K)", editor.toggle_link, layout, checkable=True, wide=True)
        self._add(
            "code",
            "</>",
            "Código: inline com texto selecionado, bloco sem seleção (Ctrl+Shift+C)",
            editor.toggle_code,
            layout,
            glyph="mono",
            checkable=True,
        )

        layout.addStretch(1)
        hint = QLabel("Digite / para comandos")
        hint.setObjectName("toolbarHint")
        layout.addWidget(hint)

        self._buttons["undo"].setEnabled(False)
        self._buttons["redo"].setEnabled(False)
        editor.undoAvailable.connect(self._buttons["undo"].setEnabled)
        editor.redoAvailable.connect(self._buttons["redo"].setEnabled)
        editor.format_state_changed.connect(self.refresh)
        self.refresh()

    def set_editing_enabled(self, enabled: bool) -> None:
        for key, button in self._buttons.items():
            if key in ("undo", "redo"):
                button.setEnabled(enabled and (self._editor.document().isUndoAvailable() if key == "undo" else self._editor.document().isRedoAvailable()))
            else:
                button.setEnabled(enabled)

    def refresh(self) -> None:
        state = self._editor.format_state()
        checked = {
            "bold": state["bold"],
            "italic": state["italic"],
            "link": state["link"],
            "code": state["code"] or state["code_block"],
            "h1": state["heading"] == 1,
            "h2": state["heading"] == 2,
            "h3": state["heading"] == 3,
            "bullet": state["list"] == "bullet",
            "number": state["list"] == "number",
            "check": state["list"] == "check",
        }
        for key, value in checked.items():
            self._buttons[key].setChecked(bool(value))

    # ------------------------------------------------------------------

    def _add(
        self,
        key: str,
        text: str,
        tooltip: str,
        callback: Callable[[], None],
        layout: QHBoxLayout,
        *,
        glyph: str = "text",
        checkable: bool = False,
        wide: bool = False,
    ) -> None:
        button = QPushButton(text)
        button.setObjectName("toolbarButton")
        button.setProperty("glyph", glyph)
        button.setToolTip(tooltip)
        button.setCheckable(checkable)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFixedHeight(28)
        button.setMinimumWidth(44 if wide else 30)
        button.clicked.connect(lambda _checked=False: callback())
        layout.addWidget(button)
        self._buttons[key] = button

    @staticmethod
    def _separator(layout: QHBoxLayout) -> None:
        line = QWidget()
        line.setObjectName("toolbarSeparator")
        line.setFixedSize(1, 16)
        layout.addSpacing(4)
        layout.addWidget(line)
        layout.addSpacing(4)