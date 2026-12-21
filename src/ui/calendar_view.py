import calendar
from datetime import datetime
import customtkinter as ctk
from tkinter import messagebox, simpledialog
from typing import Callable, Dict, Any, List, Optional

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

MONTHS_PT = [
    "", "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
]
DAYS_PT = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]


def _br_to_iso(date_str: str) -> Optional[str]:
    """Converte DD/MM/AAAA para YYYY-MM-DD (ou aceita YYYY-MM-DD)."""
    s = date_str.strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def _iso_to_br(iso_str: str) -> str:
    try:
        return datetime.strptime(iso_str.strip(), "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        return iso_str


class CalendarView(ctk.CTkScrollableFrame):
    """Calendário de Visitas Técnicas (Programadas e Extraordinárias) com bloqueio de data para vistoriador."""

    def __init__(
        self,
        master,
        db: Database,
        current_user: Dict[str, Any],
        on_open_inspection: Callable[[int], None],
    ):
        super().__init__(master, fg_color=COLOR_BG_MAIN)
        self.db = db
        self.current_user = current_user
        self.is_admin = current_user["role"] == "ADM"
        self.on_open_inspection = on_open_inspection

        now = datetime.now()
        self.cur_year = now.year
        self.cur_month = now.month
        self.selected_date_iso: Optional[str] = None
        self.clients_map: Dict[str, Dict[str, Any]] = {}
        self.users_map: Dict[str, Optional[int]] = {}

        self._build_ui()

    def _build_ui(self) -> None:
        ctk.CTkLabel(
            self,
            text="Calendário de Visitas Técnicas (NR-1)",
            font=FONT_TITLE,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=24, pady=(18, 4))

        sub = (
            "Agende visitas Programadas ou Extraordinárias. No dia agendado, a data fica travada para o vistoriador."
            if self.is_admin
            else "Consulte suas visitas agendadas e inicie a inspeção NR-1. A data da visita é travada pelo agendamento."
        )
        ctk.CTkLabel(self, text=sub, font=FONT_SMALL, text_color=COLOR_TEXT_MUTED).pack(
            anchor="w", padx=24, pady=(0, 14)
        )

        # Formulário de agendamento (exclusivo ADM)
        if self.is_admin:
            self._build_schedule_form()

        # Cartão do Calendário Mensal
        cal_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        cal_card.pack(fill="x", padx=24, pady=(0, 16))

        nav_row = ctk.CTkFrame(cal_card, fg_color="transparent")
        nav_row.pack(fill="x", padx=20, pady=(14, 10))

        ctk.CTkButton(nav_row, text="◂ Mês Anterior", font=FONT_SMALL, fg_color=COLOR_PRIMARY, width=120, height=34, command=self._prev_month).pack(side="left")
        self.lbl_month = ctk.CTkLabel(nav_row, text="", font=FONT_SECTION, text_color=COLOR_PRIMARY)
        self.lbl_month.pack(side="left", expand=True)
        ctk.CTkButton(nav_row, text="Próximo Mês ▸", font=FONT_SMALL, fg_color=COLOR_PRIMARY, width=120, height=34, command=self._next_month).pack(side="right")

        # Legenda
        legend = ctk.CTkFrame(cal_card, fg_color="transparent")
        legend.pack(fill="x", padx=20, pady=(0, 6))
        ctk.CTkLabel(legend, text="● Azul: Programada", font=FONT_SMALL, text_color=COLOR_INFO).pack(side="left", padx=(0, 16))
        ctk.CTkLabel(legend, text="● Âmbar: Extraordinária", font=FONT_SMALL, text_color=COLOR_WARNING).pack(side="left", padx=(0, 16))
        ctk.CTkLabel(legend, text="● Verde: Concluída", font=FONT_SMALL, text_color=COLOR_ACCENT).pack(side="left")
        ctk.CTkButton(
            legend,
            text="Ver Mês Todo",
            font=FONT_SMALL,
            fg_color="#718096",
            height=26,
            width=110,
            command=self._clear_day_filter,
        ).pack(side="right")

        self.cal_grid = ctk.CTkFrame(cal_card, fg_color="transparent")
        self.cal_grid.pack(fill="x", padx=20, pady=(0, 16))

        # Lista de visitas do mês / dia selecionado
        list_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        list_card.pack(fill="x", padx=24, pady=(0, 24))

        self.lbl_list_title = ctk.CTkLabel(list_card, text="Visitas Agendadas", font=FONT_SECTION, text_color=COLOR_PRIMARY)
        self.lbl_list_title.pack(anchor="w", padx=20, pady=(14, 8))

        self.visits_container = ctk.CTkFrame(list_card, fg_color="transparent")
        self.visits_container.pack(fill="x", padx=20, pady=(0, 16))

        self._refresh_calendar()

    def _build_schedule_form(self) -> None:
        card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        card.pack(fill="x", padx=24, pady=(0, 16))

        ctk.CTkLabel(card, text="Agendar Nova Visita Técnica (ADM)", font=FONT_SECTION, text_color=COLOR_PRIMARY).pack(
            anchor="w", padx=20, pady=(14, 8)
        )

        clients = self.db.list_clients(only_active=True)
        self.clients_map = {c["name"]: c for c in clients}
        client_names = list(self.clients_map.keys()) or ["(Cadastre um cliente primeiro)"]

        users = [u for u in self.db.list_users() if u["active"]]
        self.users_map = {"Qualquer vistoriador": None}
        for u in users:
            self.users_map[f"{u['full_name']} ({u['role']})"] = u["id"]

        row1 = ctk.CTkFrame(card, fg_color="transparent")
        row1.pack(fill="x", padx=20, pady=4)

        ctk.CTkLabel(row1, text="Empresa:", font=FONT_SMALL, text_color=COLOR_TEXT).pack(side="left", padx=(0, 6))
        self.cb_client = ctk.CTkOptionMenu(
            row1,
            values=client_names,
            font=FONT_BODY,
            fg_color=COLOR_PRIMARY,
            width=300,
            height=36,
            command=self._on_client_selected,
        )
        self.cb_client.set(client_names[0])
        self.cb_client.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(row1, text="Tipo:", font=FONT_SMALL, text_color=COLOR_TEXT).pack(side="left", padx=(0, 6))
        self.cb_type = ctk.CTkOptionMenu(
            row1,
            values=["PROGRAMADA", "EXTRAORDINARIA"],
            font=FONT_BODY,
            fg_color=COLOR_INFO,
            width=170,
            height=36,
        )
        self.cb_type.set("PROGRAMADA")
        self.cb_type.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(row1, text="Data (DD/MM/AAAA):", font=FONT_SMALL, text_color=COLOR_TEXT).pack(side="left", padx=(0, 6))
        self.e_date = ctk.CTkEntry(row1, font=FONT_BODY, width=125, height=36)
        self.e_date.insert(0, datetime.now().strftime("%d/%m/%Y"))
        self.e_date.pack(side="left")

        row2 = ctk.CTkFrame(card, fg_color="transparent")
        row2.pack(fill="x", padx=20, pady=4)

        self.e_contact = ctk.CTkEntry(row2, placeholder_text="Nome do Contato na Empresa *", font=FONT_BODY, height=36)
        self.e_contact.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.e_contact_info = ctk.CTkEntry(row2, placeholder_text="Telefone / WhatsApp / E-mail *", font=FONT_BODY, height=36, width=230)
        self.e_contact_info.pack(side="left", padx=(0, 8))

        self.cb_inspector = ctk.CTkOptionMenu(
            row2,
            values=list(self.users_map.keys()),
            font=FONT_BODY,
            fg_color=COLOR_PRIMARY,
            width=220,
            height=36,
        )
        self.cb_inspector.set("Qualquer vistoriador")
        self.cb_inspector.pack(side="left")

        row3 = ctk.CTkFrame(card, fg_color="transparent")
        row3.pack(fill="x", padx=20, pady=(4, 14))
        self.e_notes = ctk.CTkEntry(row3, placeholder_text="Observações da visita (ex.: setor prioritário, motivo extraordinário...)", font=FONT_BODY, height=36)
        self.e_notes.pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(
            row3,
            text="+ Agendar Visita",
            font=FONT_BUTTON,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            width=165,
            height=36,
            command=self._schedule_visit,
        ).pack(side="right")

        # Preenche contato do primeiro cliente, se existir
        if clients:
            self._on_client_selected(clients[0]["name"])

    def _on_client_selected(self, client_name: str) -> None:
        cl = self.clients_map.get(client_name)
        if not cl:
            return
        self.e_contact.delete(0, "end")
        self.e_contact.insert(0, cl.get("contact_name", ""))
        self.e_contact_info.delete(0, "end")
        self.e_contact_info.insert(0, cl.get("contact_info", ""))

    def _schedule_visit(self) -> None:
        cl_name = self.cb_client.get()
        cl = self.clients_map.get(cl_name)
        if not cl:
            messagebox.showwarning("Cliente necessário", "Cadastre pelo menos uma empresa na aba 'Clientes' antes de agendar.")
            return

        iso_date = _br_to_iso(self.e_date.get())
        if not iso_date:
            messagebox.showwarning("Data inválida", "Informe a data no formato DD/MM/AAAA (ex.: 18/12/2026).")
            return

        contact_name = self.e_contact.get().strip()
        contact_info = self.e_contact_info.get().strip()
        if not contact_name or not contact_info:
            messagebox.showwarning("Contato obrigatório", "Informe o nome e o telefone/e-mail do contato da visita.")
            return

        vtype = self.cb_type.get()
        inspector_id = self.users_map.get(self.cb_inspector.get())
        notes = self.e_notes.get().strip()

        self.db.create_visit(
            client_id=cl["id"],
            client_name=cl["name"],
            client_cnpj=cl.get("cnpj", ""),
            contact_name=contact_name,
            contact_info=contact_info,
            visit_date=iso_date,
            visit_type=vtype,
            inspector_id=inspector_id,
            notes=notes,
            actor=self.current_user,
        )
        self.e_notes.delete(0, "end")

        # Atualiza mês exibido para o mês agendado
        dt = datetime.strptime(iso_date, "%Y-%m-%d")
        self.cur_year, self.cur_month = dt.year, dt.month
        self.selected_date_iso = None
        self._refresh_calendar()
        messagebox.showinfo("Visita Agendada", f"Visita {vtype} agendada para '{cl['name']}' em {_iso_to_br(iso_date)}.")

    def _prev_month(self) -> None:
        self.selected_date_iso = None
        if self.cur_month == 1:
            self.cur_month = 12
            self.cur_year -= 1
        else:
            self.cur_month -= 1
        self._refresh_calendar()

    def _next_month(self) -> None:
        self.selected_date_iso = None
        if self.cur_month == 12:
            self.cur_month = 1
            self.cur_year += 1
        else:
            self.cur_month += 1
        self._refresh_calendar()

    def _clear_day_filter(self) -> None:
        self.selected_date_iso = None
        self._refresh_calendar()

    def _select_day(self, iso_date: str) -> None:
        self.selected_date_iso = iso_date
        if self.is_admin and hasattr(self, "e_date"):
            self.e_date.delete(0, "end")
            self.e_date.insert(0, _iso_to_br(iso_date))
        self._refresh_calendar()

    def _refresh_calendar(self) -> None:
        ym = f"{self.cur_year:04d}-{self.cur_month:02d}"
        self.lbl_month.configure(text=f"{MONTHS_PT[self.cur_month]} / {self.cur_year}")

        inspector_filter = None if self.is_admin else self.current_user["id"]
        visits = self.db.list_visits(year_month=ym, inspector_id=inspector_filter)

        by_day: Dict[str, List[Dict[str, Any]]] = {}
        for v in visits:
            by_day.setdefault(v["visit_date"], []).append(v)

        for w in self.cal_grid.winfo_children():
            w.destroy()

        for col, dname in enumerate(DAYS_PT):
            self.cal_grid.grid_columnconfigure(col, weight=1)
            ctk.CTkLabel(self.cal_grid, text=dname, font=FONT_SMALL, text_color=COLOR_TEXT_MUTED).grid(
                row=0, column=col, pady=(0, 6)
            )

        cal = calendar.Calendar(firstweekday=0)
        today_iso = datetime.now().strftime("%Y-%m-%d")

        for r_idx, week in enumerate(cal.monthdayscalendar(self.cur_year, self.cur_month), start=1):
            for c_idx, day in enumerate(week):
                if day == 0:
                    ctk.CTkFrame(self.cal_grid, fg_color="transparent", height=48).grid(row=r_idx, column=c_idx, padx=3, pady=3, sticky="nsew")
                    continue

                iso = f"{self.cur_year:04d}-{self.cur_month:02d}-{day:02d}"
                day_visits = by_day.get(iso, [])

                if self.selected_date_iso == iso:
                    bg = COLOR_PRIMARY
                    fg = "#FFFFFF"
                elif day_visits:
                    has_extra = any(v["visit_type"] == "EXTRAORDINARIA" and v["status"] != "CANCELADA" for v in day_visits)
                    all_done = all(v["status"] == "CONCLUIDA" for v in day_visits)
                    bg = COLOR_ACCENT if all_done else (COLOR_WARNING if has_extra else COLOR_INFO)
                    fg = "#FFFFFF"
                elif iso == today_iso:
                    bg = "#E2E8F0"
                    fg = COLOR_PRIMARY
                else:
                    bg = "#F8FAFC"
                    fg = COLOR_TEXT

                lbl = f"{day}\n({len(day_visits)})" if day_visits else str(day)
                ctk.CTkButton(
                    self.cal_grid,
                    text=lbl,
                    font=FONT_SMALL,
                    fg_color=bg,
                    hover_color=COLOR_PRIMARY,
                    text_color=fg,
                    height=46,
                    corner_radius=6,
                    command=lambda d=iso: self._select_day(d),
                ).grid(row=r_idx, column=c_idx, padx=3, pady=3, sticky="nsew")

        # Atualiza lista abaixo
        if self.selected_date_iso:
            shown = by_day.get(self.selected_date_iso, [])
            self.lbl_list_title.configure(text=f"Visitas em {_iso_to_br(self.selected_date_iso)} ({len(shown)})")
        else:
            shown = visits
            self.lbl_list_title.configure(text=f"Visitas de {MONTHS_PT[self.cur_month]}/{self.cur_year} ({len(shown)})")

        self._render_visits_list(shown)

    def _render_visits_list(self, visits: List[Dict[str, Any]]) -> None:
        for w in self.visits_container.winfo_children():
            w.destroy()

        if not visits:
            ctk.CTkLabel(
                self.visits_container,
                text="Nenhuma visita agendada para o período selecionado.",
                font=FONT_BODY,
                text_color=COLOR_TEXT_MUTED,
            ).pack(anchor="w", pady=8)
            return

        for v in visits:
            row = ctk.CTkFrame(self.visits_container, fg_color="#F8FAFC", corner_radius=8)
            row.pack(fill="x", pady=5)

            type_color = COLOR_WARNING if v["visit_type"] == "EXTRAORDINARIA" else COLOR_INFO
            type_label = "EXTRAORDINÁRIA" if v["visit_type"] == "EXTRAORDINARIA" else "PROGRAMADA"
            notes_txt = f"\nObs.: {v['notes']}" if v["notes"] else ""

            info = (
                f"{_iso_to_br(v['visit_date'])}  —  {v['client_name']}\n"
                f"Contato: {v['contact_name']} ({v['contact_info']})  |  Vistoriador: {v['inspector_name']}  |  Status: {v['status']}{notes_txt}"
            )
            ctk.CTkLabel(row, text=info, font=FONT_SMALL, text_color=COLOR_TEXT, justify="left").pack(
                side="left", padx=12, pady=10, fill="x", expand=True
            )

            ctk.CTkLabel(
                row,
                text=type_label,
                font=FONT_SMALL,
                text_color=type_color,
            ).pack(side="left", padx=8)

            if v["status"] != "CANCELADA":
                btn_txt = "Abrir Inspeção" if v["status"] in ("EM_ANDAMENTO", "CONCLUIDA") else "Iniciar Inspeção NR-1"
                ctk.CTkButton(
                    row,
                    text=btn_txt,
                    font=FONT_SMALL,
                    fg_color=COLOR_ACCENT,
                    hover_color=COLOR_ACCENT_HOVER,
                    width=145,
                    height=32,
                    command=lambda vid=v["id"]: self._start_inspection(vid),
                ).pack(side="right", padx=(4, 10), pady=8)

            if self.is_admin and v["status"] == "AGENDADA":
                ctk.CTkButton(
                    row,
                    text="Reagendar",
                    font=FONT_SMALL,
                    fg_color=COLOR_PRIMARY,
                    width=90,
                    height=32,
                    command=lambda vis=v: self._reschedule(vis),
                ).pack(side="right", padx=4, pady=8)

                ctk.CTkButton(
                    row,
                    text="Cancelar",
                    font=FONT_SMALL,
                    fg_color=COLOR_DANGER,
                    width=80,
                    height=32,
                    command=lambda vid=v["id"]: self._cancel_visit(vid),
                ).pack(side="right", padx=4, pady=8)

    def _start_inspection(self, visit_id: int) -> None:
        try:
            insp_id = self.db.start_or_open_inspection_for_visit(visit_id, actor=self.current_user)
            self.on_open_inspection(insp_id)
        except Exception as exc:
            messagebox.showerror("Erro ao iniciar inspeção", str(exc))

    def _reschedule(self, visit: Dict[str, Any]) -> None:
        new_br = simpledialog.askstring(
            "Reagendar Visita (ADM)",
            f"Nova data para '{visit['client_name']}' (DD/MM/AAAA):",
            initialvalue=_iso_to_br(visit["visit_date"]),
            parent=self,
        )
        if not new_br:
            return
        iso = _br_to_iso(new_br)
        if not iso:
            messagebox.showwarning("Data inválida", "Use o formato DD/MM/AAAA.")
            return
        self.db.update_visit_status_or_date(visit["id"], actor=self.current_user, new_date=iso)
        self._refresh_calendar()

    def _cancel_visit(self, visit_id: int) -> None:
        if not messagebox.askyesno("Cancelar Visita", "Deseja cancelar esta visita agendada?"):
            return
        self.db.update_visit_status_or_date(visit_id, actor=self.current_user, new_status="CANCELADA")
        self._refresh_calendar()
