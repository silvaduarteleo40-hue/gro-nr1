import json
import threading
from urllib.parse import urlencode
import customtkinter as ctk
from tkinter import messagebox
from typing import Any, Dict, Optional

from src.config import (
    COLOR_ACCENT,
    COLOR_ACCENT_HOVER,
    COLOR_BG_CARD,
    COLOR_BG_MAIN,
    COLOR_DANGER,
    COLOR_DANGER_HOVER,
    COLOR_INFO,
    COLOR_PRIMARY,
    COLOR_PRIMARY_HOVER,
    COLOR_TEXT,
    COLOR_TEXT_MUTED,
    COLOR_WARNING,
    DEFAULT_PWA_URL,
    DEFAULT_SUPABASE_ANON_KEY,
    DEFAULT_SUPABASE_URL,
)
from src.database import Database
from src.sync_service import CloudAutoSyncManager, LocalWifiSyncServer, SupabaseCloudSyncClient
from src.ui.theme import FONT_BODY, FONT_BUTTON, FONT_SECTION, FONT_SMALL, FONT_TITLE


class SyncView(ctk.CTkScrollableFrame):
    """Painel de Sincronizacao Hibrida (Opcao A: Wi-Fi Local + Opcao C: Supabase)."""

    def __init__(
        self,
        master,
        db: Database,
        current_user: Dict[str, Any],
        wifi_server: LocalWifiSyncServer,
        cloud_sync_manager: Optional[CloudAutoSyncManager] = None,
    ):
        super().__init__(master, fg_color=COLOR_BG_MAIN)
        self.db = db
        self.current_user = current_user
        self.wifi_server = wifi_server
        self.cloud_sync_manager = cloud_sync_manager
        self._qr_image_ref = None
        self._pwa_qr_image_ref = None
        self._build_ui()

    def _clear(self) -> None:
        for w in self.winfo_children():
            w.destroy()

    def _build_ui(self) -> None:
        self._clear()
        state = self.db.get_sync_state()
        pending = self.db.get_pending_sync_counts()
        total_pending = sum(pending.values())

        ctk.CTkLabel(
            self,
            text="Sincronização Híbrida (PC ↔ APK Android)",
            font=FONT_TITLE,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=24, pady=(18, 4))

        ctk.CTkLabel(
            self,
            text=(
                "Sincronize automaticamente pela nuvem (Supabase / 4G) ou use o Modo Wi-Fi Local "
                "no escritório sem depender de internet."
            ),
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
            wraplength=820,
        ).pack(anchor="w", padx=24, pady=(0, 14))

        # ==================== CARTAO 1: RESUMO & PENDENCIAS ====================
        status_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        status_card.pack(fill="x", padx=24, pady=(0, 14))

        ctk.CTkLabel(
            status_card,
            text="Status desta Base Master (PC)",
            font=FONT_SECTION,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=20, pady=(14, 6))

        summary_txt = (
            f"ID do PC: {state.get('device_id', '-')[:13]}...  |  "
            f"Registros pendentes de envio: {total_pending}\n"
            f"Última sincronização Nuvem (4G/Internet): {state.get('last_cloud_sync_at') or 'Nunca'}\n"
            f"Última sincronização Wi-Fi Local: {state.get('last_local_sync_at') or 'Nunca'}"
        )
        ctk.CTkLabel(
            status_card,
            text=summary_txt,
            font=FONT_BODY,
            text_color=COLOR_TEXT,
            justify="left",
        ).pack(anchor="w", padx=20, pady=(0, 14))

        # ==================== CARTAO 2: OPCAO A (WI-FI LOCAL) ====================
        wifi_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        wifi_card.pack(fill="x", padx=24, pady=(0, 14))

        ctk.CTkLabel(
            wifi_card,
            text="Opção A — Sincronização Direta via Wi-Fi Local (Sem Internet)",
            font=FONT_SECTION,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=20, pady=(14, 4))

        ctk.CTkLabel(
            wifi_card,
            text=(
                "Ative somente quando o celular do vistoriador estiver no mesmo Wi-Fi do escritório. "
                "Cada foto recebida é validada por hash SHA-256 antes de liberar a limpeza no celular."
            ),
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
            wraplength=800,
            justify="left",
        ).pack(anchor="w", padx=20, pady=(0, 10))

        btn_row = ctk.CTkFrame(wifi_card, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(0, 10))

        if not self.wifi_server.is_running:
            ctk.CTkButton(
                btn_row,
                text="Iniciar Servidor Wi-Fi Local (Gerar PIN / QR)",
                font=FONT_BUTTON,
                fg_color=COLOR_ACCENT,
                hover_color=COLOR_ACCENT_HOVER,
                height=38,
                command=self._start_wifi_server,
            ).pack(side="left")
        else:
            ctk.CTkButton(
                btn_row,
                text="Parar Servidor Wi-Fi Local",
                font=FONT_BUTTON,
                fg_color=COLOR_DANGER,
                hover_color=COLOR_DANGER_HOVER,
                height=38,
                command=self._stop_wifi_server,
            ).pack(side="left")

            ctk.CTkButton(
                btn_row,
                text="Atualizar Pendências",
                font=FONT_SMALL,
                fg_color=COLOR_PRIMARY,
                hover_color=COLOR_PRIMARY_HOVER,
                height=38,
                command=self._build_ui,
            ).pack(side="left", padx=(10, 0))

            pair = self.wifi_server.pairing_payload()
            pair_url = pair.get("url") or f"http://{pair['host']}:{pair['port']}/"

            info_box = ctk.CTkFrame(wifi_card, fg_color="#F0FDF4", corner_radius=8)
            info_box.pack(fill="x", padx=20, pady=(4, 14))

            body_row = ctk.CTkFrame(info_box, fg_color="transparent")
            body_row.pack(fill="x", padx=16, pady=14)

            # Coluna esquerda: QR Code visual grande apontando para a pagina do app mobile
            qr_col = ctk.CTkFrame(body_row, fg_color="#FFFFFF", corner_radius=10)
            qr_col.pack(side="left", padx=(0, 18), pady=2)
            qr_rendered = self._try_render_qr(qr_col, pair_url)
            if not qr_rendered:
                ctk.CTkLabel(
                    qr_col,
                    text="QR Code indisponível\n(instale qrcode)",
                    font=FONT_SMALL,
                    text_color=COLOR_TEXT_MUTED,
                ).pack(padx=16, pady=24)

            # Coluna direita: instrucoes diretas para o vistoriador
            txt_col = ctk.CTkFrame(body_row, fg_color="transparent")
            txt_col.pack(side="left", fill="both", expand=True)

            ctk.CTkLabel(
                txt_col,
                text="Aponte a câmera do celular para o QR Code",
                font=("Segoe UI", 16, "bold"),
                text_color=COLOR_PRIMARY,
                justify="left",
            ).pack(anchor="w", pady=(0, 6))

            ctk.CTkLabel(
                txt_col,
                text=(
                    "1. Conecte o celular no mesmo Wi-Fi deste computador.\n"
                    "2. Leia o QR Code ao lado para abrir o app FGS Campo já preenchido.\n"
                    "3. Se o Windows pedir permissão de Firewall, marque 'Redes privadas' e permita."
                ),
                font=FONT_SMALL,
                text_color=COLOR_TEXT,
                justify="left",
                wraplength=460,
            ).pack(anchor="w", pady=(0, 10))

            ctk.CTkLabel(
                txt_col,
                text=(
                    f"Endereço: http://{pair['host']}:{pair['port']}\n"
                    f"PIN temporário (6 dígitos): {pair['pin']}"
                ),
                font=("Segoe UI", 13, "bold"),
                text_color=COLOR_ACCENT,
                justify="left",
            ).pack(anchor="w", pady=(0, 8))

            url_entry = ctk.CTkEntry(txt_col, font=FONT_SMALL)
            url_entry.insert(0, pair_url)
            url_entry.configure(state="readonly")
            url_entry.pack(fill="x", pady=(0, 4))

        # ==================== CARTAO 3: OPCAO C (NUVEM SUPABASE) ====================
        cloud_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        cloud_card.pack(fill="x", padx=24, pady=(0, 14))

        ctk.CTkLabel(
            cloud_card,
            text="Opção C — Sincronização em Nuvem (Supabase / Auto-Sync 4G)",
            font=FONT_SECTION,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=20, pady=(14, 4))

        ctk.CTkLabel(
            cloud_card,
            text=(
                "Informe a URL pública do projeto Supabase da FGS Engenharia. A chave 'anon' e sua "
                "senha de acesso ficam apenas na sessão atual (nunca salvas em texto puro no banco)."
            ),
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
            wraplength=800,
            justify="left",
        ).pack(anchor="w", padx=20, pady=(0, 10))

        form = ctk.CTkFrame(cloud_card, fg_color="transparent")
        form.pack(fill="x", padx=20, pady=(0, 12))

        ctk.CTkLabel(form, text="URL do Projeto Supabase:", font=FONT_SMALL, text_color=COLOR_TEXT).grid(
            row=0, column=0, sticky="w", pady=4
        )
        self.cloud_url_entry = ctk.CTkEntry(form, width=480, placeholder_text="https://SEU-PROJETO.supabase.co")
        default_url = (state.get("cloud_url") or DEFAULT_SUPABASE_URL).strip()
        self.cloud_url_entry.insert(0, default_url)
        self.cloud_url_entry.grid(row=0, column=1, sticky="w", padx=(10, 8), pady=4)

        ctk.CTkButton(
            form,
            text="Salvar URL",
            font=FONT_SMALL,
            width=110,
            fg_color=COLOR_PRIMARY,
            hover_color=COLOR_PRIMARY_HOVER,
            command=self._save_cloud_url,
        ).grid(row=0, column=2, padx=4, pady=4)

        ctk.CTkLabel(form, text="Chave Pública (anon key):", font=FONT_SMALL, text_color=COLOR_TEXT).grid(
            row=1, column=0, sticky="w", pady=4
        )
        self.anon_key_entry = ctk.CTkEntry(form, width=480, show="*", placeholder_text="sb_publishable_... / eyJ...")
        default_anon = (
            (self.cloud_sync_manager.anon_key if self.cloud_sync_manager else "") or DEFAULT_SUPABASE_ANON_KEY
        ).strip()
        if default_anon:
            self.anon_key_entry.insert(0, default_anon)
        self.anon_key_entry.grid(row=1, column=1, sticky="w", padx=(10, 8), pady=4)

        ctk.CTkLabel(form, text="E-mail (Auth Supabase):", font=FONT_SMALL, text_color=COLOR_TEXT).grid(
            row=2, column=0, sticky="w", pady=4
        )
        self.cloud_email_entry = ctk.CTkEntry(form, width=480, placeholder_text="usuario@empresa.com.br")
        if self.cloud_sync_manager and self.cloud_sync_manager.email:
            self.cloud_email_entry.insert(0, self.cloud_sync_manager.email)
        self.cloud_email_entry.grid(row=2, column=1, sticky="w", padx=(10, 8), pady=4)

        ctk.CTkLabel(form, text="Senha (Auth Supabase):", font=FONT_SMALL, text_color=COLOR_TEXT).grid(
            row=3, column=0, sticky="w", pady=4
        )
        self.cloud_pass_entry = ctk.CTkEntry(form, width=480, show="*", placeholder_text="Senha da conta na nuvem")
        self.cloud_pass_entry.grid(row=3, column=1, sticky="w", padx=(10, 8), pady=4)

        self.auto_sync_var = ctk.BooleanVar(
            value=(self.cloud_sync_manager.auto_enabled if self.cloud_sync_manager and self.cloud_sync_manager.last_sync_at else True)
        )
        ctk.CTkCheckBox(
            cloud_card,
            text="Manter Auto-Sync automático em segundo plano (a cada 60 segundos)",
            variable=self.auto_sync_var,
            font=FONT_SMALL,
            text_color=COLOR_TEXT,
        ).pack(anchor="w", padx=20, pady=(0, 8))

        if self.cloud_sync_manager and self.cloud_sync_manager.is_running:
            status_txt = (
                f"Auto-Sync ATIVO (60s) • Último às {self.cloud_sync_manager.last_sync_at} — "
                f"{self.cloud_sync_manager.last_summary}"
            )
            if self.cloud_sync_manager.last_error:
                status_txt += f" | Aviso: {self.cloud_sync_manager.last_error[:90]}"
            status_color = COLOR_ACCENT if not self.cloud_sync_manager.last_error else COLOR_WARNING
        else:
            status_txt = "URL e chave pública pré-configuradas. Informe seu e-mail e senha para conectar e ativar o Auto-Sync."
            status_color = COLOR_INFO

        self.cloud_status_label = ctk.CTkLabel(
            cloud_card,
            text=status_txt,
            font=FONT_SMALL,
            text_color=status_color,
            wraplength=820,
            justify="left",
        )
        self.cloud_status_label.pack(anchor="w", padx=20, pady=(0, 8))

        cloud_btn_row = ctk.CTkFrame(cloud_card, fg_color="transparent")
        cloud_btn_row.pack(anchor="w", padx=20, pady=(0, 16))

        self.cloud_sync_btn = ctk.CTkButton(
            cloud_btn_row,
            text="Sincronizar com Supabase Agora",
            font=FONT_BUTTON,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            height=38,
            command=self._run_cloud_sync,
        )
        self.cloud_sync_btn.pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            cloud_btn_row,
            text="Gerar QR Code para Celular (PWA)",
            font=FONT_BUTTON,
            fg_color=COLOR_PRIMARY,
            hover_color=COLOR_PRIMARY_HOVER,
            height=38,
            command=self._show_pwa_cloud_qr,
        ).pack(side="left", padx=(0, 10))

        if self.cloud_sync_manager and self.cloud_sync_manager.is_running:
            ctk.CTkButton(
                cloud_btn_row,
                text="Pausar Auto-Sync",
                font=FONT_SMALL,
                fg_color=COLOR_DANGER,
                hover_color=COLOR_DANGER_HOVER,
                height=38,
                command=self._pause_cloud_auto,
            ).pack(side="left")

        # ==================== CARTAO 4: HISTORICO DE SINCRONIZACOES ====================
        logs_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        logs_card.pack(fill="x", padx=24, pady=(0, 24))

        ctk.CTkLabel(
            logs_card,
            text="Histórico Recente de Sincronizações",
            font=FONT_SECTION,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=20, pady=(14, 8))

        logs = self.db.list_sync_logs(limit=12)
        if not logs:
            ctk.CTkLabel(
                logs_card,
                text="Nenhuma sincronização registrada ainda.",
                font=FONT_SMALL,
                text_color=COLOR_TEXT_MUTED,
            ).pack(anchor="w", padx=20, pady=(0, 14))
        else:
            for lg in logs:
                line = (
                    f"[{lg['created_at']}]  {lg['channel']} ({lg['direction']})  •  {lg['status']}  |  "
                    f"Enviados: {lg['records_pushed']}  Recebidos: {lg['records_pulled']}  "
                    f"Arquivos: {lg['files_transferred']}  —  {lg['details']}"
                )
                ctk.CTkLabel(
                    logs_card,
                    text=line,
                    font=FONT_SMALL,
                    text_color=COLOR_TEXT,
                    wraplength=820,
                    justify="left",
                ).pack(anchor="w", padx=20, pady=2)
            ctk.CTkLabel(logs_card, text="", height=8).pack()

    def _try_render_qr(self, parent: ctk.CTkFrame, content: str) -> bool:
        try:
            import qrcode

            qr = qrcode.QRCode(
                version=None,
                error_correction=qrcode.constants.ERROR_CORRECT_M,
                box_size=8,
                border=2,
            )
            qr.add_data(content)
            qr.make(fit=True)
            qr_img = qr.make_image(fill_color="#1B365D", back_color="#FFFFFF").convert("RGB").resize((220, 220))
            ctk_img = ctk.CTkImage(light_image=qr_img, dark_image=qr_img, size=(220, 220))
            self._qr_image_ref = ctk_img
            ctk.CTkLabel(parent, text="", image=ctk_img).pack(padx=10, pady=10)
            return True
        except Exception:
            return False

    def _start_wifi_server(self) -> None:
        try:
            self.wifi_server.start()
            self._build_ui()
        except Exception as exc:
            messagebox.showerror("Erro ao iniciar servidor Wi-Fi", f"Não foi possível abrir a porta local:\n{exc}")

    def _stop_wifi_server(self) -> None:
        self.wifi_server.stop()
        self._build_ui()

    def _save_cloud_url(self) -> None:
        url = self.cloud_url_entry.get().strip()
        if url and not url.startswith("https://"):
            messagebox.showwarning("URL inválida", "A URL do Supabase deve começar com https://")
            return
        self.db.update_cloud_config(url, actor=self.current_user)
        messagebox.showinfo("Salvo", "URL pública do Supabase salva com sucesso.")

    def _show_pwa_cloud_qr(self) -> None:
        url = self.cloud_url_entry.get().strip()
        anon = self.anon_key_entry.get().strip()
        if not url.startswith("https://") or not anon:
            messagebox.showwarning(
                "Dados incompletos",
                "Preencha a URL do Supabase (https://...) e a Chave Pública (anon key) antes de gerar o QR Code do celular.",
            )
            return

        self.db.update_cloud_config(url, actor=self.current_user)
        pwa_link = f"{DEFAULT_PWA_URL}#{urlencode({'sb_url': url, 'sb_key': anon})}"

        win = ctk.CTkToplevel(self)
        win.title("QR Code — Vincular Celular (PWA)")
        win.geometry("460x500")
        win.transient(self.winfo_toplevel())
        win.grab_set()

        ctk.CTkLabel(
            win,
            text="Vincular Celular ao Banco do PC (PWA)",
            font=FONT_SECTION,
            text_color=COLOR_PRIMARY,
        ).pack(pady=(16, 6))

        ctk.CTkLabel(
            win,
            text=(
                "1. Aponte a câmera do celular (Android ou iPhone) para o QR Code.\n"
                "2. Toque em 'Adicionar à tela inicial' para instalar o app offline.\n"
                "3. Entre apenas com o e-mail e senha do vistoriador."
            ),
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
            justify="left",
        ).pack(padx=20, pady=(0, 10))

        qr_box = ctk.CTkFrame(win, fg_color="#FFFFFF", corner_radius=10)
        qr_box.pack(pady=6)

        try:
            import qrcode

            qr = qrcode.QRCode(
                version=None,
                error_correction=qrcode.constants.ERROR_CORRECT_L,
                box_size=6,
                border=2,
            )
            qr.add_data(pwa_link)
            qr.make(fit=True)
            qr_img = qr.make_image(fill_color="#1B365D", back_color="#FFFFFF").convert("RGB").resize((240, 240))
            ctk_img = ctk.CTkImage(light_image=qr_img, dark_image=qr_img, size=(240, 240))
            self._pwa_qr_image_ref = ctk_img
            ctk.CTkLabel(qr_box, text="", image=ctk_img).pack(padx=12, pady=12)
        except Exception as exc:
            ctk.CTkLabel(qr_box, text=f"Não foi possível renderizar o QR Code:\n{exc}", font=FONT_SMALL).pack(
                padx=16, pady=16
            )

        def _copy_link() -> None:
            win.clipboard_clear()
            win.clipboard_append(pwa_link)
            messagebox.showinfo("Copiado", "Link de vinculação do PWA copiado para a área de transferência.", parent=win)

        ctk.CTkButton(
            win,
            text="Copiar Link para Enviar por WhatsApp",
            font=FONT_SMALL,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            command=_copy_link,
        ).pack(pady=(12, 6))

        ctk.CTkButton(
            win,
            text="Fechar",
            font=FONT_SMALL,
            fg_color=COLOR_TEXT_MUTED,
            command=win.destroy,
        ).pack(pady=(0, 12))

    def _pause_cloud_auto(self) -> None:
        if self.cloud_sync_manager:
            self.cloud_sync_manager.pause_auto()
        self._build_ui()

    def _run_cloud_sync(self) -> None:
        url = self.cloud_url_entry.get().strip()
        anon = self.anon_key_entry.get().strip()
        email = self.cloud_email_entry.get().strip()
        password = self.cloud_pass_entry.get()
        enable_auto = bool(self.auto_sync_var.get())

        if not url.startswith("https://") or not anon or not email or not password:
            messagebox.showwarning(
                "Dados incompletos",
                "Preencha URL (https://...), Chave Pública (anon), E-mail e Senha para sincronizar com o Supabase.",
            )
            return

        self.db.update_cloud_config(url, actor=self.current_user)
        self.cloud_sync_btn.configure(state="disabled")
        self.cloud_status_label.configure(text="Conectando ao Supabase e sincronizando...", text_color=COLOR_WARNING)

        def worker() -> None:
            try:
                if self.cloud_sync_manager is not None:
                    res = self.cloud_sync_manager.connect_and_sync(
                        url, anon, email, password, enable_auto=enable_auto
                    )
                else:
                    client = SupabaseCloudSyncClient(self.db, url, anon)
                    client.sign_in(email, password)
                    res = client.sync_now()
                suffix = " (Auto-Sync 60s ativado)" if enable_auto else ""
                msg = (
                    f"Sincronização concluída{suffix}! Enviados: {res['pushed']} | "
                    f"Recebidos: {res['pulled']} | Arquivos: {res['files_transferred']}"
                )
                self.after(0, lambda: self._on_cloud_done(True, msg))
            except Exception as exc:
                self.db.record_sync_log("CLOUD", "BIDIRECTIONAL", "ERROR", "SUPABASE", details=str(exc)[:240])
                self.after(0, lambda m=str(exc): self._on_cloud_done(False, m))

        threading.Thread(target=worker, daemon=True).start()

    def _on_cloud_done(self, ok: bool, msg: str) -> None:
        if not self.winfo_exists():
            return
        self.cloud_sync_btn.configure(state="normal")
        if ok:
            self.cloud_status_label.configure(text=msg, text_color=COLOR_ACCENT)
            messagebox.showinfo("Sincronização Nuvem", msg)
            self._build_ui()
        else:
            self.cloud_status_label.configure(text=f"Falha: {msg}", text_color=COLOR_DANGER)
            messagebox.showerror("Erro na Sincronização Nuvem", msg)
