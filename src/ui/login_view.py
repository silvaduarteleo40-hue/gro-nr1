import customtkinter as ctk
from tkinter import messagebox
from typing import Callable, Dict, Any

from src.config import (
    APP_NAME,
    COLOR_ACCENT,
    COLOR_ACCENT_HOVER,
    COLOR_BG_CARD,
    COLOR_BG_MAIN,
    COLOR_PRIMARY,
    COLOR_TEXT,
    COLOR_TEXT_MUTED,
)
from src.database import Database
from src.ui.theme import FONT_BODY, FONT_BUTTON, FONT_SECTION, FONT_SMALL, FONT_TITLE


class LoginView(ctk.CTkFrame):
    """Tela de autenticação com fluxo de criação do Administrador Inicial na primeira execução."""

    def __init__(self, master, db: Database, on_login_success: Callable[[Dict[str, Any]], None]):
        super().__init__(master, fg_color=COLOR_BG_MAIN)
        self.db = db
        self.on_login_success = on_login_success
        self._build_ui()

    def _build_ui(self) -> None:
        for w in self.winfo_children():
            w.destroy()

        # Faixa superior institucional (White-Label dinâmico via company_config)
        cfg = self.db.get_company_config()
        company_banner = (cfg.get("company_name") or "").strip() or "CONSULTORIA DE SEGURANÇA DO TRABALHO"
        banner = ctk.CTkFrame(self, fg_color=COLOR_PRIMARY, corner_radius=0, height=110)
        banner.pack(fill="x")
        banner.pack_propagate(False)

        ctk.CTkLabel(
            banner,
            text=company_banner,
            font=FONT_SECTION,
            text_color="#CBD5E0",
        ).pack(pady=(22, 2))
        ctk.CTkLabel(
            banner,
            text=f"{APP_NAME} — Gerenciamento de Riscos Ocupacionais",
            font=FONT_TITLE,
            text_color="#FFFFFF",
        ).pack()

        # Área central rolável para nunca cortar botões em telas menores ou com zoom do Windows
        scroll = ctk.CTkScrollableFrame(self, fg_color=COLOR_BG_MAIN)
        scroll.pack(fill="both", expand=True)

        # Cartão central com altura automática (sem pack_propagate(False))
        card = ctk.CTkFrame(scroll, fg_color=COLOR_BG_CARD, corner_radius=12, width=480)
        card.pack(pady=28, padx=20)

        if not self.db.has_any_admin():
            self._build_first_admin_form(card)
        else:
            self._build_login_form(card)

    def _build_first_admin_form(self, card: ctk.CTkFrame) -> None:
        inner = ctk.CTkFrame(card, fg_color="transparent", width=440)
        inner.pack(padx=24, pady=20)

        ctk.CTkLabel(
            inner,
            text="Primeiro Acesso — Criar Administrador (ADM)",
            font=FONT_SECTION,
            text_color=COLOR_PRIMARY,
        ).pack(pady=(4, 4))
        ctk.CTkLabel(
            inner,
            text="Nenhuma senha padrão é gravada no código. Defina o ADM inicial abaixo.",
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
            wraplength=400,
        ).pack(pady=(0, 12))

        self.entry_fullname = self._labeled_entry(inner, "Nome Completo:", default="ROGÉRIO GONÇALVES")
        self.entry_registry = self._labeled_entry(inner, "Registro Profissional (CREA/MTE - opcional):")
        self.entry_user = self._labeled_entry(inner, "Usuário de Login (ex.: rogerio):", default="admin")
        self.entry_pass = self._labeled_entry(inner, "Senha (mínimo 6 caracteres):", show="*")
        self.entry_pass2 = self._labeled_entry(inner, "Confirmar Senha:", show="*")
        self.entry_recovery = self._labeled_entry(
            inner, "Palavra/Frase de Recuperação (caso esqueça a senha):"
        )
        self.entry_recovery.bind("<Return>", lambda _e: self._submit_first_admin())

        ctk.CTkButton(
            inner,
            text="Criar Administrador e Entrar",
            font=FONT_BUTTON,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            height=44,
            width=380,
            command=self._submit_first_admin,
        ).pack(fill="x", padx=4, pady=(18, 6))

    def _build_login_form(self, card: ctk.CTkFrame) -> None:
        inner = ctk.CTkFrame(card, fg_color="transparent", width=420)
        inner.pack(padx=24, pady=24)

        ctk.CTkLabel(
            inner,
            text="Acesso ao Sistema",
            font=FONT_TITLE,
            text_color=COLOR_PRIMARY,
        ).pack(pady=(4, 4))
        ctk.CTkLabel(
            inner,
            text="Informe seu usuário e senha cadastrados.",
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
        ).pack(pady=(0, 16))

        self.entry_user = self._labeled_entry(inner, "Usuário:")
        self.entry_pass = self._labeled_entry(inner, "Senha:", show="*")
        self.entry_pass.bind("<Return>", lambda _e: self._submit_login())

        ctk.CTkButton(
            inner,
            text="Entrar",
            font=FONT_BUTTON,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            height=44,
            width=360,
            command=self._submit_login,
        ).pack(fill="x", padx=4, pady=(18, 8))

        ctk.CTkButton(
            inner,
            text="Esqueci minha senha",
            font=FONT_SMALL,
            fg_color="transparent",
            hover_color="#EDF2F7",
            text_color=COLOR_PRIMARY,
            height=34,
            command=self._open_recovery_dialog,
        ).pack(fill="x", padx=4, pady=(0, 4))

    def _labeled_entry(self, parent, label: str, default: str = "", show: str = "") -> ctk.CTkEntry:
        ctk.CTkLabel(parent, text=label, font=FONT_SMALL, text_color=COLOR_TEXT).pack(anchor="w", padx=4, pady=(6, 2))
        entry = ctk.CTkEntry(parent, font=FONT_BODY, height=38, width=380, show=show)
        if default:
            entry.insert(0, default)
        entry.pack(fill="x", padx=4, pady=(0, 4))
        return entry

    def _submit_first_admin(self) -> None:
        full_name = self.entry_fullname.get().strip()
        registry = self.entry_registry.get().strip()
        username = self.entry_user.get().strip().lower()
        pw1 = self.entry_pass.get()
        pw2 = self.entry_pass2.get()
        recovery = self.entry_recovery.get().strip()

        if not full_name or not username:
            messagebox.showwarning("Campos obrigatórios", "Informe nome completo e usuário.")
            return
        if len(pw1) < 6:
            messagebox.showwarning("Senha curta", "A senha deve ter pelo menos 6 caracteres.")
            return
        if pw1 != pw2:
            messagebox.showwarning("Senhas diferentes", "A confirmação de senha não confere.")
            return
        if len(recovery) < 4:
            messagebox.showwarning("Recuperação", "Informe uma palavra ou frase de recuperação (mínimo 4 caracteres).")
            return

        try:
            self.db.create_user(
                username, full_name, "ADM", pw1, registry=registry, recovery_phrase=recovery
            )
            user = self.db.authenticate_user(username, pw1)
            if user:
                self.on_login_success(user)
        except Exception as exc:
            messagebox.showerror("Erro ao criar ADM", str(exc))

    def _open_recovery_dialog(self) -> None:
        PasswordRecoveryDialog(self.winfo_toplevel(), self.db, prefill_user=self.entry_user.get().strip())

    def _submit_login(self) -> None:
        username = self.entry_user.get().strip()
        password = self.entry_pass.get()
        if not username or not password:
            messagebox.showwarning("Dados incompletos", "Informe usuário e senha.")
            return
        user = self.db.authenticate_user(username, password)
        if not user:
            messagebox.showerror("Acesso negado", "Usuário ou senha inválidos, ou usuário desativado.")
            return
        self.on_login_success(user)


class PasswordRecoveryDialog(ctk.CTkToplevel):
    """Recuperação de senha offline simples: por Palavra de Recuperação ou Liberação Rápida do ADM."""

    def __init__(self, master, db: Database, prefill_user: str = ""):
        super().__init__(master)
        self.db = db
        self.prefill_user = prefill_user

        self.title("Recuperação de Senha")
        self.geometry("500x520")
        self.minsize(460, 480)
        self.configure(fg_color=COLOR_BG_MAIN)
        self.transient(master)
        self.grab_set()

        self._build_ui()

    def _build_ui(self) -> None:
        header = ctk.CTkFrame(self, fg_color=COLOR_PRIMARY, corner_radius=0, height=62)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="Recuperar Senha (Modo Offline)", font=FONT_SECTION, text_color="#FFFFFF").pack(
            side="left", padx=20, pady=16
        )

        tabs = ctk.CTkTabview(self, fg_color=COLOR_BG_CARD, segmented_button_selected_color=COLOR_PRIMARY)
        tabs.pack(fill="both", expand=True, padx=16, pady=14)

        tab_phrase = tabs.add("Palavra de Recuperação")
        tab_adm = tabs.add("Liberação pelo ADM")

        # Aba 1: Palavra de Recuperação
        ctk.CTkLabel(
            tab_phrase,
            text="Use a palavra/frase de recuperação cadastrada no seu usuário:",
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
            wraplength=410,
        ).pack(anchor="w", padx=16, pady=(10, 8))

        self.p_user = self._field(tab_phrase, "Seu usuário (login):", default=self.prefill_user)
        self.p_phrase = self._field(tab_phrase, "Palavra / Frase de Recuperação:")
        self.p_new1 = self._field(tab_phrase, "Nova senha (mín. 6 caracteres):", show="*")
        self.p_new2 = self._field(tab_phrase, "Confirmar nova senha:", show="*")

        ctk.CTkButton(
            tab_phrase,
            text="Salvar Nova Senha",
            font=FONT_BUTTON,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            height=42,
            command=self._recover_by_phrase,
        ).pack(fill="x", padx=16, pady=(14, 8))

        # Aba 2: Liberação rápida pelo ADM
        ctk.CTkLabel(
            tab_adm,
            text="Um Administrador (ADM) pode autorizar na hora a troca de senha de qualquer usuário:",
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
            wraplength=410,
        ).pack(anchor="w", padx=16, pady=(10, 8))

        self.a_target = self._field(tab_adm, "Usuário que esqueceu a senha:", default=self.prefill_user)
        self.a_adm_user = self._field(tab_adm, "Login do Administrador (ADM):")
        self.a_adm_pass = self._field(tab_adm, "Senha do Administrador (ADM):", show="*")
        self.a_new1 = self._field(tab_adm, "Nova senha do usuário (mín. 6):", show="*")

        ctk.CTkButton(
            tab_adm,
            text="Autorizar e Trocar Senha",
            font=FONT_BUTTON,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            height=42,
            command=self._recover_by_adm,
        ).pack(fill="x", padx=16, pady=(14, 8))

    def _field(self, parent, label: str, default: str = "", show: str = "") -> ctk.CTkEntry:
        ctk.CTkLabel(parent, text=label, font=FONT_SMALL, text_color=COLOR_TEXT).pack(anchor="w", padx=16, pady=(4, 2))
        e = ctk.CTkEntry(parent, font=FONT_BODY, height=36, show=show)
        if default:
            e.insert(0, default)
        e.pack(fill="x", padx=16, pady=(0, 4))
        return e

    def _recover_by_phrase(self) -> None:
        user = self.p_user.get().strip()
        phrase = self.p_phrase.get().strip()
        pw1 = self.p_new1.get()
        pw2 = self.p_new2.get()

        if not user or not phrase:
            messagebox.showwarning("Dados incompletos", "Informe seu usuário e a palavra de recuperação.", parent=self)
            return
        if len(pw1) < 6:
            messagebox.showwarning("Senha curta", "A nova senha deve ter pelo menos 6 caracteres.", parent=self)
            return
        if pw1 != pw2:
            messagebox.showwarning("Senhas diferentes", "A confirmação da nova senha não confere.", parent=self)
            return

        ok, msg = self.db.recover_password_with_phrase(user, phrase, pw1)
        if ok:
            messagebox.showinfo("Sucesso", msg, parent=self)
            self.destroy()
        else:
            messagebox.showerror("Não foi possível recuperar", msg, parent=self)

    def _recover_by_adm(self) -> None:
        target = self.a_target.get().strip()
        adm_u = self.a_adm_user.get().strip()
        adm_p = self.a_adm_pass.get()
        new_pw = self.a_new1.get()

        if not target or not adm_u or not adm_p:
            messagebox.showwarning("Dados incompletos", "Preencha todos os campos.", parent=self)
            return
        if len(new_pw) < 6:
            messagebox.showwarning("Senha curta", "A nova senha deve ter pelo menos 6 caracteres.", parent=self)
            return

        ok, msg = self.db.recover_password_with_admin(target, adm_u, adm_p, new_pw)
        if ok:
            messagebox.showinfo("Sucesso", msg, parent=self)
            self.destroy()
        else:
            messagebox.showerror("Autorização negada", msg, parent=self)
