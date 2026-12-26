import os
import threading
import webbrowser
import customtkinter as ctk
from tkinter import messagebox
from typing import Dict, Any, Optional

from src.config import (
    APP_NAME,
    APP_TITLE,
    APP_VERSION,
    ASSETS_DIR,
    COLOR_ACCENT,
    COLOR_ACCENT_HOVER,
    COLOR_BG_CARD,
    COLOR_BG_MAIN,
    COLOR_PRIMARY,
    COLOR_PRIMARY_HOVER,
    COLOR_TEXT,
    COLOR_TEXT_MUTED,
)
from src.database import Database
from src.licensing import has_feature
from src.sync_service import CloudAutoSyncManager, LocalWifiSyncServer
from src.updater import apply_update_and_restart, check_for_updates, download_and_prepare_update
from src.ui.calendar_view import CalendarView
from src.ui.checklist_editor_view import ChecklistEditorView
from src.ui.clients_view import ClientsView
from src.ui.dashboard_view import DashboardView
from src.ui.inspection_summary_view import InspectionSummaryView
from src.ui.inspection_view import InspectionView
from src.ui.lgpd_dialog import LgpdConsentDialog
from src.ui.login_view import LoginView
from src.ui.settings_view import SettingsView
from src.ui.sync_view import SyncView
from src.ui.theme import FONT_BODY, FONT_BUTTON, FONT_SECTION, FONT_SMALL, FONT_TITLE, apply_theme
from src.ui.users_admin_view import UsersAdminView


class MainApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        apply_theme()
        self.db = Database()
        self.wifi_sync_server = LocalWifiSyncServer(self.db)
        self.cloud_sync_manager = CloudAutoSyncManager(self.db, interval_seconds=60)
        self.current_user: Optional[Dict[str, Any]] = None
        self.active_view = None
        self.nav_buttons: Dict[str, ctk.CTkButton] = {}
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        cfg = self.db.get_company_config()
        short_brand = (cfg.get("company_name") or APP_NAME).strip()
        self.title(f"{short_brand} — {APP_TITLE}")
        self.geometry("1180x740")
        self.minsize(980, 640)
        self.configure(fg_color=COLOR_BG_MAIN)

        icon_ico = os.path.join(ASSETS_DIR, "fgs_icon.ico")
        if os.path.exists(icon_ico):
            try:
                self.iconbitmap(icon_ico)
            except Exception:
                pass

        self.after(50, self._maximize_window)
        self.after(120, self._bootstrap)

    def _maximize_window(self) -> None:
        try:
            self.state("zoomed")
        except Exception:
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
            self.geometry(f"{sw}x{sh}+0+0")

    def _bootstrap(self) -> None:
        if not self.db.has_accepted_current_terms():
            dlg = LgpdConsentDialog(self, self.db, read_only=False)
            self.wait_window(dlg)
            if not dlg.accepted:
                self.destroy()
                return
        self._show_login()

    def _clear_root(self) -> None:
        for w in self.winfo_children():
            w.destroy()
        self.nav_buttons.clear()
        self.active_view = None

    def _show_login(self) -> None:
        self._clear_root()
        self.current_user = None
        login = LoginView(self, self.db, on_login_success=self._on_login_success)
        login.pack(fill="both", expand=True)

    def _on_login_success(self, user: Dict[str, Any]) -> None:
        self.current_user = user
        self._build_shell()
        self._maximize_window()
        self._navigate("dashboard")

    def _build_shell(self) -> None:
        self._clear_root()

        # Menu lateral (30% - Azul Engenharia)
        sidebar = ctk.CTkFrame(self, fg_color=COLOR_PRIMARY, corner_radius=0, width=250)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        ctk.CTkLabel(sidebar, text=APP_NAME, font=FONT_TITLE, text_color="#FFFFFF").pack(pady=(22, 2))
        ctk.CTkLabel(sidebar, text="NR-1 • GRO / PGR", font=FONT_SMALL, text_color="#CBD5E0").pack(pady=(0, 18))

        # Identificação do usuário logado
        user_box = ctk.CTkFrame(sidebar, fg_color="#142947", corner_radius=8)
        user_box.pack(fill="x", padx=14, pady=(0, 18))
        ctk.CTkLabel(
            user_box,
            text=self.current_user["full_name"],
            font=FONT_SECTION,
            text_color="#FFFFFF",
            wraplength=200,
        ).pack(anchor="w", padx=12, pady=(10, 2))
        ctk.CTkLabel(
            user_box,
            text=f"Perfil: {self.current_user['role']}",
            font=FONT_SMALL,
            text_color="#A0AEC0",
        ).pack(anchor="w", padx=12, pady=(0, 10))

        # Itens de navegação
        nav_items = [
            ("dashboard", "Início / Painel"),
            ("clients", "Empresas Clientes"),
            ("calendar", "Calendário de Visitas"),
            ("inspections", "Inspeções NR-1"),
            ("checklist", "Editor do Checklist NR-1"),
            ("sync", "Sincronização (Nuvem / PWA)"),
            ("settings", "Empresa e Privacidade"),
        ]
        if self.current_user["role"] == "ADM":
            nav_items.insert(6, ("users", "Usuários e Auditoria (ADM)"))

        for key, label in nav_items:
            btn = ctk.CTkButton(
                sidebar,
                text=label,
                font=FONT_BUTTON,
                anchor="w",
                height=42,
                corner_radius=8,
                fg_color="transparent",
                hover_color=COLOR_PRIMARY_HOVER,
                text_color="#FFFFFF",
                command=lambda k=key: self._navigate(k),
            )
            btn.pack(fill="x", padx=12, pady=3)
            self.nav_buttons[key] = btn

        # Rodapé do menu lateral
        ctk.CTkButton(
            sidebar,
            text="Sair / Trocar Usuário",
            font=FONT_SMALL,
            fg_color="#2D4A73",
            hover_color="#142947",
            height=36,
            command=self._logout,
        ).pack(side="bottom", fill="x", padx=14, pady=(6, 14))

        ctk.CTkLabel(
            sidebar,
            text=f"v{APP_VERSION} • Offline",
            font=FONT_SMALL,
            text_color="#A0AEC0",
        ).pack(side="bottom", pady=(0, 4))

        # Área principal (60% - Fundo Claro) com container superior opcional para aviso de atualização
        right_shell = ctk.CTkFrame(self, fg_color=COLOR_BG_MAIN, corner_radius=0)
        right_shell.pack(side="right", fill="both", expand=True)

        self.update_banner_host = ctk.CTkFrame(right_shell, fg_color=COLOR_BG_MAIN, height=0)
        self.update_banner_host.pack(fill="x")

        self.content_area = ctk.CTkFrame(right_shell, fg_color=COLOR_BG_MAIN, corner_radius=0)
        self.content_area.pack(fill="both", expand=True)

        # Verifica atualizacoes em segundo plano sem travar a tela (silencioso se offline)
        self.after(3000, self._schedule_update_check)

    def _schedule_update_check(self) -> None:
        def worker() -> None:
            info = check_for_updates(APP_VERSION)
            if info.get("available"):
                self.after(0, lambda: self._show_update_banner(info))

        threading.Thread(target=worker, name="gro-update-check", daemon=True).start()

    def _show_update_banner(self, info: Dict[str, Any]) -> None:
        if not self.winfo_exists() or not hasattr(self, "update_banner_host"):
            return
        for w in self.update_banner_host.winfo_children():
            w.destroy()

        latest = info.get("latest_version", "")
        banner = ctk.CTkFrame(self.update_banner_host, fg_color="#E6F4EA", corner_radius=0)
        banner.pack(fill="x")

        ctk.CTkLabel(
            banner,
            text=f"Nova versão disponível ({latest}) — seus dados locais serão preservados.",
            font=FONT_SMALL,
            text_color=COLOR_PRIMARY,
        ).pack(side="left", padx=16, pady=8)

        ctk.CTkButton(
            banner,
            text="Depois",
            font=FONT_SMALL,
            fg_color="transparent",
            text_color=COLOR_TEXT_MUTED,
            hover_color="#D1E7DD",
            width=64,
            height=28,
            command=banner.destroy,
        ).pack(side="right", padx=(4, 12), pady=6)

        ctk.CTkButton(
            banner,
            text="Ver novidades",
            font=FONT_SMALL,
            fg_color=COLOR_PRIMARY,
            hover_color=COLOR_PRIMARY_HOVER,
            width=105,
            height=28,
            command=lambda: messagebox.showinfo(
                f"Novidades da versão {latest}",
                (info.get("release_notes") or "Melhorias e correções gerais.")[:1200],
            ),
        ).pack(side="right", padx=4, pady=6)

        if info.get("download_url"):
            btn_upd = ctk.CTkButton(
                banner,
                text="Atualizar agora",
                font=FONT_SMALL,
                fg_color=COLOR_ACCENT,
                hover_color=COLOR_ACCENT_HOVER,
                width=118,
                height=28,
            )

            def _do_update() -> None:
                btn_upd.configure(state="disabled", text="Baixando...")

                def dl_worker() -> None:
                    try:
                        tmp_exe = download_and_prepare_update(info["download_url"], info.get("expected_sha256", ""))
                        self.after(0, lambda: _apply(tmp_exe))
                    except Exception as exc:
                        self.after(0, lambda err=str(exc): _fail(err))

                def _apply(tmp_exe: str) -> None:
                    try:
                        apply_update_and_restart(tmp_exe)
                        messagebox.showinfo(
                            "Atualizando...",
                            "Nova versão validada (SHA-256)! O programa será reiniciado automaticamente.",
                        )
                        self._on_close()
                    except Exception as exc:
                        _fail(str(exc))

                def _fail(err: str) -> None:
                    if btn_upd.winfo_exists():
                        btn_upd.configure(state="normal", text="Atualizar agora")
                    messagebox.showerror("Erro na Atualização", err)

                threading.Thread(target=dl_worker, daemon=True).start()

            btn_upd.configure(command=_do_update)
            btn_upd.pack(side="right", padx=4, pady=6)
        else:
            ctk.CTkButton(
                banner,
                text="Abrir página",
                font=FONT_SMALL,
                fg_color=COLOR_ACCENT,
                hover_color=COLOR_ACCENT_HOVER,
                width=100,
                height=28,
                command=lambda: webbrowser.open(info["html_url"]),
            ).pack(side="right", padx=4, pady=6)

    def _navigate(self, key: str, inspection_id: Optional[int] = None) -> None:
        for k, btn in self.nav_buttons.items():
            btn.configure(fg_color=COLOR_ACCENT if k == key else "transparent")

        for w in self.content_area.winfo_children():
            w.destroy()

        if key == "dashboard":
            cfg = self.db.get_company_config()
            plan_tier = (cfg.get("plan_tier") or "AVALIACAO").strip().upper()
            if not has_feature(plan_tier, "dashboard"):
                messagebox.showinfo(
                    "Recurso do Plano Profissional",
                    "O Dashboard Gerencial por Cliente está disponível a partir do plano Profissional.\n\n"
                    "Você pode ativar uma chave de upgrade em 'Empresa e Privacidade'.",
                )
                self._navigate("calendar")
                return
            self.active_view = DashboardView(self.content_area, self.db, self.current_user)
            self.active_view.pack(fill="both", expand=True)
        elif key == "clients":
            self.active_view = ClientsView(self.content_area, self.db, self.current_user)
            self.active_view.pack(fill="both", expand=True)
        elif key == "calendar":
            self.active_view = CalendarView(
                self.content_area,
                self.db,
                self.current_user,
                on_open_inspection=lambda iid: self._navigate("inspections", inspection_id=iid),
            )
            self.active_view.pack(fill="both", expand=True)
        elif key == "inspections":
            self.active_view = InspectionView(
                self.content_area,
                self.db,
                self.current_user,
                initial_inspection_id=inspection_id,
                on_open_summary=lambda iid: self._navigate("inspection_summary", inspection_id=iid),
            )
            self.active_view.pack(fill="both", expand=True)
        elif key == "inspection_summary":
            for k, btn in self.nav_buttons.items():
                btn.configure(fg_color=COLOR_ACCENT if k == "inspections" else "transparent")
            self.active_view = InspectionSummaryView(
                self.content_area,
                self.db,
                self.current_user,
                inspection_id=inspection_id,
                on_back=lambda: self._navigate("inspections"),
                on_edit_checklist=lambda iid: self._navigate("inspections", inspection_id=iid),
            )
            self.active_view.pack(fill="both", expand=True)
        elif key == "checklist":
            self.active_view = ChecklistEditorView(self.content_area, self.db, self.current_user)
            self.active_view.pack(fill="both", expand=True)
        elif key == "sync":
            self.active_view = SyncView(
                self.content_area,
                self.db,
                self.current_user,
                self.wifi_sync_server,
                self.cloud_sync_manager,
            )
            self.active_view.pack(fill="both", expand=True)
        elif key == "users":
            if self.current_user["role"] != "ADM":
                messagebox.showwarning("Acesso restrito", "Apenas administradores podem acessar esta área.")
                return
            self.active_view = UsersAdminView(self.content_area, self.db, self.current_user, self.cloud_sync_manager)
            self.active_view.pack(fill="both", expand=True)
        elif key == "settings":
            self.active_view = SettingsView(self.content_area, self.db, self.current_user)
            self.active_view.pack(fill="both", expand=True)

    def _build_dashboard(self) -> ctk.CTkScrollableFrame:
        frame = ctk.CTkScrollableFrame(self.content_area, fg_color=COLOR_BG_MAIN)
        frame.pack(fill="both", expand=True)

        cfg = self.db.get_company_config()
        clients_count = len(self.db.list_clients(only_active=True))
        visits_count = len([v for v in self.db.list_visits() if v["status"] in ("AGENDADA", "EM_ANDAMENTO")])
        insp_filter = None if self.current_user["role"] == "ADM" else self.current_user["id"]
        insp_count = len(self.db.list_inspections(inspector_id=insp_filter))

        ctk.CTkLabel(
            frame,
            text=f"Bem-vindo(a), {self.current_user['full_name']}",
            font=FONT_TITLE,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=24, pady=(20, 4))

        ctk.CTkLabel(
            frame,
            text=f"{cfg.get('company_name', '')}  •  CNPJ: {cfg.get('cnpj', '')}",
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
        ).pack(anchor="w", padx=24, pady=(0, 18))

        # Cards de resumo
        cards_row = ctk.CTkFrame(frame, fg_color="transparent")
        cards_row.pack(fill="x", padx=24, pady=(0, 18))

        for title, val, sub in [
            ("Empresas Clientes", str(clients_count), "Ativas no cadastro"),
            ("Visitas Abertas", str(visits_count), "Programadas / Extraordinárias"),
            ("Inspeções NR-1", str(insp_count), "Checklist sequencial"),
        ]:
            c = ctk.CTkFrame(cards_row, fg_color=COLOR_BG_CARD, corner_radius=10, height=110)
            c.pack(side="left", fill="x", expand=True, padx=(0, 12))
            c.pack_propagate(False)
            ctk.CTkLabel(c, text=title, font=FONT_SMALL, text_color=COLOR_TEXT_MUTED).pack(anchor="w", padx=16, pady=(14, 2))
            ctk.CTkLabel(c, text=val, font=("Segoe UI", 28, "bold"), text_color=COLOR_PRIMARY).pack(anchor="w", padx=16)
            ctk.CTkLabel(c, text=sub, font=FONT_SMALL, text_color=COLOR_ACCENT).pack(anchor="w", padx=16, pady=(0, 10))

        # Cartão de status do sistema
        info_card = ctk.CTkFrame(frame, fg_color=COLOR_BG_CARD, corner_radius=10)
        info_card.pack(fill="x", padx=24, pady=(0, 20))

        ctk.CTkLabel(info_card, text="Sistema Completo — NR-1 (GRO / PGR) • White-Label", font=FONT_SECTION, text_color=COLOR_PRIMARY).pack(
            anchor="w", padx=20, pady=(16, 6)
        )
        ctk.CTkLabel(
            info_card,
            text=(
                "✔ Cadastro de Empresas Clientes (ADM) e Calendário de Visitas Programadas e Extraordinárias (com trava de data).\n"
                "✔ Checklist NR-1 Sequencial (Portaria MTE nº 1.419/2024) com bloco psicossocial humanizado e proteção LGPD.\n"
                "✔ Evidências Fotográficas (Câmera + Anexo do PC) com carimbo automático de data/hora/setor e hash SHA-256.\n"
                "✔ Resumo Executivo, Plano de Ação (Pendentes e Ações Finalizadas) e Assinatura Dupla desenhada na tela.\n"
                "✔ Relatório PDF Profissional White-Label + Compartilhamento via WhatsApp + Sincronização Híbrida (Wi-Fi / Supabase)."
            ),
            font=FONT_BODY,
            text_color=COLOR_TEXT,
            justify="left",
        ).pack(anchor="w", padx=20, pady=(0, 18))

        return frame

    def _build_placeholder(self, key: str) -> ctk.CTkFrame:
        frame = ctk.CTkFrame(self.content_area, fg_color=COLOR_BG_MAIN)
        frame.pack(fill="both", expand=True)
        card = ctk.CTkFrame(frame, fg_color=COLOR_BG_CARD, corner_radius=10)
        card.pack(padx=32, pady=32, fill="x")

        title = "Calendário de Visitas Técnicas" if key == "calendar" else "Inspeções NR-1 (Checklist Sequencial)"
        ctk.CTkLabel(card, text=f"{title} — Previsto no Marco 2", font=FONT_TITLE, text_color=COLOR_PRIMARY).pack(
            anchor="w", padx=24, pady=(22, 8)
        )
        ctk.CTkLabel(
            card,
            text=(
                "Esta tela será construída no Marco 2, logo após você validar o Marco 1.\n"
                "Ela incluirá: agendamento de visitas (Empresa, Data, Contato e Vistoriador), "
                "bloqueio automático da data no dia agendado para o vistoriador e preenchimento sequencial do checklist NR-1."
            ),
            font=FONT_BODY,
            text_color=COLOR_TEXT_MUTED,
            justify="left",
            wraplength=760,
        ).pack(anchor="w", padx=24, pady=(0, 22))
        return frame

    def _logout(self) -> None:
        self.wifi_sync_server.stop()
        self.cloud_sync_manager.stop()
        if self.current_user:
            self.db.log_action(self.current_user["id"], self.current_user["username"], "LOGOUT", "Encerrou a sessão.")
        self._show_login()

    def _on_close(self) -> None:
        self.wifi_sync_server.stop()
        self.cloud_sync_manager.stop()
        self.destroy()
