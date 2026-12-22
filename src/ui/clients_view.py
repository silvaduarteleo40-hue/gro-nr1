import customtkinter as ctk
from tkinter import filedialog, messagebox
from typing import Dict, Any, Optional

from src.config import (
    COLOR_ACCENT,
    COLOR_ACCENT_HOVER,
    COLOR_BG_CARD,
    COLOR_BG_MAIN,
    COLOR_DANGER,
    COLOR_DANGER_HOVER,
    COLOR_INFO,
    COLOR_PRIMARY,
    COLOR_TEXT,
    COLOR_TEXT_MUTED,
)
from src.database import Database
from src.sgg_importer import find_matching_sgg_files, parse_sgg_xlsx
from src.ui.theme import FONT_BODY, FONT_BUTTON, FONT_SECTION, FONT_SMALL, FONT_TITLE


class ClientsView(ctk.CTkScrollableFrame):
    """Cadastro de Empresas Clientes atendidas pela FGS (gerenciado pelo ADM)."""

    def __init__(self, master, db: Database, current_user: Dict[str, Any]):
        super().__init__(master, fg_color=COLOR_BG_MAIN)
        self.db = db
        self.current_user = current_user
        self.is_admin = current_user["role"] == "ADM"
        self.editing_client_id: Optional[int] = None
        self._build_ui()

    def _build_ui(self) -> None:
        ctk.CTkLabel(
            self,
            text="Cadastro de Empresas Clientes",
            font=FONT_TITLE,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=24, pady=(18, 4))

        sub = (
            "Cadastre as empresas clientes para vincular às visitas programadas e extraordinárias no Calendário."
            if self.is_admin
            else "Visualização das empresas clientes cadastradas pelo Administrador."
        )
        ctk.CTkLabel(self, text=sub, font=FONT_SMALL, text_color=COLOR_TEXT_MUTED).pack(
            anchor="w", padx=24, pady=(0, 14)
        )

        if self.is_admin:
            self._build_form()

        list_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        list_card.pack(fill="x", padx=24, pady=(0, 24))

        ctk.CTkLabel(list_card, text="Empresas Cadastradas", font=FONT_SECTION, text_color=COLOR_PRIMARY).pack(
            anchor="w", padx=20, pady=(14, 8)
        )
        self.list_container = ctk.CTkFrame(list_card, fg_color="transparent")
        self.list_container.pack(fill="x", padx=20, pady=(0, 16))
        self._refresh_list()

    def _build_form(self) -> None:
        card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        card.pack(fill="x", padx=24, pady=(0, 16))

        self.lbl_form_title = ctk.CTkLabel(
            card, text="Cadastrar Nova Empresa Cliente", font=FONT_SECTION, text_color=COLOR_PRIMARY
        )
        self.lbl_form_title.pack(anchor="w", padx=20, pady=(14, 8))

        row1 = ctk.CTkFrame(card, fg_color="transparent")
        row1.pack(fill="x", padx=20, pady=4)
        self.e_name = ctk.CTkEntry(row1, placeholder_text="Razão Social / Nome da Empresa *", font=FONT_BODY, height=36)
        self.e_name.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.e_cnpj = ctk.CTkEntry(row1, placeholder_text="CNPJ", font=FONT_BODY, height=36, width=210)
        self.e_cnpj.pack(side="left")

        row2 = ctk.CTkFrame(card, fg_color="transparent")
        row2.pack(fill="x", padx=20, pady=4)
        self.e_address = ctk.CTkEntry(row2, placeholder_text="Endereço / Unidade / Cidade", font=FONT_BODY, height=36)
        self.e_address.pack(fill="x", expand=True)

        row3 = ctk.CTkFrame(card, fg_color="transparent")
        row3.pack(fill="x", padx=20, pady=(4, 14))
        self.e_contact = ctk.CTkEntry(row3, placeholder_text="Nome do Contato Principal *", font=FONT_BODY, height=36)
        self.e_contact.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.e_phone = ctk.CTkEntry(row3, placeholder_text="Telefone / WhatsApp / E-mail *", font=FONT_BODY, height=36, width=250)
        self.e_phone.pack(side="left", padx=(0, 8))

        self.btn_cancel = ctk.CTkButton(
            row3,
            text="Cancelar",
            font=FONT_SMALL,
            fg_color="#718096",
            width=90,
            height=36,
            command=self._reset_form,
        )
        self.btn_save = ctk.CTkButton(
            row3,
            text="+ Cadastrar Cliente",
            font=FONT_BUTTON,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            width=165,
            height=36,
            command=self._save_client,
        )
        self.btn_save.pack(side="right")

    def _save_client(self) -> None:
        name = self.e_name.get().strip()
        cnpj = self.e_cnpj.get().strip()
        address = self.e_address.get().strip()
        contact = self.e_contact.get().strip()
        phone = self.e_phone.get().strip()

        if not name or not contact or not phone:
            messagebox.showwarning("Campos obrigatórios", "Informe Nome da Empresa, Nome do Contato e Telefone/E-mail.")
            return

        if self.editing_client_id:
            self.db.update_client(self.editing_client_id, name, cnpj, address, contact, phone, actor=self.current_user)
            messagebox.showinfo("Atualizado", f"Cliente '{name}' atualizado com sucesso.")
        else:
            self.db.create_client(name, cnpj, address, contact, phone, actor=self.current_user)
            messagebox.showinfo("Cadastrado", f"Cliente '{name}' cadastrado com sucesso.")

        self._reset_form()
        self._refresh_list()

    def _start_edit(self, client: Dict[str, Any]) -> None:
        self.editing_client_id = client["id"]
        self.lbl_form_title.configure(text=f"Editando Empresa: {client['name']}")
        self.btn_save.configure(text="Salvar Alterações")
        self.btn_cancel.pack(side="right", padx=(0, 8))

        for entry, key in [
            (self.e_name, "name"),
            (self.e_cnpj, "cnpj"),
            (self.e_address, "address"),
            (self.e_contact, "contact_name"),
            (self.e_phone, "contact_info"),
        ]:
            entry.delete(0, "end")
            entry.insert(0, client.get(key, "") or "")

    def _reset_form(self) -> None:
        self.editing_client_id = None
        self.lbl_form_title.configure(text="Cadastrar Nova Empresa Cliente")
        self.btn_save.configure(text="+ Cadastrar Cliente")
        self.btn_cancel.pack_forget()
        for entry in (self.e_name, self.e_cnpj, self.e_address, self.e_contact, self.e_phone):
            entry.delete(0, "end")

    def _refresh_list(self) -> None:
        for w in self.list_container.winfo_children():
            w.destroy()

        clients = self.db.list_clients(only_active=False)
        if not clients:
            ctk.CTkLabel(
                self.list_container,
                text="Nenhuma empresa cliente cadastrada ainda.",
                font=FONT_BODY,
                text_color=COLOR_TEXT_MUTED,
            ).pack(anchor="w", pady=8)
            return

        for c in clients:
            row = ctk.CTkFrame(self.list_container, fg_color="#F8FAFC", corner_radius=8)
            row.pack(fill="x", pady=4)

            is_active = bool(c["active"])
            cnpj_txt = f" | CNPJ: {c['cnpj']}" if c["cnpj"] else ""
            addr_txt = f"\nEndereço: {c['address']}" if c["address"] else ""
            sgg_count = len(self.db.list_sgg_actions_for_client(c["name"], client_id=c["id"], only_active=True))
            sgg_badge = f"  |  Plano SGG: {sgg_count} ações" if sgg_count else "  |  Sem plano SGG"
            info = (
                f"{c['name']}{cnpj_txt}\n"
                f"Contato: {c['contact_name']} ({c['contact_info']}){sgg_badge}{addr_txt}"
            )
            ctk.CTkLabel(
                row,
                text=info,
                font=FONT_SMALL,
                text_color=COLOR_TEXT if is_active else COLOR_TEXT_MUTED,
                justify="left",
            ).pack(side="left", padx=12, pady=10, fill="x", expand=True)

            ctk.CTkLabel(
                row,
                text="ATIVO" if is_active else "INATIVO",
                font=FONT_SMALL,
                text_color=COLOR_ACCENT if is_active else COLOR_DANGER,
            ).pack(side="left", padx=8)

            if self.is_admin:
                ctk.CTkButton(
                    row,
                    text="Desativar" if is_active else "Ativar",
                    font=FONT_SMALL,
                    fg_color=COLOR_DANGER if is_active else COLOR_ACCENT,
                    hover_color=COLOR_DANGER_HOVER if is_active else COLOR_ACCENT_HOVER,
                    width=88,
                    height=30,
                    command=lambda cid=c["id"], act=not is_active: self._toggle_active(cid, act),
                ).pack(side="right", padx=(4, 10), pady=8)

                ctk.CTkButton(
                    row,
                    text="Editar",
                    font=FONT_SMALL,
                    fg_color=COLOR_PRIMARY,
                    width=70,
                    height=30,
                    command=lambda cl=c: self._start_edit(cl),
                ).pack(side="right", padx=4, pady=8)

                ctk.CTkButton(
                    row,
                    text="📥 Plano SGG",
                    font=FONT_SMALL,
                    fg_color=COLOR_INFO,
                    width=110,
                    height=30,
                    command=lambda cl=c: self._import_sgg_for_client(cl),
                ).pack(side="right", padx=4, pady=8)

    def _import_sgg_for_client(self, client: Dict[str, Any]) -> None:
        auto_matches = find_matching_sgg_files(client["name"])
        chosen_path = ""
        if auto_matches:
            fname, cnt = auto_matches[0]
            if messagebox.askyesno(
                "Plano SGG encontrado automaticamente",
                f"Encontrei uma planilha compatível com '{client['name']}':\n\n"
                f"{fname} ({cnt} ações)\n\nDeseja importar este arquivo agora? (Clique em 'Não' para escolher outro arquivo.)",
            ):
                chosen_path = fname

        if not chosen_path:
            chosen_path = filedialog.askopenfilename(
                title=f"Selecionar Plano de Ação SGG (.xlsx) — {client['name']}",
                filetypes=[("Planilha Excel (.xlsx)", "*.xlsx"), ("Todos os arquivos", "*.*")],
            )
        if not chosen_path:
            return

        try:
            actions = parse_sgg_xlsx(chosen_path)
            if not actions:
                messagebox.showwarning("Planilha vazia", "Nenhuma ação encontrada na planilha selecionada.")
                return
            total = self.db.import_sgg_actions_for_client(
                client_name=client["name"],
                actions=actions,
                actor=self.current_user,
                client_id=client["id"],
                replace_existing=True,
            )
            messagebox.showinfo(
                "Plano SGG Importado",
                f"{total} ações do SGG vinculadas a '{client['name']}'!\n\n"
                "Elas aparecerão automaticamente no início das inspeções NR-1 desta empresa para serem auditadas primeiro.",
            )
            self._refresh_list()
        except Exception as exc:
            messagebox.showerror("Erro ao importar SGG", str(exc))

    def _toggle_active(self, client_id: int, active: bool) -> None:
        self.db.set_client_active(client_id, active, actor=self.current_user)
        self._refresh_list()
