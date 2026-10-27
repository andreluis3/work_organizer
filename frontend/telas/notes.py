"""Página de Notes: sidebar + editor de documento (rich text).

O editor mostra o texto já formatado (títulos, listas, checklists) e continua
gravando Markdown simples no banco. O salvamento é automático (debounce) e o
botão/atalho de salvar manual continua disponível.
"""

from __future__ import annotations

import inspect

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from frontend.pyqt_ui.pages.base_page import BasePage
from frontend.pyqt_ui.viewmodels.notes_viewmodel import NoteContent, NotesViewModel
from frontend.pyqt_ui.widgets.notes.notes_editor import NotesEditor
from frontend.pyqt_ui.widgets.notes.notes_sidebar import NotesSidebar
from frontend.pyqt_ui.widgets.notes.notes_toolbar import NotesToolbar

AUTOSAVE_DELAY_MS = 1200


class NotesPage(BasePage):
    title = "Notas"

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self._loading = False
        self._dirty = False
        self._saving = False
        self._auto_save = False
        self._save_level: str | None = None
        self._loaded_id: int | None = None

        self._autosave_timer = QTimer(self)
        self._autosave_timer.setSingleShot(True)
        self._autosave_timer.setInterval(AUTOSAVE_DELAY_MS)
        self._autosave_timer.timeout.connect(self._autosave)

        self.viewmodel = NotesViewModel()
        self.viewmodel.notes_list_changed.connect(self._on_notes_list_changed)
        self.viewmodel.note_loaded.connect(self._on_note_loaded)
        self.viewmodel.tags_changed.connect(self._on_tags_changed)
        self.viewmodel.insight_changed.connect(self._on_insight_changed)
        self.viewmodel.status_changed.connect(self._on_status_changed)

        self._build_ui()
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self._save_note)

    # ------------------------------------------------------------------
    # Construção da UI
    # ------------------------------------------------------------------

    def _viewmodel_supports_templates(self) -> bool:
        """Só oferece modelos se `create_note` aceitar o nome do modelo."""
        try:
            params = inspect.signature(self.viewmodel.create_note).parameters
        except (TypeError, ValueError):
            return False
        return len([p for p in params.values() if p.kind in (p.POSITIONAL_OR_KEYWORD, p.POSITIONAL_ONLY)]) >= 1

    def _build_ui(self) -> None:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        self.sidebar = NotesSidebar(templates_enabled=self._viewmodel_supports_templates())
        self.sidebar.search_changed.connect(self._on_search_changed)
        self.sidebar.new_note_requested.connect(self._on_new_note)
        self.sidebar.new_note_with_template.connect(self._on_new_note_with_template)
        self.sidebar.note_selected.connect(self._on_note_selected)
        self.sidebar.pin_toggled.connect(self.viewmodel.toggle_pin)
        row.addWidget(self.sidebar)

        editor_panel = QWidget()
        editor_panel.setObjectName("notesEditorPanel")
        editor_layout = QVBoxLayout(editor_panel)
        editor_layout.setContentsMargins(40, 16, 40, 14)
        editor_layout.setSpacing(0)

        # Barra superior: indicador de salvamento + menu de ações da nota
        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(8)
        top_row.addStretch(1)

        self.status_label = QLabel("Pronto")
        self.status_label.setObjectName("notesStatusLabel")
        self.status_label.setProperty("level", "info")
        top_row.addWidget(self.status_label)

        self.more_button = QToolButton()
        self.more_button.setObjectName("notesMoreButton")
        self.more_button.setText("\u22EF")
        self.more_button.setToolTip("Ações da nota")
        self.more_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.more_button.setCursor(Qt.CursorShape.PointingHandCursor)
        menu = QMenu(self.more_button)
        save_action = menu.addAction("Salvar agora   Ctrl+S")
        save_action.triggered.connect(self._save_note)
        menu.addSeparator()
        delete_action = menu.addAction("Excluir nota…")
        delete_action.triggered.connect(self._confirm_delete)
        self.more_button.setMenu(menu)
        top_row.addWidget(self.more_button)
        editor_layout.addLayout(top_row)
        editor_layout.addSpacing(10)

        # Título e metadados
        self.title_input = QLineEdit()
        self.title_input.setObjectName("noteTitleInput")
        self.title_input.setPlaceholderText("Sem título")
        self.title_input.textEdited.connect(self._mark_dirty)
        self.title_input.returnPressed.connect(lambda: self.editor.setFocus())
        editor_layout.addWidget(self.title_input)

        self.meta_label = QLabel("")
        self.meta_label.setObjectName("noteMetaLabel")
        editor_layout.addWidget(self.meta_label)
        editor_layout.addSpacing(14)

        # Editor + barra de formatação
        self.editor = NotesEditor()
        self.editor.content_changed.connect(self.viewmodel.process_text)
        self.editor.edited.connect(self._mark_dirty)

        self.toolbar = NotesToolbar(self.editor)
        editor_layout.addWidget(self.toolbar)
        editor_layout.addSpacing(10)
        editor_layout.addWidget(self.editor, stretch=1)

        # Rodapé: tags sugeridas, insight e atalho de salvar
        self.insight_label = QLabel("")
        self.insight_label.setObjectName("notesInsightLabel")
        self.insight_label.setWordWrap(True)
        self.insight_label.setVisible(False)
        editor_layout.addSpacing(8)
        editor_layout.addWidget(self.insight_label)

        divider = QWidget()
        divider.setObjectName("notesFooterDivider")
        divider.setFixedHeight(1)
        editor_layout.addSpacing(10)
        editor_layout.addWidget(divider)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 10, 0, 0)
        footer.setSpacing(8)
        self.tags_label = QLabel("Tags sugeridas:")
        self.tags_label.setObjectName("notesTagsLabel")
        footer.addWidget(self.tags_label)

        self._tags_layout = QHBoxLayout()
        self._tags_layout.setSpacing(6)
        footer.addLayout(self._tags_layout)
        footer.addStretch(1)

        hint = QLabel("Ctrl+S para salvar")
        hint.setObjectName("notesFooterHint")
        footer.addWidget(hint)
        editor_layout.addLayout(footer)

        row.addWidget(editor_panel, stretch=1)

        container = QWidget()
        container.setObjectName("notesWorkspace")
        container.setLayout(row)
        self.add_content_widget(container)
        self._set_editing_enabled(False)

    # ------------------------------------------------------------------
    # Ciclo de vida
    # ------------------------------------------------------------------

    def on_show(self) -> None:
        super().on_show()
        self.viewmodel.initialize()

    def hideEvent(self, event) -> None:
        self._flush()
        super().hideEvent(event)

    # ------------------------------------------------------------------
    # Slots do viewmodel
    # ------------------------------------------------------------------

    def _on_notes_list_changed(self) -> None:
        self.sidebar.set_items(self.viewmodel.notes)
        self.sidebar.set_active_note(self.viewmodel.current_note_id)
        self._update_meta(self.viewmodel.current_note_id)

    def _on_note_loaded(self, content: NoteContent) -> None:
        # Se o viewmodel reemitir a nota logo após salvar, não recarrega o
        # editor (isso moveria o cursor enquanto a pessoa digita).
        if self._saving and content.id == self._loaded_id and content.id is not None:
            return

        self._loading = True
        try:
            self._autosave_timer.stop()
            self._dirty = False
            self._loaded_id = content.id
            self.title_input.setText(content.title)
            self.editor.set_content(content.content)
            self.sidebar.set_active_note(content.id)
            self._set_editing_enabled(content.id is not None)
            self._update_meta(content.id)
            if content.id is not None:
                self._set_status("info", "Pronto")
            else:
                self._set_status("info", "Nenhuma nota selecionada")
        finally:
            self._loading = False

    def _on_tags_changed(self, tags: list[str]) -> None:
        while self._tags_layout.count():
            entry = self._tags_layout.takeAt(0)
            widget = entry.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        if not tags:
            empty = QLabel("nenhuma")
            empty.setObjectName("notesFooterHint")
            self._tags_layout.addWidget(empty)
            return
        for tag in tags:
            chip = QLabel(tag)
            chip.setObjectName("noteTag")
            self._tags_layout.addWidget(chip)

    def _on_insight_changed(self, insight) -> None:
        text = str(insight or "")
        self.insight_label.setText(text)
        self.insight_label.setVisible(bool(text))

    def _on_status_changed(self, level: str, message: str) -> None:
        if self._saving:
            self._save_level = level
            if level == "success" and self._auto_save:
                message = "Salvo automaticamente"
        self._set_status(level, message)

    # ------------------------------------------------------------------
    # Ações da pessoa
    # ------------------------------------------------------------------

    def _on_search_changed(self, text: str) -> None:
        self.viewmodel.refresh_notes(text)

    def _on_new_note(self) -> None:
        self._flush()
        self.viewmodel.create_note()

    def _on_new_note_with_template(self, name: str) -> None:
        self._flush()
        self.viewmodel.create_note(name)

    def _on_note_selected(self, note_id: int) -> None:
        if note_id == self.viewmodel.current_note_id:
            return
        self._flush()
        self.viewmodel.load_note(note_id)

    def _save_note(self) -> None:
        self._persist(auto=False)

    def _confirm_delete(self) -> None:
        if self.viewmodel.current_note_id is None:
            return
        name = self.title_input.text().strip() or "Sem título"
        answer = QMessageBox.question(
            self,
            "Excluir nota",
            f"Excluir a nota “{name}”?\nEsta ação não pode ser desfeita.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._autosave_timer.stop()
        self._dirty = False
        self.viewmodel.delete_current_note()

    # ------------------------------------------------------------------
    # Salvamento
    # ------------------------------------------------------------------

    def _mark_dirty(self, *_args) -> None:
        if self._loading or self.viewmodel.current_note_id is None:
            return
        self._dirty = True
        self._set_status("pending", "Alterações não salvas")
        self._autosave_timer.start()

    def _autosave(self) -> None:
        self._persist(auto=True)

    def _flush(self) -> None:
        """Grava imediatamente se houver alterações pendentes."""
        if self._dirty:
            self._persist(auto=True)

    def _persist(self, auto: bool) -> None:
        if self.viewmodel.current_note_id is None:
            return
        self._autosave_timer.stop()
        self._saving = True
        self._auto_save = auto
        self._save_level = None
        try:
            self.viewmodel.save_note(self.title_input.text(), self.editor.get_content())
            failed = self._save_level not in (None, "success")
            self._dirty = failed
        except Exception as exc:  # falha de banco não pode derrubar a tela
            self._dirty = True
            self._set_status("warning", f"Falha ao salvar: {exc}")
        finally:
            self._saving = False

    # ------------------------------------------------------------------
    # Helpers visuais
    # ------------------------------------------------------------------

    def _set_status(self, level: str, message: str) -> None:
        self.status_label.setText(message)
        self.status_label.setProperty("level", level)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def _set_editing_enabled(self, enabled: bool) -> None:
        self.title_input.setEnabled(enabled)
        self.editor.setReadOnly(not enabled)
        self.toolbar.set_editing_enabled(enabled)
        self.more_button.setEnabled(enabled)

    def _update_meta(self, note_id: int | None) -> None:
        label = ""
        if note_id is not None:
            for item in self.viewmodel.notes:
                if item.id == note_id:
                    label = f"Última edição: {item.updated_label}"
                    break
        self.meta_label.setText(label)