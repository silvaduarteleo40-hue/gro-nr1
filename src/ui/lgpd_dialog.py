import customtkinter as ctk
from tkinter import messagebox

from src.config import (
    COLOR_ACCENT,
    COLOR_ACCENT_HOVER,
    COLOR_BG_CARD,
    COLOR_BG_MAIN,
    COLOR_PRIMARY,
    COLOR_TEXT,
    COLOR_TEXT_MUTED,
    LGPD_TERMS_VERSION,
)
from src.database import Database
from src.lgpd_texts import build_terms_and_privacy_text
from src.ui.theme import FONT_BODY, FONT_BUTTON, FONT_SMALL, FONT_TITLE


class LgpdConsentDialog(ctk.CTkToplevel):
    """Tela obrigatória no primeiro acesso: caixinha DESMARCADA por padrão (LGPD itens 1, 2 e 3)."""

    def __init__(self, master, db: Database, read_only: bool = False):
        super().__init__(master)
        self.db = db
        self.read_only = read_only
        self.accepted = False

        self.title("Termo de Uso e Política de Privacidade (LGPD)")
        self.geometry("760x600")
        self.minsize(680, 520)
        self.configure(fg_color=COLOR_BG_MAIN)
        self.transient(master)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._build_ui()

    def _build_ui(self) -> None:
        header = ctk.CTkFrame(self, fg_color=COLOR_PRIMARY, corner_radius=0, height=70)
        header.pack(fill="x")
        header.pack_propagate(False)

        ctk.CTkLabel(
            header,
            text="Termo de Uso e Política de Privacidade (LGPD)",
            font=FONT_TITLE,
            text_color="#FFFFFF",
        ).pack(side="left", padx=24, pady=16)

        ctk.CTkLabel(
            header,
            text=f"Versão {LGPD_TERMS_VERSION}",
            font=FONT_SMALL,
            text_color="#CBD5E0",
        ).pack(side="right", padx=24)

        card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        card.pack(fill="both", expand=True, padx=20, pady=16)

        textbox = ctk.CTkTextbox(
            card,
            font=FONT_BODY,
            text_color=COLOR_TEXT,
            fg_color="#F8FAFC",
            wrap="word",
        )
        textbox.pack(fill="both", expand=True, padx=16, pady=(16, 12))
        textbox.insert("1.0", build_terms_and_privacy_text(self.db.get_company_config()))
        textbox.configure(state="disabled")

        if self.read_only:
            consent = self.db.get_latest_lgpd_consent()
            info_txt = (
                f"Aceite registrado em {consent['accepted_at']} (versão {consent['terms_version']})."
                if consent
                else "Nenhum aceite registrado ainda."
            )
            ctk.CTkLabel(card, text=info_txt, font=FONT_SMALL, text_color=COLOR_TEXT_MUTED).pack(
                anchor="w", padx=16, pady=(0, 8)
            )
            ctk.CTkButton(
                card,
                text="Fechar",
                font=FONT_BUTTON,
                fg_color=COLOR_PRIMARY,
                height=40,
                command=self.destroy,
            ).pack(anchor="e", padx=16, pady=(0, 16))
            return

        # Caixinha OBRIGATORIAMENTE desmarcada por padrão
        self.var_accept = ctk.BooleanVar(value=False)
        chk = ctk.CTkCheckBox(
            card,
            text="Declaro ser maior de 18 anos, li e aceito o Termo de Uso e a Política de Privacidade.",
            variable=self.var_accept,
            font=FONT_BODY,
            text_color=COLOR_TEXT,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            command=self._toggle_accept_btn,
        )
        chk.pack(anchor="w", padx=16, pady=(4, 12))

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.pack(fill="x", padx=16, pady=(0, 16))

        ctk.CTkButton(
            btn_row,
            text="Recusar e Sair",
            font=FONT_BUTTON,
            fg_color="#718096",
            hover_color="#4A5568",
            height=42,
            width=160,
            command=self._on_close,
        ).pack(side="left")

        self.btn_continue = ctk.CTkButton(
            btn_row,
            text="Aceitar e Continuar",
            font=FONT_BUTTON,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            height=42,
            width=200,
            state="disabled",
            command=self._on_accept,
        )
        self.btn_continue.pack(side="right")

    def _toggle_accept_btn(self) -> None:
        self.btn_continue.configure(state="normal" if self.var_accept.get() else "disabled")

    def _on_accept(self) -> None:
        if not self.var_accept.get():
            messagebox.showwarning("Aceite obrigatório", "Marque a caixa de confirmação para continuar.")
            return
        self.db.record_lgpd_consent()
        self.accepted = True
        self.destroy()

    def _on_close(self) -> None:
        self.accepted = False
        self.destroy()
