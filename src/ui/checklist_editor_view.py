import customtkinter as ctk
from tkinter import messagebox, simpledialog
from typing import Dict, Any, Optional

from src.config import (
    COLOR_ACCENT,
    COLOR_ACCENT_HOVER,
    COLOR_BG_CARD,
    COLOR_BG_MAIN,
    COLOR_DANGER,
    COLOR_INFO,
    COLOR_PRIMARY,
    COLOR_TEXT,
    COLOR_TEXT_MUTED,
    COLOR_WARNING,
)
from src.database import Database
from src.ui.theme import FONT_BODY, FONT_BUTTON, FONT_SECTION, FONT_SMALL, FONT_TITLE


class ChecklistEditorView(ctk.CTkScrollableFrame):
    """Editor de Blocos Normativos (Padrão NR-1 + Auxiliares/Outras NRs) e suas perguntas."""

    def __init__(self, master, db: Database, current_user: Dict[str, Any]):
        super().__init__(master, fg_color=COLOR_BG_MAIN)
        self.db = db
        self.current_user = current_user
        self.is_admin = current_user["role"] == "ADM"
        self.selected_block_id: Optional[int] = None
        self._build_ui()

    def _clear(self) -> None:
        for w in self.winfo_children():
            w.destroy()

    def _build_ui(self) -> None:
        self._clear()
        self.blocks = self.db.list_blocks(only_active=False)
        if not self.selected_block_id and self.blocks:
            self.selected_block_id = self.blocks[0]["id"]
        elif self.selected_block_id and not any(b["id"] == self.selected_block_id for b in self.blocks):
            self.selected_block_id = self.blocks[0]["id"] if self.blocks else None

        ctk.CTkLabel(
            self,
            text="Editor do Checklist — NR-1 e Blocos Auxiliares (Outras NRs)",
            font=FONT_TITLE,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=24, pady=(18, 4))

        ctk.CTkLabel(
            self,
            text="Gerencie blocos Padrão (entram em toda inspeção) e blocos Auxiliares (ex.: NR-10, NR-12, NR-23 Incêndio, NR-35 — selecionáveis em campo).",
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
            wraplength=880,
            justify="left",
        ).pack(anchor="w", padx=24, pady=(0, 14))

        # ==================== CARTÃO: CRIAR NOVO BLOCO NORMATIVO (ADM) ====================
        if self.is_admin:
            nb_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
            nb_card.pack(fill="x", padx=24, pady=(0, 14))

            nb_top = ctk.CTkFrame(nb_card, fg_color="transparent")
            nb_top.pack(fill="x", padx=16, pady=(12, 6))
            ctk.CTkLabel(
                nb_top,
                text="Adicionar Novo Bloco Normativo (NR-12, NR-23, NR-10, etc.)",
                font=FONT_SECTION,
                text_color=COLOR_PRIMARY,
            ).pack(side="left")

            ctk.CTkButton(
                nb_top,
                text="📥 Carregar Modelos (NR-10 / NR-12 / NR-23 / NR-35)",
                font=FONT_SMALL,
                fg_color=COLOR_INFO,
                height=32,
                command=self._load_templates,
            ).pack(side="right")

            row1 = ctk.CTkFrame(nb_card, fg_color="transparent")
            row1.pack(fill="x", padx=16, pady=4)
            self.e_bcode = ctk.CTkEntry(row1, placeholder_text="Código (ex.: NR12)", font=FONT_BODY, width=130, height=36)
            self.e_bcode.pack(side="left", padx=(0, 8))
            self.e_btitle = ctk.CTkEntry(row1, placeholder_text="Título do Bloco (ex.: NR-12 — Proteção de Máquinas)", font=FONT_BODY, height=36)
            self.e_btitle.pack(side="left", fill="x", expand=True, padx=(0, 8))
            self.cb_bkind = ctk.CTkOptionMenu(
                row1,
                values=["Auxiliar (opcional por inspeção)", "Padrão (toda inspeção)"],
                font=FONT_SMALL,
                fg_color=COLOR_PRIMARY,
                width=220,
                height=36,
            )
            self.cb_bkind.set("Auxiliar (opcional por inspeção)")
            self.cb_bkind.pack(side="left")

            row2 = ctk.CTkFrame(nb_card, fg_color="transparent")
            row2.pack(fill="x", padx=16, pady=(4, 14))
            self.e_bdesc = ctk.CTkEntry(row2, placeholder_text="Descrição breve do escopo deste bloco (opcional)...", font=FONT_BODY, height=36)
            self.e_bdesc.pack(side="left", fill="x", expand=True, padx=(0, 8))
            ctk.CTkButton(
                row2,
                text="+ Criar Bloco",
                font=FONT_BUTTON,
                fg_color=COLOR_ACCENT,
                hover_color=COLOR_ACCENT_HOVER,
                width=140,
                height=36,
                command=self._create_block,
            ).pack(side="right")

        # ==================== SELETOR DE BLOCO ATUAL ====================
        top_bar = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        top_bar.pack(fill="x", padx=24, pady=(0, 14))

        self.block_map: Dict[str, Dict[str, Any]] = {}
        labels = []
        selected_label = ""
        for b in self.blocks:
            tag = "[PADRÃO]" if b.get("is_default", 1) else "[AUXILIAR]"
            st = "" if b["active"] else " (INATIVO)"
            lbl = f"{tag} {b['code']} — {b['title']}{st}"
            self.block_map[lbl] = b
            labels.append(lbl)
            if b["id"] == self.selected_block_id:
                selected_label = lbl

        ctk.CTkLabel(top_bar, text="Bloco Selecionado:", font=FONT_SECTION, text_color=COLOR_PRIMARY).pack(
            side="left", padx=(16, 8), pady=14
        )
        self.cb_block = ctk.CTkOptionMenu(
            top_bar,
            values=labels or ["(Nenhum bloco)"],
            font=FONT_BODY,
            fg_color=COLOR_PRIMARY,
            width=480,
            height=36,
            command=self._on_block_change,
        )
        if selected_label:
            self.cb_block.set(selected_label)
        elif labels:
            self.cb_block.set(labels[0])
        self.cb_block.pack(side="left", pady=14)

        cur_block = next((b for b in self.blocks if b["id"] == self.selected_block_id), None)
        if cur_block and self.is_admin:
            is_def = bool(cur_block.get("is_default", 1))
            is_act = bool(cur_block["active"])
            ctk.CTkButton(
                top_bar,
                text="Desativar Bloco" if is_act else "Ativar Bloco",
                font=FONT_SMALL,
                fg_color=COLOR_DANGER if is_act else COLOR_ACCENT,
                width=115,
                height=34,
                command=lambda b=cur_block: self._toggle_block_active(b),
            ).pack(side="right", padx=(4, 14), pady=14)

            ctk.CTkButton(
                top_bar,
                text="Tornar Auxiliar" if is_def else "Tornar Padrão",
                font=FONT_SMALL,
                fg_color=COLOR_WARNING if is_def else COLOR_INFO,
                width=120,
                height=34,
                command=lambda b=cur_block: self._toggle_block_default(b),
            ).pack(side="right", padx=4, pady=14)

        # ==================== ADICIONAR PERGUNTA AO BLOCO ====================
        add_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        add_card.pack(fill="x", padx=24, pady=(0, 14))

        ctk.CTkLabel(add_card, text="Adicionar Nova Pergunta ao Bloco Selecionado", font=FONT_SECTION, text_color=COLOR_PRIMARY).pack(
            anchor="w", padx=16, pady=(12, 6)
        )
        add_row = ctk.CTkFrame(add_card, fg_color="transparent")
        add_row.pack(fill="x", padx=16, pady=(0, 14))

        placeholder_code = f"{cur_block['code']}.1" if cur_block else "Cód."
        self.e_code = ctk.CTkEntry(add_row, placeholder_text=f"Cód. (ex.: {placeholder_code})", font=FONT_BODY, width=130, height=36)
        self.e_code.pack(side="left", padx=(0, 8))
        self.e_question = ctk.CTkEntry(add_row, placeholder_text="Texto da pergunta de verificação normativa...", font=FONT_BODY, height=36)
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

        # ==================== LISTA DE ITENS DO BLOCO ====================
        self.items_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        self.items_card.pack(fill="x", padx=24, pady=(0, 24))
        self._refresh_items()

    def _create_block(self) -> None:
        code = self.e_bcode.get().strip().upper()
        title = self.e_btitle.get().strip()
        desc = self.e_bdesc.get().strip()
        is_default = self.cb_bkind.get().startswith("Padrão")
        if not code or not title:
            messagebox.showwarning("Campos obrigatórios", "Informe o código (ex.: NR12) e o título do bloco.")
            return
        try:
            new_id = self.db.create_checklist_block(code, title, desc, is_default, actor=self.current_user)
            self.selected_block_id = new_id
            messagebox.showinfo("Bloco criado", f"Bloco [{code}] criado com sucesso! Agora adicione as perguntas dele abaixo.")
            self._build_ui()
        except Exception as exc:
            messagebox.showerror("Erro ao criar bloco", f"Verifique se o código '{code}' já existe:\n{exc}")

    def _load_templates(self) -> None:
        added = self.db.seed_auxiliary_nr_templates(actor=self.current_user)
        if added > 0:
            messagebox.showinfo(
                "Modelos Carregados",
                f"{added} blocos auxiliares carregados (NR-10, NR-12, NR-23 Incêndio e NR-35) com perguntas prontas e editáveis!\n\n"
                "Eles ficam disponíveis no botão '+ Outras NRs' dentro de cada inspeção.",
            )
            self._build_ui()
        else:
            messagebox.showinfo("Já carregados", "Todos os blocos modelo (NR-10, NR-12, NR-23 e NR-35) já estão cadastrados.")

    def _toggle_block_default(self, block: Dict[str, Any]) -> None:
        new_def = not bool(block.get("is_default", 1))
        self.db.update_checklist_block(
            block["id"],
            block["title"],
            block.get("description", ""),
            is_default=new_def,
            active=bool(block["active"]),
            actor=self.current_user,
        )
        self._build_ui()

    def _toggle_block_active(self, block: Dict[str, Any]) -> None:
        new_act = not bool(block["active"])
        self.db.update_checklist_block(
            block["id"],
            block["title"],
            block.get("description", ""),
            is_default=bool(block.get("is_default", 1)),
            active=new_act,
            actor=self.current_user,
        )
        self._build_ui()

    def _on_block_change(self, label: str) -> None:
        b = self.block_map.get(label)
        if b:
            self.selected_block_id = b["id"]
            self._build_ui()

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

        if not items:
            ctk.CTkLabel(
                self.items_card,
                text="Nenhuma pergunta cadastrada neste bloco ainda. Use o campo acima para adicionar.",
                font=FONT_SMALL,
                text_color=COLOR_TEXT_MUTED,
            ).pack(anchor="w", padx=16, pady=(0, 14))
            return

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
