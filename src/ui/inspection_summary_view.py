"""Tela de Fechamento da Inspeção: Resumo Executivo, Ações Finalizadas, Assinatura Dupla, PDF e WhatsApp."""

from __future__ import annotations

from datetime import datetime, timedelta
import os
from urllib.parse import quote
import webbrowser
import customtkinter as ctk
from tkinter import messagebox
from typing import Any, Callable, Dict, List, Optional, Tuple

from src.config import (
    COLOR_ACCENT,
    COLOR_ACCENT_HOVER,
    COLOR_BG_CARD,
    COLOR_BG_MAIN,
    COLOR_DANGER,
    COLOR_INFO,
    COLOR_PRIMARY,
    COLOR_PRIMARY_HOVER,
    COLOR_TEXT,
    COLOR_TEXT_MUTED,
    COLOR_WARNING,
    REPORTS_DIR,
    SIGNATURES_DIR,
)
from src.database import Database
from src.pdf_generator import compute_inspection_metrics, generate_inspection_pdf
from src.ui.signature_pad import SignaturePadWidget
from src.ui.theme import FONT_BODY, FONT_BUTTON, FONT_SECTION, FONT_SMALL, FONT_TITLE


def _iso_to_br(iso_str: str) -> str:
    try:
        return datetime.strptime((iso_str or "").strip(), "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        return iso_str or "-"


def _parse_any_date(date_str: str) -> Optional[datetime]:
    s = (date_str or "").strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _compute_suggested_return(
    visit_date_iso: str,
    pending_actions: List[Tuple[Dict[str, Any], Dict[str, Any]]],
    max_return_days: int,
) -> Tuple[str, str, bool]:
    """Retorna (data_sugerida_br, data_limite_br, excedeu_limite)."""
    dt_base = _parse_any_date(visit_date_iso) or datetime.now()
    dt_limit = dt_base + timedelta(days=max(1, int(max_return_days or 30)))

    max_deadline: Optional[datetime] = None
    for _it, ans in pending_actions:
        dt_d = _parse_any_date(ans.get("action_deadline", ""))
        if dt_d and (max_deadline is None or dt_d > max_deadline):
            max_deadline = dt_d

    if max_deadline is None:
        return dt_limit.strftime("%d/%m/%Y"), dt_limit.strftime("%d/%m/%Y"), False

    if max_deadline.date() < dt_base.date():
        return dt_base.strftime("%d/%m/%Y"), dt_limit.strftime("%d/%m/%Y"), False

    if max_deadline.date() > dt_limit.date():
        return dt_limit.strftime("%d/%m/%Y"), dt_limit.strftime("%d/%m/%Y"), True

    return max_deadline.strftime("%d/%m/%Y"), dt_limit.strftime("%d/%m/%Y"), False


class InspectionSummaryView(ctk.CTkScrollableFrame):
    def __init__(
        self,
        master,
        db: Database,
        current_user: Dict[str, Any],
        inspection_id: int,
        on_back: Callable[[], None],
        on_edit_checklist: Callable[[int], None],
    ):
        super().__init__(master, fg_color=COLOR_BG_MAIN)
        self.db = db
        self.current_user = current_user
        self.inspection_id = inspection_id
        self.on_back = on_back
        self.on_edit_checklist = on_edit_checklist
        self.last_pdf_path = ""
        self._build_ui()

    def _clear(self) -> None:
        for w in self.winfo_children():
            w.destroy()

    def _build_ui(self) -> None:
        self._clear()
        insp = self.db.get_inspection(self.inspection_id)
        if not insp:
            self.on_back()
            return

        cfg = self.db.get_company_config()
        seq_items = self.db.get_checklist_sequence_for_inspection(self.inspection_id)
        answers_map = self.db.get_inspection_answers_map(self.inspection_id)
        sgg_actions = self.db.list_sgg_actions_for_client(insp.get("client_name", ""), only_active=True)
        sgg_answers_map = self.db.get_inspection_sgg_answers_map(self.inspection_id)
        metrics = compute_inspection_metrics(seq_items, answers_map, sgg_actions=sgg_actions, sgg_answers_map=sgg_answers_map)
        self.last_pdf_path = insp.get("pdf_path") or ""

        # Barra superior
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=24, pady=(16, 8))
        ctk.CTkButton(
            top,
            text="◂ Voltar para Lista",
            font=FONT_SMALL,
            fg_color="#718096",
            width=140,
            height=34,
            command=self.on_back,
        ).pack(side="left")

        ctk.CTkButton(
            top,
            text="Editar Checklist / Fotos",
            font=FONT_SMALL,
            fg_color=COLOR_PRIMARY,
            width=170,
            height=34,
            command=lambda: self.on_edit_checklist(self.inspection_id),
        ).pack(side="left", padx=8)

        ctk.CTkLabel(
            top,
            text=f"Fechamento — #{insp['id']} {insp['client_name']} ({_iso_to_br(insp['visit_date'])})",
            font=FONT_TITLE,
            text_color=COLOR_PRIMARY,
        ).pack(side="left", padx=12)

        # ==================== 1. RESUMO EXECUTIVO ====================
        kpi_row = ctk.CTkFrame(self, fg_color="transparent")
        kpi_row.pack(fill="x", padx=24, pady=(6, 14))

        c = metrics["counts"]
        for title, val, col in [
            ("Conformidade", f"{metrics['compliance_pct']}%", COLOR_PRIMARY),
            ("Conformes", str(c["CONFORME"]), COLOR_ACCENT),
            ("Não Conformes", str(c["NAO_CONFORME"]), COLOR_DANGER),
            ("Parciais", str(c["PARCIAL"]), COLOR_WARNING),
            ("Ações Finalizadas", str(len(metrics["finished_actions"])), COLOR_INFO),
        ]:
            card = ctk.CTkFrame(kpi_row, fg_color=COLOR_BG_CARD, corner_radius=10, height=94)
            card.pack(side="left", fill="x", expand=True, padx=(0, 8))
            card.pack_propagate(False)
            ctk.CTkLabel(card, text=title, font=FONT_SMALL, text_color=COLOR_TEXT_MUTED).pack(anchor="w", padx=12, pady=(12, 2))
            ctk.CTkLabel(card, text=val, font=("Segoe UI", 24, "bold"), text_color=col).pack(anchor="w", padx=12)

        # ==================== 2. PLANO DE AÇÃO (PENDENTES E FINALIZADAS) ====================
        act_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        act_card.pack(fill="x", padx=24, pady=(0, 14))

        ctk.CTkLabel(
            act_card,
            text=f"Plano de Ação — Pendentes / Em Andamento ({len(metrics['pending_actions'])}) e Finalizadas ({len(metrics['finished_actions'])})",
            font=FONT_SECTION,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=20, pady=(14, 8))

        if not metrics["pending_actions"] and not metrics["finished_actions"]:
            ctk.CTkLabel(
                act_card,
                text="Nenhuma ação corretiva registrada nesta inspeção.",
                font=FONT_SMALL,
                text_color=COLOR_TEXT_MUTED,
            ).pack(anchor="w", padx=20, pady=(0, 14))
        else:
            for it, ans in metrics["pending_actions"]:
                self._render_action_row(act_card, it, ans, finished=False)
            for it, ans in metrics["finished_actions"]:
                self._render_action_row(act_card, it, ans, finished=True)
            ctk.CTkLabel(act_card, text="", height=8).pack()

        # ==================== 2.5. AGENDAMENTO DE RETORNO (SE HOUVER PENDÊNCIAS) ====================
        self.var_schedule_return = ctk.BooleanVar(value=bool(metrics["pending_actions"]))
        self.e_return_date: Optional[ctk.CTkEntry] = None

        if metrics["pending_actions"]:
            max_days = int(cfg.get("max_return_days") or 30)
            sugg_br, limit_br, exceeded = _compute_suggested_return(
                insp.get("visit_date", ""),
                metrics["pending_actions"],
                max_days,
            )
            saved_ret = _iso_to_br(insp["return_visit_date"]) if insp.get("return_visit_date") else sugg_br

            ret_card = ctk.CTkFrame(self, fg_color="#EBF8FF", corner_radius=10)
            ret_card.pack(fill="x", padx=24, pady=(0, 14))

            ctk.CTkLabel(
                ret_card,
                text="📅 Agendamento da Visita de Retorno (Não Conformidades / Comum Acordo)",
                font=FONT_SECTION,
                text_color=COLOR_PRIMARY,
            ).pack(anchor="w", padx=20, pady=(12, 4))

            ret_row = ctk.CTkFrame(ret_card, fg_color="transparent")
            ret_row.pack(fill="x", padx=20, pady=4)

            ctk.CTkCheckBox(
                ret_row,
                text="Agendar retorno automático no Calendário ao assinar:",
                variable=self.var_schedule_return,
                font=FONT_BODY,
                text_color=COLOR_TEXT,
                fg_color=COLOR_ACCENT,
            ).pack(side="left", padx=(0, 10))

            self.e_return_date = ctk.CTkEntry(ret_row, font=FONT_BODY, width=130, height=34)
            self.e_return_date.insert(0, saved_ret)
            self.e_return_date.pack(side="left", padx=(0, 10))

            limit_msg = f"Limite técnico do ADM: {max_days} dias (até {limit_br})"
            if exceeded:
                limit_msg += "  ⚠ Maior prazo do plano excedia o limite e foi ajustado ao teto!"
            ctk.CTkLabel(
                ret_row,
                text=limit_msg,
                font=FONT_SMALL,
                text_color=COLOR_DANGER if exceeded else COLOR_INFO,
            ).pack(side="left")

            already_txt = (
                f"✔ Retorno já agendado no Calendário (Visita #{insp['return_visit_id']}) para {_iso_to_br(insp['return_visit_date'])}."
                if insp.get("return_visit_id") and insp.get("return_visit_date")
                else "Obs. NR-1: Risco Ocupacional Evidente ou Grave e Iminente exige ação/paralisação imediata (não aguarda visita de retorno)."
            )
            ctk.CTkLabel(
                ret_card,
                text=already_txt,
                font=FONT_SMALL,
                text_color=COLOR_ACCENT if insp.get("return_visit_id") else COLOR_TEXT_MUTED,
                wraplength=820,
                justify="left",
            ).pack(anchor="w", padx=20, pady=(2, 12))

        # ==================== 3. ASSINATURA DUPLA DE ACEITE ====================
        sig_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        sig_card.pack(fill="x", padx=24, pady=(0, 14))

        ctk.CTkLabel(
            sig_card,
            text="Termo de Aceite e Assinatura Dupla (Desenhada na Tela)",
            font=FONT_SECTION,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=20, pady=(14, 4))

        ctk.CTkLabel(
            sig_card,
            text="Coleta de aceite do Responsável Técnico (Inspetor) e do Representante do Cliente com gravação em PNG + hash SHA-256.",
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
        ).pack(anchor="w", padx=20, pady=(0, 10))

        cols = ctk.CTkFrame(sig_card, fg_color="transparent")
        cols.pack(fill="x", padx=20, pady=(0, 10))

        # Coluna 1: Inspetor
        col_i = ctk.CTkFrame(cols, fg_color="#F8FAFC", corner_radius=8)
        col_i.pack(side="left", fill="both", expand=True, padx=(0, 8))
        ctk.CTkLabel(col_i, text="1. Responsável Técnico (Inspetor)", font=FONT_SECTION, text_color=COLOR_PRIMARY).pack(
            anchor="w", padx=12, pady=(10, 6)
        )
        self.e_insp_name = self._entry(col_i, "Nome Completo", insp.get("inspector_sig_name") or insp.get("inspector_name") or "")
        self.e_insp_role = self._entry(col_i, "Cargo / Formação", insp.get("inspector_sig_role") or cfg.get("tech_role") or "")
        self.e_insp_doc = self._entry(col_i, "Registro (CREA / MTE / CPF)", insp.get("inspector_sig_doc") or insp.get("inspector_registry") or "")
        self.pad_inspector = SignaturePadWidget(col_i, width=360, height=130, existing_path=insp.get("inspector_sig_path") or "")
        self.pad_inspector.pack(padx=12, pady=(6, 12))

        # Coluna 2: Cliente
        col_c = ctk.CTkFrame(cols, fg_color="#F8FAFC", corner_radius=8)
        col_c.pack(side="left", fill="both", expand=True, padx=(8, 0))
        ctk.CTkLabel(col_c, text="2. Aceite do Representante do Cliente", font=FONT_SECTION, text_color=COLOR_PRIMARY).pack(
            anchor="w", padx=12, pady=(10, 6)
        )
        self.e_cli_name = self._entry(col_c, "Nome Completo do Cliente *", insp.get("client_sig_name") or insp.get("companion_name") or "")
        self.e_cli_role = self._entry(col_c, "Cargo / Função *", insp.get("client_sig_role") or "")
        self.e_cli_doc = self._entry(col_c, "CPF / Documento *", insp.get("client_sig_doc") or "")
        self.pad_client = SignaturePadWidget(col_c, width=360, height=130, existing_path=insp.get("client_sig_path") or "")
        self.pad_client.pack(padx=12, pady=(6, 12))

        ctk.CTkButton(
            sig_card,
            text="Salvar Assinaturas de Aceite",
            font=FONT_BUTTON,
            fg_color=COLOR_PRIMARY,
            hover_color=COLOR_PRIMARY_HOVER,
            height=40,
            width=250,
            command=self._save_signatures,
        ).pack(anchor="e", padx=20, pady=(4, 16))

        # ==================== 4. GERAÇÃO DE PDF E COMPARTILHAMENTO (MARCO 5) ====================
        pdf_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        pdf_card.pack(fill="x", padx=24, pady=(0, 24))

        ctk.CTkLabel(
            pdf_card,
            text="Relatório PDF Profissional e Compartilhamento",
            font=FONT_SECTION,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=20, pady=(14, 4))

        pdf_info = (
            f"Último PDF gerado: {os.path.basename(self.last_pdf_path)}"
            if (self.last_pdf_path and os.path.isfile(self.last_pdf_path))
            else "Clique em 'Gerar Relatório PDF' para montar o documento completo com capa, gráfico, fotos e assinaturas."
        )
        self.lbl_pdf_status = ctk.CTkLabel(pdf_card, text=pdf_info, font=FONT_SMALL, text_color=COLOR_TEXT_MUTED)
        self.lbl_pdf_status.pack(anchor="w", padx=20, pady=(0, 12))

        btn_row = ctk.CTkFrame(pdf_card, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(0, 18))

        ctk.CTkButton(
            btn_row,
            text="📄 Gerar Relatório PDF",
            font=FONT_BUTTON,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            height=44,
            width=220,
            command=self._generate_pdf,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            btn_row,
            text="💬 Compartilhar via WhatsApp",
            font=FONT_BUTTON,
            fg_color="#128C7E",
            hover_color="#075E54",
            height=44,
            width=230,
            command=self._share_whatsapp,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            btn_row,
            text="📂 Abrir Pasta do Relatório",
            font=FONT_BUTTON,
            fg_color=COLOR_PRIMARY,
            hover_color=COLOR_PRIMARY_HOVER,
            height=44,
            width=210,
            command=self._open_reports_folder,
        ).pack(side="left")

    def _entry(self, parent, placeholder: str, initial: str = "") -> ctk.CTkEntry:
        e = ctk.CTkEntry(parent, placeholder_text=placeholder, font=FONT_BODY, height=34)
        if initial:
            e.insert(0, initial)
        e.pack(fill="x", padx=12, pady=3)
        return e

    def _render_action_row(self, parent, it: Dict[str, Any], ans: Dict[str, Any], finished: bool) -> None:
        row = ctk.CTkFrame(parent, fg_color="#F0FDF4" if finished else "#FFFBEB", corner_radius=8)
        row.pack(fill="x", padx=20, pady=4)

        badge = "✔ FINALIZADA" if finished else (ans.get("action_status") or "PENDENTE")
        badge_col = COLOR_ACCENT if finished else COLOR_WARNING
        desc = ans.get("action_description") or f"Regularizar item {it['item_code']} ({ans.get('status')})"
        extra = f"Concluída em: {ans.get('action_completed_at') or '-'}" if finished else f"Prazo: {ans.get('action_deadline') or '-'}"
        txt = f"[{it['item_code']}] {desc}\nResp.: {ans.get('action_responsible') or '-'}  |  {extra}"

        ctk.CTkLabel(row, text=txt, font=FONT_SMALL, text_color=COLOR_TEXT, justify="left", wraplength=580).pack(
            side="left", padx=12, pady=8, fill="x", expand=True
        )
        ctk.CTkLabel(row, text=badge, font=FONT_SMALL, text_color=badge_col).pack(side="left", padx=8)

        if not finished and ans.get("id"):
            is_sgg = bool(it.get("is_sgg"))
            ctk.CTkButton(
                row,
                text="Marcar Finalizada ✔",
                font=FONT_SMALL,
                fg_color=COLOR_ACCENT,
                hover_color=COLOR_ACCENT_HOVER,
                width=140,
                height=30,
                command=lambda aid=ans["id"], sgg=is_sgg: self._mark_action_done(aid, sgg),
            ).pack(side="right", padx=10, pady=8)

    def _mark_action_done(self, answer_id: int, is_sgg: bool = False) -> None:
        if is_sgg:
            self.db.update_sgg_answer_action_status(answer_id, "FINALIZADA", actor=self.current_user)
        else:
            self.db.update_answer_action_status(answer_id, "FINALIZADA", actor=self.current_user)
        self._build_ui()

    def _save_signatures(self, silent: bool = False) -> bool:
        # 1. Valida e agenda o retorno no Calendário (se houver pendências e checkbox marcado)
        scheduled_msg = ""
        if self.e_return_date is not None and self.var_schedule_return.get():
            raw_ret = self.e_return_date.get().strip()
            dt_ret = _parse_any_date(raw_ret)
            if not dt_ret:
                messagebox.showwarning("Data de Retorno Inválida", "Informe a data de retorno no formato DD/MM/AAAA.")
                return False
            try:
                ret_iso = dt_ret.strftime("%Y-%m-%d")
                ret_vid = self.db.schedule_or_update_return_visit(self.inspection_id, ret_iso, actor=self.current_user)
                scheduled_msg = f"\nVisita de Retorno agendada no Calendário (Visita #{ret_vid}) para {dt_ret.strftime('%d/%m/%Y')}."
            except ValueError as exc:
                messagebox.showwarning("Limite Técnico do ADM", str(exc))
                return False

        os.makedirs(SIGNATURES_DIR, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        insp_path = self.pad_inspector.save_png(os.path.join(SIGNATURES_DIR, f"insp{self.inspection_id}_tecnico_{ts}.png"))
        cli_path = self.pad_client.save_png(os.path.join(SIGNATURES_DIR, f"insp{self.inspection_id}_cliente_{ts}.png"))

        self.db.save_inspection_signatures(
            inspection_id=self.inspection_id,
            inspector_sig_path=insp_path,
            inspector_sig_name=self.e_insp_name.get(),
            inspector_sig_role=self.e_insp_role.get(),
            inspector_sig_doc=self.e_insp_doc.get(),
            client_sig_path=cli_path,
            client_sig_name=self.e_cli_name.get(),
            client_sig_role=self.e_cli_role.get(),
            client_sig_doc=self.e_cli_doc.get(),
            actor=self.current_user,
        )
        if not silent:
            messagebox.showinfo(
                "Assinaturas Salvas",
                f"Assinaturas de aceite registradas com sucesso (com hash SHA-256).{scheduled_msg}",
            )
            self._build_ui()
        return True

    def _generate_pdf(self) -> None:
        if not self._save_signatures(silent=True):
            return
        try:
            pdf_path = generate_inspection_pdf(self.db, self.inspection_id, actor=self.current_user)
            self.last_pdf_path = pdf_path
            self.lbl_pdf_status.configure(text=f"PDF gerado com sucesso: {os.path.basename(pdf_path)}", text_color=COLOR_ACCENT)
            if messagebox.askyesno("PDF Gerado", f"Relatório salvo em:\n{pdf_path}\n\nDeseja abrir o PDF agora para conferência?"):
                os.startfile(pdf_path)
        except Exception as exc:
            messagebox.showerror("Erro ao gerar PDF", str(exc))

    def _share_whatsapp(self) -> None:
        insp = self.db.get_inspection(self.inspection_id)
        cfg = self.db.get_company_config()
        if not (self.last_pdf_path and os.path.isfile(self.last_pdf_path)):
            self._generate_pdf()
            if not (self.last_pdf_path and os.path.isfile(self.last_pdf_path)):
                return

        msg = (
            f"Olá! Segue o Relatório Técnico NR-1 (GRO/PGR) da vistoria realizada em "
            f"{_iso_to_br(insp.get('visit_date', ''))} para {insp.get('client_name', '')}.\n"
            f"Arquivo: {os.path.basename(self.last_pdf_path)}\n"
            f"Emissor: {cfg.get('company_name', '')}"
        )
        webbrowser.open(f"https://wa.me/?text={quote(msg)}")
        self._open_reports_folder()

    def _open_reports_folder(self) -> None:
        os.makedirs(REPORTS_DIR, exist_ok=True)
        try:
            os.startfile(REPORTS_DIR)
        except Exception as exc:
            messagebox.showerror("Erro ao abrir pasta", str(exc))
