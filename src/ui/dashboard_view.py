"""Dashboard Gerencial NR-1 com Gráfico de Rosca (Conformidade) + Barras Horizontais (Ações) + Filtro por Empresa."""

from __future__ import annotations

import tkinter as tk
import customtkinter as ctk
from typing import Any, Dict

from src.config import (
    COLOR_ACCENT,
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
from src.ui.theme import FONT_BODY, FONT_SECTION, FONT_SMALL, FONT_TITLE


class DashboardView(ctk.CTkScrollableFrame):
    def __init__(self, master, db: Database, current_user: Dict[str, Any]):
        super().__init__(master, fg_color=COLOR_BG_MAIN)
        self.db = db
        self.current_user = current_user
        self.selected_client = "Todas as Empresas"
        self._build_ui()

    def _clear(self) -> None:
        for w in self.winfo_children():
            w.destroy()

    def _build_ui(self) -> None:
        self._clear()
        cfg = self.db.get_company_config()
        insp_filter = None if self.current_user["role"] == "ADM" else self.current_user["id"]

        clients_count = len(self.db.list_clients(only_active=True))
        visits_count = len(
            [v for v in self.db.list_visits(inspector_id=insp_filter) if v["status"] in ("AGENDADA", "EM_ANDAMENTO")]
        )
        stats = self.db.get_dashboard_stats(
            client_name=self.selected_client,
            inspector_id=insp_filter,
        )

        # Cabeçalho
        ctk.CTkLabel(
            self,
            text=f"Bem-vindo(a), {self.current_user['full_name']}",
            font=FONT_TITLE,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=24, pady=(20, 4))

        ctk.CTkLabel(
            self,
            text=f"{cfg.get('company_name', '')}  •  CNPJ: {cfg.get('cnpj', '')}",
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
        ).pack(anchor="w", padx=24, pady=(0, 16))

        # Cards KPIs
        cards_row = ctk.CTkFrame(self, fg_color="transparent")
        cards_row.pack(fill="x", padx=24, pady=(0, 16))

        for title, val, sub, color in [
            ("Empresas Clientes", str(clients_count), "Ativas no cadastro", COLOR_PRIMARY),
            ("Visitas Abertas", str(visits_count), "Programadas / Extraordinárias", COLOR_INFO),
            ("Inspeções no Filtro", str(stats["inspections_count"]), self.selected_client, COLOR_PRIMARY),
            ("Conformidade Média", f"{stats['compliance_pct']}%", f"{stats['applicable']} itens avaliados", COLOR_ACCENT),
        ]:
            c = ctk.CTkFrame(cards_row, fg_color=COLOR_BG_CARD, corner_radius=10, height=104)
            c.pack(side="left", fill="x", expand=True, padx=(0, 10))
            c.pack_propagate(False)
            ctk.CTkLabel(c, text=title, font=FONT_SMALL, text_color=COLOR_TEXT_MUTED).pack(anchor="w", padx=14, pady=(12, 2))
            ctk.CTkLabel(c, text=val, font=("Segoe UI", 26, "bold"), text_color=color).pack(anchor="w", padx=14)
            ctk.CTkLabel(c, text=sub, font=FONT_SMALL, text_color=COLOR_TEXT_MUTED).pack(anchor="w", padx=14, pady=(0, 8))

        # Barra de filtro por Empresa Cliente (Bônus!)
        filter_bar = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        filter_bar.pack(fill="x", padx=24, pady=(0, 16))

        ctk.CTkLabel(
            filter_bar,
            text="Painel Gerencial NR-1  —  Filtrar por Empresa Cliente:",
            font=FONT_SECTION,
            text_color=COLOR_PRIMARY,
        ).pack(side="left", padx=(18, 10), pady=12)

        options = stats["client_options"]
        if self.selected_client not in options:
            self.selected_client = "Todas as Empresas"

        cb = ctk.CTkOptionMenu(
            filter_bar,
            values=options,
            font=FONT_BODY,
            fg_color=COLOR_PRIMARY,
            width=320,
            height=34,
            command=self._on_client_change,
        )
        cb.set(self.selected_client)
        cb.pack(side="left", pady=12)

        # ==================== OPÇÃO A: 2 GRÁFICOS LADO A LADO ====================
        charts_row = ctk.CTkFrame(self, fg_color="transparent")
        charts_row.pack(fill="x", padx=24, pady=(0, 18))

        # Esquerda: Gráfico de Rosca (Conformidade NR-1 Geral)
        left_card = ctk.CTkFrame(charts_row, fg_color=COLOR_BG_CARD, corner_radius=10)
        left_card.pack(side="left", fill="both", expand=True, padx=(0, 10))

        ctk.CTkLabel(
            left_card,
            text="Panorama NR-1 — Distribuição de Itens",
            font=FONT_SECTION,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=18, pady=(14, 4))

        self._draw_donut_chart(left_card, stats)

        # Direita: Gráfico de Barras Horizontais (Malha Fechada de Ações)
        right_card = ctk.CTkFrame(charts_row, fg_color=COLOR_BG_CARD, corner_radius=10)
        right_card.pack(side="left", fill="both", expand=True, padx=(10, 0))

        ctk.CTkLabel(
            right_card,
            text="Malha Fechada — Status do Plano de Ação",
            font=FONT_SECTION,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=18, pady=(14, 4))

        self._draw_actions_chart(right_card, stats)

        # Cartão discreto de resumo do sistema
        info_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        info_card.pack(fill="x", padx=24, pady=(0, 24))
        ctk.CTkLabel(
            info_card,
            text=(
                "Sistema NR-1 (GRO / PGR) • White-Label • 100% Offline-First  |  "
                "Trava de data para vistoriadores  •  Checklist psicossocial humanizado (LGPD)  •  "
                "Retorno automático de não conformidades  •  PDF com gráfico empilhado e assinatura dupla."
            ),
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
            wraplength=980,
            justify="left",
        ).pack(anchor="w", padx=18, pady=12)

    def _on_client_change(self, choice: str) -> None:
        self.selected_client = choice
        self._build_ui()

    def _draw_donut_chart(self, parent: ctk.CTkFrame, stats: Dict[str, Any]) -> None:
        sc = stats["status_counts"]
        total_all = sum(sc.values())

        body = ctk.CTkFrame(parent, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=16, pady=(6, 16))

        canvas = tk.Canvas(body, width=210, height=210, bg="#FFFFFF", highlightthickness=0)
        canvas.pack(side="left", padx=(6, 18), pady=6)

        cx, cy, r_out, r_in = 105, 105, 86, 52
        bbox = (cx - r_out, cy - r_out, cx + r_out, cy + r_out)

        segments = [
            ("Conformes", sc["CONFORME"], COLOR_ACCENT),
            ("Parciais", sc["PARCIAL"], COLOR_WARNING),
            ("Não Conformes", sc["NAO_CONFORME"], COLOR_DANGER),
            ("Não Aplicável (N/A)", sc["NA"], "#94A3B8"),
        ]

        if total_all == 0:
            canvas.create_oval(bbox, fill="#E2E8F0", outline="#CBD5E0", width=1)
        else:
            start = 90.0
            non_zero = [s for s in segments if s[1] > 0]
            if len(non_zero) == 1:
                canvas.create_oval(bbox, fill=non_zero[0][2], outline="#FFFFFF", width=2)
            else:
                for _lbl, val, color in non_zero:
                    extent = -(val / float(total_all)) * 360.0
                    canvas.create_arc(bbox, start=start, extent=extent, fill=color, outline="#FFFFFF", width=2)
                    start += extent

        # Furo central (rosca)
        canvas.create_oval(cx - r_in, cy - r_in, cx + r_in, cy + r_in, fill="#FFFFFF", outline="#FFFFFF")
        pct_text = f"{stats['compliance_pct']}%" if stats["applicable"] > 0 else "—"
        canvas.create_text(cx, cy - 6, text=pct_text, font=("Segoe UI", 18, "bold"), fill=COLOR_PRIMARY)
        canvas.create_text(cx, cy + 16, text="Conformidade", font=("Segoe UI", 9), fill=COLOR_TEXT_MUTED)

        # Legenda numérica ao lado
        leg = ctk.CTkFrame(body, fg_color="transparent")
        leg.pack(side="left", fill="both", expand=True, pady=12)

        for lbl, val, color in segments:
            pct = f" ({round(val * 100.0 / total_all, 1)}%)" if total_all > 0 else ""
            row = ctk.CTkFrame(leg, fg_color="#F8FAFC", corner_radius=6)
            row.pack(fill="x", pady=4)
            ctk.CTkLabel(row, text="●", font=("Segoe UI", 16), text_color=color, width=22).pack(side="left", padx=(8, 4))
            ctk.CTkLabel(row, text=lbl, font=FONT_SMALL, text_color=COLOR_TEXT).pack(side="left", pady=6)
            ctk.CTkLabel(row, text=f"{val}{pct}", font=("Segoe UI", 12, "bold"), text_color=COLOR_PRIMARY).pack(
                side="right", padx=10, pady=6
            )

    def _draw_actions_chart(self, parent: ctk.CTkFrame, stats: Dict[str, Any]) -> None:
        ac = stats["action_counts"]
        total_act = stats["total_actions"]

        body = ctk.CTkFrame(parent, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=18, pady=(8, 16))

        if total_act == 0:
            ctk.CTkLabel(
                body,
                text="Nenhuma ação corretiva registrada para o filtro selecionado.\n\nAssim que houver itens Não Conformes ou Parciais, o acompanhamento de Pendentes, Em Andamento e Finalizadas aparecerá aqui.",
                font=FONT_SMALL,
                text_color=COLOR_TEXT_MUTED,
                wraplength=360,
                justify="left",
            ).pack(anchor="w", pady=28)
            return

        canvas = tk.Canvas(body, width=410, height=165, bg="#FFFFFF", highlightthickness=0)
        canvas.pack(fill="x", pady=(4, 8))

        bars = [
            ("Pendentes", ac["PENDENTE"], COLOR_DANGER),
            ("Em Andamento", ac["EM_ANDAMENTO"], COLOR_WARNING),
            ("Finalizadas", ac["FINALIZADA"], COLOR_ACCENT),
        ]
        max_val = max(total_act, 1)
        bar_max_w = 235
        x0 = 118

        for idx, (label, val, color) in enumerate(bars):
            y = 20 + idx * 48
            canvas.create_text(x0 - 10, y + 13, text=label, anchor="e", font=("Segoe UI", 10, "bold"), fill=COLOR_TEXT)
            # Trilho de fundo
            canvas.create_rectangle(x0, y, x0 + bar_max_w, y + 26, fill="#EDF2F7", outline="")
            # Barra preenchida proporcional ao total de ações
            w = int((val / float(max_val)) * bar_max_w)
            if w > 0:
                canvas.create_rectangle(x0, y, x0 + max(w, 6), y + 26, fill=color, outline="")
            pct = round(val * 100.0 / total_act, 1)
            canvas.create_text(
                x0 + bar_max_w + 10,
                y + 13,
                text=f"{val} ({pct}%)",
                anchor="w",
                font=("Segoe UI", 10, "bold"),
                fill=COLOR_PRIMARY,
            )

        # Rodapé de taxa de resolução
        res_box = ctk.CTkFrame(body, fg_color="#F0FDF4", corner_radius=8)
        res_box.pack(fill="x", pady=(4, 0))
        ctk.CTkLabel(
            res_box,
            text=f"✔ Taxa de Resolução do Plano de Ação: {stats['resolved_pct']}%  ({ac['FINALIZADA']} de {total_act} ações finalizadas)",
            font=FONT_SMALL,
            text_color=COLOR_ACCENT,
        ).pack(anchor="w", padx=12, pady=8)
