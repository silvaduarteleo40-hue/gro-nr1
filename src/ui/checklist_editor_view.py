import customtkinter as ctk
from tkinter import messagebox, simpledialog
from typing import Dict, Any

from src.config import (
    COLOR_ACCENT,
    COLOR_ACCENT_HOVER,
    COLOR_BG_CARD,
    COLOR_BG_MAIN,
    COLOR_DANGER,
    COLOR_PRIMARY,
    COLOR_TEXT,
    COLOR_TEXT_MUTED,
)
from src.database import Database
from src.ui.theme import FONT_BODY, FONT_BUTTON, FONT_SECTION, FONT_SMALL, FONT_TITLE


class ChecklistEditorView(ctk.CTkScrollableFrame):
    """Editor dos 3 blocos do Checklist NR-1: adicionar, editar e ativar/desativar perguntas."""

    def __init__(self, master, db: Database, current_user: Dict[str, Any]):
        super().__init__(master, fg_color=COLOR_BG_MAIN)
        self.db = db
        self.current_user = current_user
        self.blocks = self.db.list_blocks()
        self.selected_block_id = self.blocks[0]["id"] if self.blocks else None
        self._build_ui()

    def _build_ui(self) -> None:
        ctk.CTkLabel(
            self,
            text="Editor do Checklist NR-1 (GRO / PGR)",
            font=FONT_TITLE,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=24, pady=(18, 4))

        ctk.CTkLabel(
            self,
            text="Personalize as perguntas dos 3 blocos selecionados pela FGS Engenharia (Portaria MTE nº 1.419/2024).",
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
        ).pack(anchor="w", padx=24, pady=(0, 14))

        # Seletor de Bloco
        top_bar = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        top_bar.pack(fill="x", padx=24, pady=(0, 14))

        self.block_map = {b["title"]: b["id"] for b in self.blocks}
        titles = list(self.block_map.keys())

        ctk.CTkLabel(top_bar, text="Bloco Normativo:", font=FONT_SECTION, text_color=COLOR_PRIMARY).pack(
            side="left", padx=(16, 8), pady=14
        )
        self.cb_block = ctk.CTkOptionMenu(
            top_bar,
            values=titles,
            font=FONT_BODY,
            fg_color=COLOR_PRIMARY,
            width=420,
            height=36,
            command=self._on_block_change,
        )
        if titles:
            self.cb_block.set(titles[0])
        self.cb_block.pack(side="left", pady=14)

        # Formulário para adicionar pergunta
        add_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        add_card.pack(fill="x", padx=24, pady=(0, 14))

        ctk.CTkLabel(add_card, text="Adicionar Nova Pergunta ao Bloco Selecionado", font=FONT_SECTION, text_color=COLOR_PRIMARY).pack(
            anchor="w", padx=16, pady=(12, 6)
        )
        add_row = ctk.CTkFrame(add_card, fg_color="transparent")
        add_row.pack(fill="x", padx=16, pady=(0, 14))

        self.e_code = ctk.CTkEntry(add_row, placeholder_text="Cód. (ex.: 1.7)", font=FONT_BODY, width=110, height=36)
        self.e_code.pack(side="left", padx=(0, 8))
        self.e_question = ctk.CTkEntry(add_row, placeholder_text="Texto da pergunta de verificação NR-1...", font=FONT_BODY, height=36)
        self.e_question.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(
            add_row,
            text="+ Adicionar",
            font=FONT_BUTTON,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            width=120,
            height=36,
            command=self._add_item,
        ).pack(side="right")

        # Lista de itens do bloco
        self.items_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        self.items_card.pack(fill="x", padx=24, pady=(0, 24))
        self._refresh_items()

    def _on_block_change(self, title: str) -> None:
        self.selected_block_id = self.block_map.get(title)
        self._refresh_items()

    def _add_item(self) -> None:
        if not self.selected_block_id:
            return
        code = self.e_code.get().strip()
        question = self.e_question.get().strip()
        if not code or not question:
            messagebox.showwarning("Campos obrigatórios", "Informe o código e o texto da pergunta.")
            return
        self.db.add_checklist_item(self.selected_block_id, code, question, actor=self.current_user)
        self.e_code.delete(0, "end")
        self.e_question.delete(0, "end")
        self._refresh_items()

    def _refresh_items(self) -> None:
        for w in self.items_card.winfo_children():
            w.destroy()

        if not self.selected_block_id:
            return

        items = self.db.list_items_by_block(self.selected_block_id, only_active=False)
        ctk.CTkLabel(
            self.items_card,
            text=f"Perguntas cadastradas neste bloco ({len(items)} itens)",
            font=FONT_SECTION,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=16, pady=(14, 8))

        for item in items:
            row = ctk.CTkFrame(self.items_card, fg_color="#F8FAFC", corner_radius=8)
            row.pack(fill="x", padx=16, pady=4)

            is_active = bool(item["active"])
            txt_color = COLOR_TEXT if is_active else COLOR_TEXT_MUTED
            status_lbl = "ATIVA" if is_active else "INATIVA"

            ctk.CTkLabel(
                row,
                text=f"[{item['item_code']}] {item['question']}",
                font=FONT_BODY,
                text_color=txt_color,
                wraplength=600,
                justify="left",
            ).pack(side="left", padx=12, pady=10, fill="x", expand=True)

            ctk.CTkLabel(
                row,
                text=status_lbl,
                font=FONT_SMALL,
                text_color=COLOR_ACCENT if is_active else COLOR_DANGER,
            ).pack(side="left", padx=8)

            ctk.CTkButton(
                row,
                text="Desativar" if is_active else "Ativar",
                font=FONT_SMALL,
                fg_color=COLOR_DANGER if is_active else COLOR_ACCENT,
                width=85,
                height=30,
                command=lambda iid=item["id"], act=not is_active: self._toggle_item(iid, act),
            ).pack(side="right", padx=(4, 10), pady=8)

            ctk.CTkButton(
                row,
                text="Editar",
                font=FONT_SMALL,
                fg_color=COLOR_PRIMARY,
                width=70,
                height=30,
                command=lambda it=item: self._edit_item(it),
            ).pack(side="right", padx=4, pady=8)

        ctk.CTkLabel(self.items_card, text="", height=8).pack()

    def _toggle_item(self, item_id: int, active: bool) -> None:
        self.db.toggle_checklist_item(item_id, active, actor=self.current_user)
        self._refresh_items()

    def _edit_item(self, item: Dict[str, Any]) -> None:
        new_q = simpledialog.askstring(
            f"Editar Item {item['item_code']}",
            "Edite o texto da pergunta:",
            initialvalue=item["question"],
            parent=self,
        )
        if new_q is None or not new_q.strip():
            return
        self.db.update_checklist_item(item["id"], item["item_code"], new_q.strip(), actor=self.current_user)
        self._refresh_items()
