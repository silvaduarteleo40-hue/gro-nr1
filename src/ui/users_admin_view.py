import threading
import customtkinter as ctk
from tkinter import messagebox, simpledialog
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
from src.licensing import get_plan_spec
from src.sync_service import CloudAutoSyncManager
from src.ui.theme import FONT_BODY, FONT_BUTTON, FONT_SECTION, FONT_SMALL, FONT_TITLE


class UsersAdminView(ctk.CTkScrollableFrame):
    """Tela exclusiva do ADM: cadastro/gestão de usuários e monitoramento (log de auditoria)."""

    def __init__(
        self,
        master,
        db: Database,
        current_user: Dict[str, Any],
        cloud_sync_manager: Optional[CloudAutoSyncManager] = None,
    ):
        super().__init__(master, fg_color=COLOR_BG_MAIN)
        self.db = db
        self.current_user = current_user
        self.cloud_sync_manager = cloud_sync_manager
        self._build_ui()

    def _build_ui(self) -> None:
        ctk.CTkLabel(
            self,
            text="Usuários e Monitoramento (ADM)",
            font=FONT_TITLE,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=24, pady=(18, 4))

        ctk.CTkLabel(
            self,
            text="Cadastre vistoriadores e administradores, gerencie acessos e monitore as atividades registradas.",
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
        ).pack(anchor="w", padx=24, pady=(0, 14))

        # Cartão: Novo Usuário
        form_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        form_card.pack(fill="x", padx=24, pady=(0, 16))

        ctk.CTkLabel(form_card, text="Cadastrar Novo Usuário", font=FONT_SECTION, text_color=COLOR_PRIMARY).pack(
            anchor="w", padx=20, pady=(14, 8)
        )

        row1 = ctk.CTkFrame(form_card, fg_color="transparent")
        row1.pack(fill="x", padx=20, pady=4)
        self.e_fullname = ctk.CTkEntry(row1, placeholder_text="Nome Completo", font=FONT_BODY, height=36)
        self.e_fullname.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.e_email = ctk.CTkEntry(row1, placeholder_text="E-mail (para login no PWA/Nuvem)", font=FONT_BODY, height=36, width=250)
        self.e_email.pack(side="left", padx=(0, 8))
        self.e_registry = ctk.CTkEntry(row1, placeholder_text="Registro (CREA/MTE - opcional)", font=FONT_BODY, height=36, width=210)
        self.e_registry.pack(side="left")

        row2 = ctk.CTkFrame(form_card, fg_color="transparent")
        row2.pack(fill="x", padx=20, pady=4)
        self.e_username = ctk.CTkEntry(row2, placeholder_text="Usuário (login)", font=FONT_BODY, height=36, width=160)
        self.e_username.pack(side="left", padx=(0, 8))
        self.e_password = ctk.CTkEntry(row2, placeholder_text="Senha (mín. 6)", font=FONT_BODY, height=36, width=150, show="*")
        self.e_password.pack(side="left", padx=(0, 8))
        self.e_recovery = ctk.CTkEntry(row2, placeholder_text="Palavra de Recuperação (opcional)", font=FONT_BODY, height=36)
        self.e_recovery.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.cb_role = ctk.CTkOptionMenu(
            row2,
            values=["VISTORIADOR", "ADM"],
            font=FONT_BODY,
            fg_color=COLOR_PRIMARY,
            height=36,
            width=140,
        )
        self.cb_role.set("VISTORIADOR")
        self.cb_role.pack(side="left", padx=(0, 8))

        self.btn_add_user = ctk.CTkButton(
            row2,
            text="+ Cadastrar",
            font=FONT_BUTTON,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            height=36,
            width=120,
            command=self._add_user,
        )
        self.btn_add_user.pack(side="right")

        row3 = ctk.CTkFrame(form_card, fg_color="transparent")
        row3.pack(fill="x", padx=20, pady=(4, 6))
        cloud_ready = bool(self.cloud_sync_manager and self.cloud_sync_manager.is_authenticated)
        self.create_cloud_var = ctk.BooleanVar(value=cloud_ready)
        ctk.CTkCheckBox(
            row3,
            text="Cadastrar também na Nuvem (Supabase / PWA) — permite login imediato no celular",
            variable=self.create_cloud_var,
            font=FONT_SMALL,
            text_color=COLOR_TEXT,
        ).pack(side="left")

        cloud_hint = (
            "Nuvem conectada (pronto para criar no Supabase)."
            if cloud_ready
            else "Dica: conecte na aba 'Sincronização' primeiro para criar usuários direto na Nuvem."
        )
        ctk.CTkLabel(
            row3,
            text=cloud_hint,
            font=FONT_SMALL,
            text_color=COLOR_ACCENT if cloud_ready else COLOR_INFO,
        ).pack(side="right")

        ctk.CTkLabel(form_card, text="", height=4).pack()

        # Cartão: Lista de Usuários
        list_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        list_card.pack(fill="x", padx=24, pady=(0, 16))

        ctk.CTkLabel(list_card, text="Usuários Cadastrados", font=FONT_SECTION, text_color=COLOR_PRIMARY).pack(
            anchor="w", padx=20, pady=(14, 8)
        )
        self.users_container = ctk.CTkFrame(list_card, fg_color="transparent")
        self.users_container.pack(fill="x", padx=20, pady=(0, 14))

        # Cartão: Log de Monitoramento
        log_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        log_card.pack(fill="x", padx=24, pady=(0, 24))

        header_log = ctk.CTkFrame(log_card, fg_color="transparent")
        header_log.pack(fill="x", padx=20, pady=(14, 8))
        ctk.CTkLabel(header_log, text="Monitoramento de Atividades (Auditoria)", font=FONT_SECTION, text_color=COLOR_PRIMARY).pack(
            side="left"
        )
        ctk.CTkButton(
            header_log,
            text="Atualizar Logs",
            font=FONT_SMALL,
            fg_color=COLOR_PRIMARY,
            height=30,
            width=120,
            command=self._refresh_logs,
        ).pack(side="right")

        self.logs_box = ctk.CTkTextbox(log_card, font=("Consolas", 11), height=220, fg_color="#F8FAFC", text_color=COLOR_TEXT)
        self.logs_box.pack(fill="x", padx=20, pady=(0, 16))

        self._refresh_users()
        self._refresh_logs()

    def _add_user(self) -> None:
        full_name = self.e_fullname.get().strip()
        email = self.e_email.get().strip().lower()
        registry = self.e_registry.get().strip()
        username = self.e_username.get().strip().lower()
        password = self.e_password.get()
        recovery = self.e_recovery.get().strip()
        role = self.cb_role.get()
        create_cloud = bool(self.create_cloud_var.get())

        if not full_name or not username:
            messagebox.showwarning("Dados incompletos", "Informe o nome completo e o login.")
            return
        if len(password) < 6:
            messagebox.showwarning("Senha curta", "A senha deve ter no mínimo 6 caracteres.")
            return

        # Respeita o limite de usuarios ativos do plano contratado (Chave de Ativacao)
        cfg = self.db.get_company_config()
        plan_tier = (cfg.get("plan_tier") or "AVALIACAO").strip().upper()
        spec = get_plan_spec(plan_tier)
        if self.db.count_active_users() >= int(spec["max_users"]):
            messagebox.showwarning(
                "Limite de usuários do plano",
                f"Seu plano atual ({spec['label']}) permite até {spec['max_users']} usuário(s) ativo(s).\n\n"
                "Para adicionar mais vistoriadores, ative uma chave do plano Profissional ou Consultoria Plus "
                "em 'Empresa e Privacidade'.",
            )
            return
        if create_cloud:
            if not email or "@" not in email:
                messagebox.showwarning(
                    "E-mail obrigatório para Nuvem",
                    "Informe um e-mail válido para cadastrar o usuário no Supabase/PWA (ou desmarque a opção de Nuvem).",
                )
                return
            if not self.cloud_sync_manager or not self.cloud_sync_manager.is_authenticated:
                messagebox.showwarning(
                    "Nuvem desconectada",
                    "Entre na sua conta ADM na aba 'Sincronização' (Supabase) primeiro, ou desmarque 'Cadastrar na Nuvem' para salvar apenas localmente.",
                )
                return

        if not create_cloud:
            self._finish_local_user_create(username, full_name, role, password, registry, recovery, email, None)
            return

        self.btn_add_user.configure(state="disabled", text="Criando...")

        def worker() -> None:
            try:
                cloud_res = self.cloud_sync_manager.create_cloud_user(
                    email=email,
                    password=password,
                    username=username,
                    full_name=full_name,
                    role=role,
                    registry=registry,
                )
                cloud_uuid = cloud_res.get("sync_uuid") or None
                self.after(
                    0,
                    lambda: self._on_cloud_user_result(
                        True, "", username, full_name, role, password, registry, recovery, email, cloud_uuid
                    ),
                )
            except Exception as exc:
                self.after(
                    0,
                    lambda err=str(exc): self._on_cloud_user_result(
                        False, err, username, full_name, role, password, registry, recovery, email, None
                    ),
                )

        threading.Thread(target=worker, daemon=True).start()

    def _on_cloud_user_result(
        self,
        ok: bool,
        err: str,
        username: str,
        full_name: str,
        role: str,
        password: str,
        registry: str,
        recovery: str,
        email: str,
        cloud_uuid: Optional[str],
    ) -> None:
        if not self.winfo_exists():
            return
        self.btn_add_user.configure(state="normal", text="+ Cadastrar")
        if not ok:
            messagebox.showerror(
                "Erro ao cadastrar na Nuvem",
                f"Não foi possível criar o usuário no Supabase:\n\n{err}\n\nNenhum cadastro local foi criado.",
            )
            return
        self._finish_local_user_create(username, full_name, role, password, registry, recovery, email, cloud_uuid)

    def _finish_local_user_create(
        self,
        username: str,
        full_name: str,
        role: str,
        password: str,
        registry: str,
        recovery: str,
        email: str,
        cloud_uuid: Optional[str],
    ) -> None:
        try:
            self.db.create_user(
                username,
                full_name,
                role,
                password,
                registry=registry,
                recovery_phrase=recovery,
                email=email,
                sync_uuid=cloud_uuid,
                actor=self.current_user,
            )
            self.e_fullname.delete(0, "end")
            self.e_email.delete(0, "end")
            self.e_registry.delete(0, "end")
            self.e_username.delete(0, "end")
            self.e_password.delete(0, "end")
            self.e_recovery.delete(0, "end")
            self._refresh_users()
            self._refresh_logs()
            if cloud_uuid:
                messagebox.showinfo(
                    "Sucesso (PC + Nuvem)",
                    f"Usuário '{username}' ({role}) cadastrado no PC e no Supabase!\n"
                    f"Ele já pode acessar o PWA no celular usando o e-mail '{email}' e a senha definida.",
                )
            else:
                messagebox.showinfo("Sucesso", f"Usuário '{username}' cadastrado localmente como {role}.")
        except Exception as exc:
            messagebox.showerror("Erro ao cadastrar", f"Não foi possível cadastrar localmente (usuário já existe?):\n{exc}")

    def _refresh_users(self) -> None:
        for w in self.users_container.winfo_children():
            w.destroy()

        users = self.db.list_users()
        for u in users:
            row = ctk.CTkFrame(self.users_container, fg_color="#F8FAFC", corner_radius=8)
            row.pack(fill="x", pady=4)

            status_badge = "ATIVO" if u["active"] else "INATIVO"
            badge_color = COLOR_ACCENT if u["active"] else COLOR_DANGER
            last_login = u["last_login"] or "Nunca acessou"
            reg = f" | Reg: {u['registry']}" if u["registry"] else ""
            mail = f" | E-mail: {u['email']}" if u.get("email") else ""

            info = (
                f"{u['full_name']} ({u['username']})  —  [{u['role']}]{reg}{mail}\n"
                f"Último acesso: {last_login}"
            )
            ctk.CTkLabel(row, text=info, font=FONT_SMALL, text_color=COLOR_TEXT, justify="left").pack(
                side="left", padx=12, pady=8
            )

            ctk.CTkLabel(row, text=status_badge, font=FONT_SMALL, text_color=badge_color).pack(side="left", padx=8)

            # Botões de ação
            if u["id"] != self.current_user["id"]:
                btn_toggle_txt = "Desativar" if u["active"] else "Ativar"
                btn_toggle_col = COLOR_DANGER if u["active"] else COLOR_ACCENT
                ctk.CTkButton(
                    row,
                    text=btn_toggle_txt,
                    font=FONT_SMALL,
                    fg_color=btn_toggle_col,
                    hover_color=COLOR_DANGER_HOVER if u["active"] else COLOR_ACCENT_HOVER,
                    width=90,
                    height=30,
                    command=lambda uid=u["id"], act=not bool(u["active"]): self._toggle_user(uid, act),
                ).pack(side="right", padx=(4, 10), pady=8)

            ctk.CTkButton(
                row,
                text="Redefinir Senha",
                font=FONT_SMALL,
                fg_color=COLOR_PRIMARY,
                width=115,
                height=30,
                command=lambda uid=u["id"], uname=u["username"]: self._reset_password(uid, uname),
            ).pack(side="right", padx=4, pady=8)

            ctk.CTkButton(
                row,
                text="Recuperação",
                font=FONT_SMALL,
                fg_color="#2B6CB0",
                width=105,
                height=30,
                command=lambda uid=u["id"], uname=u["username"]: self._set_recovery(uid, uname),
            ).pack(side="right", padx=4, pady=8)

    def _toggle_user(self, user_id: int, active: bool) -> None:
        self.db.set_user_active(user_id, active, actor=self.current_user)
        self._refresh_users()
        self._refresh_logs()

    def _reset_password(self, user_id: int, username: str) -> None:
        new_pw = simpledialog.askstring(
            "Redefinir Senha",
            f"Digite a nova senha para '{username}' (mínimo 6 caracteres):",
            show="*",
            parent=self,
        )
        if new_pw is None:
            return
        if len(new_pw) < 6:
            messagebox.showwarning("Senha curta", "A nova senha deve ter pelo menos 6 caracteres.")
            return
        self.db.reset_user_password(user_id, new_pw, actor=self.current_user)
        self._refresh_logs()
        messagebox.showinfo("Senha atualizada", f"Senha de '{username}' redefinida com sucesso.")

    def _set_recovery(self, user_id: int, username: str) -> None:
        phrase = simpledialog.askstring(
            "Palavra de Recuperação",
            f"Digite a palavra ou frase de recuperação para '{username}' (mínimo 4 caracteres):",
            parent=self,
        )
        if phrase is None:
            return
        if len(phrase.strip()) < 4:
            messagebox.showwarning("Muito curta", "A palavra/frase de recuperação deve ter pelo menos 4 caracteres.")
            return
        self.db.set_recovery_phrase(user_id, phrase, actor=self.current_user)
        self._refresh_logs()
        messagebox.showinfo("Atualizado", f"Palavra de recuperação salva (em hash seguro) para '{username}'.")

    def _refresh_logs(self) -> None:
        logs = self.db.list_audit_logs(limit=100)
        self.logs_box.configure(state="normal")
        self.logs_box.delete("1.0", "end")
        for lg in logs:
            line = f"[{lg['created_at']}] ({lg['username']}) {lg['action']} — {lg['details']}\n"
            self.logs_box.insert("end", line)
        self.logs_box.configure(state="disabled")
