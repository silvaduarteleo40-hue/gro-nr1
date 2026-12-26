import os
import shutil
import threading
import webbrowser
import customtkinter as ctk
from tkinter import filedialog, messagebox
from typing import Dict, Any

from src.config import (
    APP_VERSION,
    ASSETS_DIR,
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
    DATA_DIR,
)
from src.database import Database
from src.lgpd_texts import THIRD_PARTIES_AND_LICENSES_TEXT
from src.licensing import format_plan_summary, get_plan_spec, validate_license_key
from src.ui.lgpd_dialog import LgpdConsentDialog
from src.ui.theme import FONT_BODY, FONT_BUTTON, FONT_SECTION, FONT_SMALL, FONT_TITLE
from src.updater import apply_update_and_restart, check_for_updates, download_and_prepare_update


class SettingsView(ctk.CTkScrollableFrame):
    """Configurações da Empresa (FGS), Identidade Visual (Logo PNG) e Controles LGPD."""

    def __init__(self, master, db: Database, current_user: Dict[str, Any]):
        super().__init__(master, fg_color=COLOR_BG_MAIN)
        self.db = db
        self.current_user = current_user
        self.is_admin = current_user["role"] == "ADM"
        self.entries: Dict[str, ctk.CTkEntry] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        ctk.CTkLabel(
            self,
            text="Configurações da Empresa e Privacidade (LGPD)",
            font=FONT_TITLE,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=24, pady=(18, 4))

        ctk.CTkLabel(
            self,
            text="Os dados abaixo aparecem na capa e no rodapé dos relatórios PDF. Apenas o ADM pode alterar.",
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
        ).pack(anchor="w", padx=24, pady=(0, 14))

        cfg = self.db.get_company_config()

        # Cartão Licença (Chave de Ativação) e Atualizações
        lic_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        lic_card.pack(fill="x", padx=24, pady=(0, 16))

        ctk.CTkLabel(
            lic_card,
            text="Licença de Uso (Chave de Ativação) e Atualizações",
            font=FONT_SECTION,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=20, pady=(16, 6))

        plan_tier = (cfg.get("plan_tier") or "AVALIACAO").strip().upper()
        spec = get_plan_spec(plan_tier)
        self.plan_label = ctk.CTkLabel(
            lic_card,
            text=f"Plano Ativo: {spec['label']}   •   Versão instalada: v{APP_VERSION}",
            font=FONT_BODY,
            text_color=COLOR_ACCENT,
        )
        self.plan_label.pack(anchor="w", padx=20, pady=(0, 2))

        self.plan_summary_label = ctk.CTkLabel(
            lic_card,
            text=format_plan_summary(plan_tier),
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
        )
        self.plan_summary_label.pack(anchor="w", padx=20, pady=(0, 10))

        lic_row = ctk.CTkFrame(lic_card, fg_color="transparent")
        lic_row.pack(fill="x", padx=20, pady=(0, 10))
        ctk.CTkLabel(lic_row, text="Chave de Ativação:", font=FONT_SMALL, text_color=COLOR_TEXT, width=140, anchor="w").pack(
            side="left"
        )
        self.e_license_key = ctk.CTkEntry(
            lic_row,
            placeholder_text="GRO-PRO-2026-XXXXXX-XXXX",
            font=FONT_BODY,
            height=36,
        )
        if cfg.get("license_key"):
            self.e_license_key.insert(0, cfg.get("license_key", ""))
        if not self.is_admin:
            self.e_license_key.configure(state="disabled")
        self.e_license_key.pack(side="left", fill="x", expand=True, padx=(8, 8))

        if self.is_admin:
            ctk.CTkButton(
                lic_row,
                text="Ativar Chave",
                font=FONT_BUTTON,
                fg_color=COLOR_ACCENT,
                hover_color=COLOR_ACCENT_HOVER,
                height=36,
                width=130,
                command=self._activate_license,
            ).pack(side="left", padx=(0, 8))

        self.btn_check_update = ctk.CTkButton(
            lic_row,
            text="Verificar Atualizações",
            font=FONT_SMALL,
            fg_color=COLOR_PRIMARY,
            height=36,
            width=165,
            command=self._check_updates_manual,
        )
        self.btn_check_update.pack(side="left")

        self.update_status_label = ctk.CTkLabel(
            lic_card,
            text="",
            font=FONT_SMALL,
            text_color=COLOR_INFO,
        )
        self.update_status_label.pack(anchor="w", padx=20, pady=(0, 12))

        # Cartão Dados da Empresa
        card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        card.pack(fill="x", padx=24, pady=(0, 16))

        ctk.CTkLabel(card, text="Dados Institucionais (FGS Engenharia)", font=FONT_SECTION, text_color=COLOR_PRIMARY).pack(
            anchor="w", padx=20, pady=(16, 8)
        )

        fields = [
            ("company_name", "Razão Social / Nome Fantasia:"),
            ("cnpj", "CNPJ:"),
            ("address", "Endereço Completo:"),
            ("phone", "Telefone / WhatsApp:"),
            ("email", "E-mail Institucional:"),
            ("dpo_contact", "Contato de Privacidade / Encarregado LGPD (DPO):"),
            ("tech_responsible", "Responsável Técnico Padrão:"),
            ("tech_role", "Cargo / Formação:"),
            ("tech_registry", "Registro Profissional (CREA / MTE):"),
            ("max_return_days", "Limite máximo de retorno p/ Não Conformidade (dias):"),
            ("logo_path", "Arquivo do Logotipo Oficial (PNG fundo transparente):"),
        ]

        for key, label in fields:
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=20, pady=4)
            ctk.CTkLabel(row, text=label, font=FONT_SMALL, text_color=COLOR_TEXT, width=280, anchor="w").pack(side="left")
            entry = ctk.CTkEntry(row, font=FONT_BODY, height=36)
            entry.insert(0, cfg.get(key, "") or "")
            if not self.is_admin:
                entry.configure(state="disabled")
            entry.pack(side="left", fill="x", expand=True, padx=(8, 0))
            self.entries[key] = entry

            if key == "logo_path" and self.is_admin:
                ctk.CTkButton(
                    row,
                    text="Selecionar PNG",
                    font=FONT_SMALL,
                    fg_color=COLOR_PRIMARY,
                    width=120,
                    height=36,
                    command=self._pick_logo,
                ).pack(side="left", padx=(8, 0))

        if self.is_admin:
            ctk.CTkButton(
                card,
                text="Salvar Configurações da Empresa",
                font=FONT_BUTTON,
                fg_color=COLOR_ACCENT,
                hover_color=COLOR_ACCENT_HOVER,
                height=42,
                width=260,
                command=self._save_config,
            ).pack(anchor="e", padx=20, pady=(14, 18))
        else:
            ctk.CTkLabel(
                card,
                text="Modo somente leitura (perfil Vistoriador).",
                font=FONT_SMALL,
                text_color=COLOR_TEXT_MUTED,
            ).pack(anchor="e", padx=20, pady=(8, 16))

        # Cartão Privacidade e LGPD (Art. 18)
        lgpd_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        lgpd_card.pack(fill="x", padx=24, pady=(0, 24))

        ctk.CTkLabel(
            lgpd_card,
            text="Privacidade e Direitos do Titular (LGPD)",
            font=FONT_SECTION,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=20, pady=(16, 4))

        consent = self.db.get_latest_lgpd_consent()
        consent_txt = (
            f"Termo aceito em: {consent['accepted_at']} | Versão: {consent['terms_version']}"
            if consent
            else "Nenhum aceite registrado."
        )
        ctk.CTkLabel(lgpd_card, text=consent_txt, font=FONT_SMALL, text_color=COLOR_TEXT_MUTED).pack(
            anchor="w", padx=20, pady=(0, 12)
        )

        btn_grid = ctk.CTkFrame(lgpd_card, fg_color="transparent")
        btn_grid.pack(fill="x", padx=20, pady=(0, 18))
        btn_grid.grid_columnconfigure(0, weight=1, uniform="lgpd_btn")
        btn_grid.grid_columnconfigure(1, weight=1, uniform="lgpd_btn")

        ctk.CTkButton(
            btn_grid,
            text="Ver Termo e Privacidade",
            font=FONT_BUTTON,
            fg_color=COLOR_PRIMARY,
            height=40,
            command=self._open_terms,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 8), pady=(0, 8))

        ctk.CTkButton(
            btn_grid,
            text="Fornecedores e Licenças",
            font=FONT_BUTTON,
            fg_color="#2B6CB0",
            height=40,
            command=self._open_third_parties,
        ).grid(row=0, column=1, sticky="ew", padx=(8, 0), pady=(0, 8))

        ctk.CTkButton(
            btn_grid,
            text="Exportar Meus Dados (JSON)",
            font=FONT_BUTTON,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            height=40,
            command=self._export_data,
        ).grid(row=1, column=0, sticky="ew", padx=(0, 8))

        if self.is_admin:
            ctk.CTkButton(
                btn_grid,
                text="Apagar Dados Operacionais",
                font=FONT_BUTTON,
                fg_color=COLOR_DANGER,
                hover_color=COLOR_DANGER_HOVER,
                height=40,
                command=self._purge_data,
            ).grid(row=1, column=1, sticky="ew", padx=(8, 0))

    def _pick_logo(self) -> None:
        path = filedialog.askopenfilename(
            title="Selecione o logotipo PNG da FGS",
            filetypes=[("Imagens PNG", "*.png"), ("Imagens", "*.png;*.jpg;*.jpeg")],
        )
        if not path:
            return
        os.makedirs(DATA_DIR, exist_ok=True)
        ext = os.path.splitext(path)[1].lower()
        dest = os.path.join(DATA_DIR, f"logo_empresa{ext}")
        try:
            shutil.copy2(path, dest)
            self.entries["logo_path"].delete(0, "end")
            self.entries["logo_path"].insert(0, dest)
            messagebox.showinfo("Logo carregada", "Logotipo copiado para a pasta local. Clique em 'Salvar Configurações' para aplicar.")
        except Exception as exc:
            messagebox.showerror("Erro ao copiar logotipo", str(exc))

    def _save_config(self) -> None:
        data = {k: e.get().strip() for k, e in self.entries.items()}
        if not data["company_name"] or not data["cnpj"]:
            messagebox.showwarning("Campos obrigatórios", "Razão Social e CNPJ são obrigatórios.")
            return
        self.db.update_company_config(data, actor=self.current_user)
        messagebox.showinfo("Salvo", "Configurações da empresa atualizadas com sucesso.")

    def _open_terms(self) -> None:
        LgpdConsentDialog(self.winfo_toplevel(), self.db, read_only=True)

    def _open_third_parties(self) -> None:
        win = ctk.CTkToplevel(self.winfo_toplevel())
        win.title("Fornecedores, Terceiros e Licenças (LGPD)")
        win.geometry("700x480")
        win.configure(fg_color=COLOR_BG_MAIN)
        win.transient(self.winfo_toplevel())
        win.grab_set()

        box = ctk.CTkTextbox(win, font=FONT_BODY, text_color=COLOR_TEXT, fg_color=COLOR_BG_CARD, wrap="word")
        box.pack(fill="both", expand=True, padx=16, pady=16)
        box.insert("1.0", THIRD_PARTIES_AND_LICENSES_TEXT)
        box.configure(state="disabled")

        ctk.CTkButton(win, text="Fechar", font=FONT_BUTTON, fg_color=COLOR_PRIMARY, command=win.destroy).pack(
            anchor="e", padx=16, pady=(0, 14)
        )

    def _export_data(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Exportar cópia dos dados locais (LGPD)",
            defaultextension=".json",
            initialfile="fgs_gro_nr1_dados_lgpd.json",
            filetypes=[("JSON", "*.json")],
        )
        if not path:
            return
        try:
            self.db.export_all_data_json(path, actor=self.current_user)
            messagebox.showinfo("Exportado", f"Dados exportados com sucesso para:\n{path}")
        except Exception as exc:
            messagebox.showerror("Erro na exportação", str(exc))

    def _activate_license(self) -> None:
        raw_key = self.e_license_key.get().strip().upper()
        ok, plan_tier, msg = validate_license_key(raw_key)
        if not ok:
            messagebox.showwarning("Chave inválida", msg)
            return
        self.db.update_license(raw_key, plan_tier, actor=self.current_user)
        spec = get_plan_spec(plan_tier)
        self.plan_label.configure(text=f"Plano Ativo: {spec['label']}   •   Versão instalada: v{APP_VERSION}")
        self.plan_summary_label.configure(text=format_plan_summary(plan_tier))
        messagebox.showinfo(
            "Licença Ativada",
            f"{msg}\n\nRecursos liberados:\n{format_plan_summary(plan_tier)}",
        )

    def _check_updates_manual(self) -> None:
        self.btn_check_update.configure(state="disabled", text="Verificando...")
        self.update_status_label.configure(text="Consultando servidor de atualizações...", text_color=COLOR_INFO)

        def worker() -> None:
            info = check_for_updates(APP_VERSION)
            self.after(0, lambda: self._on_update_check_done(info))

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_check_done(self, info: Dict[str, Any]) -> None:
        if not self.winfo_exists():
            return
        self.btn_check_update.configure(state="normal", text="Verificar Atualizações")
        if info.get("error"):
            self.update_status_label.configure(
                text=f"Não foi possível verificar agora (offline ou sem release publicada): {info['error'][:90]}",
                text_color=COLOR_TEXT_MUTED,
            )
            return
        if not info.get("available"):
            self.update_status_label.configure(
                text=f"Você já está na versão mais recente (v{APP_VERSION}).",
                text_color=COLOR_ACCENT,
            )
            return

        latest = info["latest_version"]
        notes = (info.get("release_notes") or "Melhorias e correções gerais.")[:500]
        self.update_status_label.configure(
            text=f"Nova versão disponível: {latest}!",
            text_color=COLOR_ACCENT,
        )
        if not info.get("download_url"):
            if messagebox.askyesno(
                f"Nova versão {latest}",
                f"A versão {latest} está disponível.\n\nNovidades:\n{notes}\n\nDeseja abrir a página de download?",
            ):
                webbrowser.open(info["html_url"])
            return

        if messagebox.askyesno(
            f"Atualizar para {latest}",
            f"Nova versão {latest} disponível!\n\nNovidades:\n{notes}\n\n"
            "Seus dados locais e PDFs serão 100% preservados.\nDeseja baixar e atualizar automaticamente agora?",
        ):
            self._start_download_update(info)

    def _start_download_update(self, info: Dict[str, Any]) -> None:
        self.btn_check_update.configure(state="disabled", text="Baixando...")
        self.update_status_label.configure(text="Baixando nova versão e validando integridade SHA-256...", text_color=COLOR_INFO)

        def worker() -> None:
            try:
                tmp_exe = download_and_prepare_update(info["download_url"], info.get("expected_sha256", ""))
                self.after(0, lambda: self._finish_apply_update(tmp_exe))
            except Exception as exc:
                self.after(0, lambda err=str(exc): self._on_update_error(err))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_apply_update(self, tmp_exe: str) -> None:
        try:
            apply_update_and_restart(tmp_exe)
            messagebox.showinfo(
                "Atualizando...",
                "Download concluído e verificado! O programa será fechado e reaberto automaticamente na nova versão.",
            )
            self.winfo_toplevel().destroy()
        except Exception as exc:
            self._on_update_error(str(exc))

    def _on_update_error(self, err: str) -> None:
        if not self.winfo_exists():
            return
        self.btn_check_update.configure(state="normal", text="Verificar Atualizações")
        self.update_status_label.configure(text=f"Falha na atualização: {err}", text_color=COLOR_DANGER)
        messagebox.showerror("Erro na Atualização", err)

    def _purge_data(self) -> None:
        confirm = messagebox.askyesno(
            "Confirmar Exclusão (LGPD)",
            "Deseja apagar definitivamente todas as visitas agendadas, inspeções, respostas e registros de fotos do banco local?\n\n"
            "Usuários, configurações da empresa e perguntas do checklist serão mantidos.",
        )
        if not confirm:
            return
        self.db.purge_operational_data(actor=self.current_user)
        messagebox.showinfo("Dados apagados", "Os registros operacionais foram removidos do banco local.")
