from datetime import datetime
import os
import customtkinter as ctk
from tkinter import filedialog, messagebox, simpledialog
from typing import Callable, Dict, Any, List, Optional

from PIL import Image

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
from src.photo_service import has_opencv_camera, process_and_save_photo
from src.ui.camera_dialog import CameraCaptureDialog
from src.ui.inspection_summary_view import InspectionSummaryView
from src.ui.theme import FONT_BODY, FONT_BUTTON, FONT_SECTION, FONT_SMALL, FONT_TITLE

STATUS_OPTIONS = [
    ("CONFORME", "Conforme", COLOR_ACCENT),
    ("NAO_CONFORME", "Não Conforme", COLOR_DANGER),
    ("PARCIAL", "Parcial", COLOR_WARNING),
    ("NA", "Não Aplicável (N/A)", "#64748B"),
]
ACTION_STATUS_LABELS = ["PENDENTE", "EM_ANDAMENTO", "FINALIZADA"]


def _iso_to_br(iso_str: str) -> str:
    try:
        return datetime.strptime(iso_str.strip(), "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        return iso_str


class InspectionView(ctk.CTkScrollableFrame):
    """Lista de Inspeções NR-1 e Execução do Checklist Sequencial com trava de data para o vistoriador."""

    def __init__(
        self,
        master,
        db: Database,
        current_user: Dict[str, Any],
        initial_inspection_id: Optional[int] = None,
        on_open_summary: Optional[Callable[[int], None]] = None,
    ):
        super().__init__(master, fg_color=COLOR_BG_MAIN)
        self.db = db
        self.current_user = current_user
        self.is_admin = current_user["role"] == "ADM"
        self.on_open_summary = on_open_summary

        self.active_inspection_id: Optional[int] = initial_inspection_id
        self.sequence_items: List[Dict[str, Any]] = []
        self.answers_map: Dict[int, Dict[str, Any]] = {}
        self.current_step_idx: int = 0
        self.selected_status: str = ""
        self._photo_thumb_refs: List[ctk.CTkImage] = []

        if self.active_inspection_id:
            self._open_inspection(self.active_inspection_id)
        else:
            self._build_list_screen()

    def _clear(self) -> None:
        for w in self.winfo_children():
            w.destroy()

    # ==================== TELA 1: LISTA DE INSPEÇÕES ====================
    def _build_list_screen(self) -> None:
        self._clear()
        self.active_inspection_id = None

        ctk.CTkLabel(
            self,
            text="Inspeções NR-1 (Checklist Sequencial)",
            font=FONT_TITLE,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=24, pady=(18, 4))

        ctk.CTkLabel(
            self,
            text="Inicie inspeções a partir do Calendário de Visitas ou reabra uma inspeção salva para continuar ou dar baixa em Ações Finalizadas.",
            font=FONT_SMALL,
            text_color=COLOR_TEXT_MUTED,
        ).pack(anchor="w", padx=24, pady=(0, 16))

        card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        card.pack(fill="x", padx=24, pady=(0, 24))

        ctk.CTkLabel(card, text="Inspeções Registradas", font=FONT_SECTION, text_color=COLOR_PRIMARY).pack(
            anchor="w", padx=20, pady=(14, 8)
        )

        insp_filter = None if self.is_admin else self.current_user["id"]
        inspections = self.db.list_inspections(inspector_id=insp_filter)
        total_seq = len(self.db.get_active_checklist_sequence())

        if not inspections:
            ctk.CTkLabel(
                card,
                text="Nenhuma inspeção iniciada ainda. Acesse 'Calendário de Visitas' e clique em 'Iniciar Inspeção NR-1' em uma visita agendada.",
                font=FONT_BODY,
                text_color=COLOR_TEXT_MUTED,
                wraplength=760,
            ).pack(anchor="w", padx=20, pady=(6, 20))
            return

        for ins in inspections:
            row = ctk.CTkFrame(card, fg_color="#F8FAFC", corner_radius=8)
            row.pack(fill="x", padx=20, pady=5)

            lock_badge = " 🔒 Data travada" if ins["date_locked"] else ""
            progress = f"{ins['answered_count']}/{total_seq} itens respondidos"
            info = (
                f"#{ins['id']}  —  {ins['client_name']}  ({ _iso_to_br(ins['visit_date']) }{lock_badge})\n"
                f"Setor: {ins['unit_sector'] or 'Não informado'}  |  Vistoriador: {ins['inspector_name']}  |  {progress}  |  Status: {ins['status']}"
            )
            ctk.CTkLabel(row, text=info, font=FONT_SMALL, text_color=COLOR_TEXT, justify="left").pack(
                side="left", padx=12, pady=10, fill="x", expand=True
            )

            ctk.CTkButton(
                row,
                text="Resumo / Assinar / PDF",
                font=FONT_SMALL,
                fg_color=COLOR_INFO,
                width=155,
                height=34,
                command=lambda iid=ins["id"]: self._open_summary(iid),
            ).pack(side="right", padx=(4, 12), pady=8)

            ctk.CTkButton(
                row,
                text="Abrir Checklist",
                font=FONT_SMALL,
                fg_color=COLOR_ACCENT if ins["status"] == "EM_ANDAMENTO" else COLOR_PRIMARY,
                hover_color=COLOR_ACCENT_HOVER,
                width=125,
                height=34,
                command=lambda iid=ins["id"]: self._open_inspection(iid),
            ).pack(side="right", padx=4, pady=8)

        ctk.CTkLabel(card, text="", height=10).pack()

    # ==================== TELA 2: CHECKLIST SEQUENCIAL ====================
    def _open_inspection(self, inspection_id: int) -> None:
        self.active_inspection_id = inspection_id
        self.sequence_items = self.db.get_active_checklist_sequence()
        self.answers_map = self.db.get_inspection_answers_map(inspection_id)

        # Posiciona automaticamente no primeiro item ainda não respondido (modo sequencial)
        self.current_step_idx = 0
        for idx, item in enumerate(self.sequence_items):
            ans = self.answers_map.get(item["id"])
            if not ans or not ans.get("status"):
                self.current_step_idx = idx
                break
        else:
            self.current_step_idx = max(0, len(self.sequence_items) - 1)

        self._render_inspection_screen()

    def _render_inspection_screen(self) -> None:
        self._clear()
        insp = self.db.get_inspection(self.active_inspection_id)
        if not insp:
            self._build_list_screen()
            return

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
            command=self._build_list_screen,
        ).pack(side="left")

        ctk.CTkLabel(
            top,
            text=f"Inspeção #{insp['id']} — {insp['client_name']}",
            font=FONT_TITLE,
            text_color=COLOR_PRIMARY,
        ).pack(side="left", padx=16)

        ctk.CTkButton(
            top,
            text="Resumo / Assinar / PDF ▸",
            font=FONT_SMALL,
            fg_color=COLOR_INFO,
            width=180,
            height=34,
            command=lambda iid=insp["id"]: self._open_summary(iid),
        ).pack(side="right")

        # Cartão Dados da Unidade Avaliada (com trava de data)
        hdr_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        hdr_card.pack(fill="x", padx=24, pady=(0, 14))

        ctk.CTkLabel(hdr_card, text="Dados da Unidade Avaliada", font=FONT_SECTION, text_color=COLOR_PRIMARY).pack(
            anchor="w", padx=20, pady=(12, 6)
        )

        row1 = ctk.CTkFrame(hdr_card, fg_color="transparent")
        row1.pack(fill="x", padx=20, pady=4)

        ctk.CTkLabel(row1, text="Data da Visita:", font=FONT_SMALL, text_color=COLOR_TEXT).pack(side="left", padx=(0, 6))
        self.e_visit_date = ctk.CTkEntry(row1, font=FONT_BODY, width=120, height=34)
        self.e_visit_date.insert(0, _iso_to_br(insp["visit_date"]))

        # TRAVA DE DATA: Vistoriador não pode alterar a data no dia agendado!
        date_is_locked_for_user = bool(insp["date_locked"]) and not self.is_admin
        if date_is_locked_for_user:
            self.e_visit_date.configure(state="disabled", fg_color="#E2E8F0")
        self.e_visit_date.pack(side="left", padx=(0, 10))

        if date_is_locked_for_user:
            ctk.CTkLabel(
                row1,
                text="🔒 Data travada (visita agendada pelo ADM)",
                font=FONT_SMALL,
                text_color=COLOR_DANGER,
            ).pack(side="left", padx=(0, 14))

        ctk.CTkLabel(row1, text="Setor / Unidade:", font=FONT_SMALL, text_color=COLOR_TEXT).pack(side="left", padx=(0, 6))
        self.e_sector = ctk.CTkEntry(row1, placeholder_text="Ex.: Produção / Galpão A", font=FONT_BODY, height=34)
        self.e_sector.insert(0, insp.get("unit_sector", "") or "")
        self.e_sector.pack(side="left", fill="x", expand=True)

        row2 = ctk.CTkFrame(hdr_card, fg_color="transparent")
        row2.pack(fill="x", padx=20, pady=(4, 12))
        ctk.CTkLabel(row2, text="Acompanhante:", font=FONT_SMALL, text_color=COLOR_TEXT).pack(side="left", padx=(0, 6))
        self.e_companion = ctk.CTkEntry(row2, font=FONT_BODY, width=220, height=34)
        self.e_companion.insert(0, insp.get("companion_name", "") or "")
        self.e_companion.pack(side="left", padx=(0, 12))

        ctk.CTkLabel(row2, text="Escopo:", font=FONT_SMALL, text_color=COLOR_TEXT).pack(side="left", padx=(0, 6))
        self.e_scope = ctk.CTkEntry(row2, font=FONT_BODY, height=34)
        self.e_scope.insert(0, insp.get("scope_notes", "") or "")
        self.e_scope.pack(side="left", fill="x", expand=True, padx=(0, 10))

        ctk.CTkButton(
            row2,
            text="Salvar Cabeçalho",
            font=FONT_SMALL,
            fg_color=COLOR_PRIMARY,
            width=130,
            height=34,
            command=self._save_header,
        ).pack(side="right")

        # Área do Checklist Sequencial
        if not self.sequence_items:
            ctk.CTkLabel(self, text="Nenhum item ativo no checklist NR-1.", font=FONT_BODY, text_color=COLOR_DANGER).pack(pady=20)
            return

        total = len(self.sequence_items)
        answered = sum(1 for it in self.sequence_items if self.answers_map.get(it["id"], {}).get("status"))
        item = self.sequence_items[self.current_step_idx]
        ans = self.answers_map.get(item["id"], {})

        # Barra de progresso sequencial
        prog_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        prog_card.pack(fill="x", padx=24, pady=(0, 14))

        prog_top = ctk.CTkFrame(prog_card, fg_color="transparent")
        prog_top.pack(fill="x", padx=20, pady=(12, 4))
        ctk.CTkLabel(
            prog_top,
            text=f"Passo {self.current_step_idx + 1} de {total}  •  {item['block_title']}",
            font=FONT_SECTION,
            text_color=COLOR_PRIMARY,
        ).pack(side="left")
        ctk.CTkLabel(
            prog_top,
            text=f"Respondidos: {answered}/{total} ({int(answered * 100 / total)}%)",
            font=FONT_SMALL,
            text_color=COLOR_ACCENT,
        ).pack(side="right")

        bar = ctk.CTkProgressBar(prog_card, progress_color=COLOR_ACCENT, height=12)
        bar.set(answered / total)
        bar.pack(fill="x", padx=20, pady=(4, 14))

        # Cartão da Pergunta Atual
        q_card = ctk.CTkFrame(self, fg_color=COLOR_BG_CARD, corner_radius=10)
        q_card.pack(fill="x", padx=24, pady=(0, 24))

        ctk.CTkLabel(
            q_card,
            text=f"Item {item['item_code']}",
            font=FONT_SMALL,
            text_color=COLOR_INFO,
        ).pack(anchor="w", padx=20, pady=(16, 2))

        ctk.CTkLabel(
            q_card,
            text=item["question"],
            font=("Segoe UI", 16, "bold"),
            text_color=COLOR_TEXT,
            wraplength=820,
            justify="left",
        ).pack(anchor="w", padx=20, pady=(0, 12))

        # Blindagem LGPD + Checklist Humanizado para itens psicossociais (NR-1 Portaria 1.419/2024)
        q_lower = (item["question"] or "").lower()
        if "psicossoc" in q_lower or "assédio" in q_lower or "sobrecarga" in q_lower:
            psy_box = ctk.CTkFrame(q_card, fg_color="#EBF8FF", corner_radius=8)
            psy_box.pack(fill="x", padx=20, pady=(0, 12))
            ctk.CTkLabel(
                psy_box,
                text=(
                    "💙 Checklist Humanizado (NR-1 / LGPD): avalie condições do processo e do ambiente "
                    "(ritmo, metas, sobrecarga, autonomia, suporte da liderança e clima do setor). "
                    "Nunca registre nomes ou diagnósticos individuais de saúde mental."
                ),
                font=FONT_SMALL,
                text_color=COLOR_PRIMARY,
                wraplength=780,
                justify="left",
            ).pack(anchor="w", padx=14, pady=10)

        # Botões de Status
        self.selected_status = ans.get("status", "")
        self.status_buttons: Dict[str, ctk.CTkButton] = {}
        st_row = ctk.CTkFrame(q_card, fg_color="transparent")
        st_row.pack(fill="x", padx=20, pady=(0, 14))

        for code, label, color in STATUS_OPTIONS:
            btn = ctk.CTkButton(
                st_row,
                text=label,
                font=FONT_BUTTON,
                height=44,
                corner_radius=8,
                command=lambda c=code: self._select_status(c),
            )
            btn.pack(side="left", fill="x", expand=True, padx=4)
            self.status_buttons[code] = btn

        # Observação técnica
        ctk.CTkLabel(q_card, text="Observações Técnicas da Vistoria:", font=FONT_SMALL, text_color=COLOR_TEXT).pack(
            anchor="w", padx=20, pady=(4, 2)
        )
        self.txt_obs = ctk.CTkTextbox(q_card, font=FONT_BODY, height=76, fg_color="#F8FAFC", text_color=COLOR_TEXT)
        self.txt_obs.pack(fill="x", padx=20, pady=(0, 12))
        if ans.get("observation"):
            self.txt_obs.insert("1.0", ans["observation"])

        # Quadro de Plano de Ação (com suporte a AÇÕES FINALIZADAS!)
        act_box = ctk.CTkFrame(q_card, fg_color="#F8FAFC", corner_radius=8)
        act_box.pack(fill="x", padx=20, pady=(0, 14))

        ctk.CTkLabel(
            act_box,
            text="Plano de Ação (preencher em caso de Não Conforme / Parcial — ou registrar Ação Finalizada):",
            font=FONT_SMALL,
            text_color=COLOR_PRIMARY,
        ).pack(anchor="w", padx=14, pady=(10, 6))

        self.e_action_desc = ctk.CTkEntry(act_box, placeholder_text="Ação corretiva / preventiva recomendada...", font=FONT_BODY, height=36)
        self.e_action_desc.insert(0, ans.get("action_description", "") or "")
        self.e_action_desc.pack(fill="x", padx=14, pady=4)

        act_row2 = ctk.CTkFrame(act_box, fg_color="transparent")
        act_row2.pack(fill="x", padx=14, pady=(4, 12))

        self.e_action_resp = ctk.CTkEntry(act_row2, placeholder_text="Responsável pela ação", font=FONT_BODY, height=36)
        self.e_action_resp.insert(0, ans.get("action_responsible", "") or "")
        self.e_action_resp.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.e_action_deadline = ctk.CTkEntry(act_row2, placeholder_text="Prazo (DD/MM/AAAA)", font=FONT_BODY, width=165, height=36)
        self.e_action_deadline.insert(0, ans.get("action_deadline", "") or "")
        self.e_action_deadline.pack(side="left", padx=(0, 8))

        ctk.CTkLabel(act_row2, text="Status da Ação:", font=FONT_SMALL, text_color=COLOR_TEXT).pack(side="left", padx=(4, 6))
        self.cb_action_status = ctk.CTkOptionMenu(
            act_row2,
            values=ACTION_STATUS_LABELS,
            font=FONT_BODY,
            fg_color=COLOR_PRIMARY,
            width=155,
            height=36,
        )
        self.cb_action_status.set(ans.get("action_status") or "PENDENTE")
        self.cb_action_status.pack(side="left")

        if ans.get("action_completed_at"):
            ctk.CTkLabel(
                act_box,
                text=f"✔ Ação finalizada registrada em: {ans['action_completed_at']}",
                font=FONT_SMALL,
                text_color=COLOR_ACCENT,
            ).pack(anchor="w", padx=14, pady=(0, 8))

        # Painel de Evidências Fotográficas (Marco 3: Câmera + Anexo do PC + Legenda + Carimbo Automático)
        photos_box = ctk.CTkFrame(q_card, fg_color="#F8FAFC", corner_radius=8)
        photos_box.pack(fill="x", padx=20, pady=(0, 14))

        ph_top = ctk.CTkFrame(photos_box, fg_color="transparent")
        ph_top.pack(fill="x", padx=14, pady=(10, 8))

        item_photos = self.db.list_inspection_photos(self.active_inspection_id, item["id"])
        ctk.CTkLabel(
            ph_top,
            text=f"📷 Evidências Fotográficas deste Item ({len(item_photos)})",
            font=FONT_SECTION,
            text_color=COLOR_PRIMARY,
        ).pack(side="left")

        ctk.CTkButton(
            ph_top,
            text="🖼️ Anexar do PC",
            font=FONT_SMALL,
            fg_color=COLOR_PRIMARY,
            width=130,
            height=34,
            command=self._attach_photo_from_pc,
        ).pack(side="right", padx=(6, 0))

        ctk.CTkButton(
            ph_top,
            text="📷 Tirar Foto (Câmera)",
            font=FONT_SMALL,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            width=155,
            height=34,
            command=self._capture_photo_from_camera,
        ).pack(side="right")

        self._photo_thumb_refs.clear()
        if not item_photos:
            ctk.CTkLabel(
                photos_box,
                text="Nenhuma foto anexada a este item. As fotos recebem carimbo automático de data/hora + setor e entram no PDF abaixo deste item.",
                font=FONT_SMALL,
                text_color=COLOR_TEXT_MUTED,
                wraplength=780,
                justify="left",
            ).pack(anchor="w", padx=14, pady=(0, 12))
        else:
            for ph in item_photos:
                p_row = ctk.CTkFrame(photos_box, fg_color="#FFFFFF", corner_radius=6)
                p_row.pack(fill="x", padx=14, pady=(0, 8))

                # Miniatura
                if ph["file_path"] and os.path.isfile(ph["file_path"]):
                    try:
                        with Image.open(ph["file_path"]) as im:
                            im.thumbnail((110, 82), Image.Resampling.LANCZOS)
                            ctk_im = ctk.CTkImage(light_image=im.copy(), dark_image=im.copy(), size=im.size)
                            self._photo_thumb_refs.append(ctk_im)
                            ctk.CTkLabel(p_row, text="", image=ctk_im).pack(side="left", padx=10, pady=8)
                    except Exception:
                        ctk.CTkLabel(p_row, text="[Foto]", font=FONT_SMALL, text_color=COLOR_TEXT_MUTED, width=90).pack(side="left", padx=10)
                else:
                    ctk.CTkLabel(p_row, text="[Arquivo não\nencontrado]", font=FONT_SMALL, text_color=COLOR_WARNING, width=90).pack(side="left", padx=10)

                meta_txt = (
                    f"Legenda: {ph['caption'] or '(sem legenda)'}\n"
                    f"Data/Hora: {ph['captured_at']}  |  Setor: {ph['sector'] or 'Não informado'}"
                )
                ctk.CTkLabel(
                    p_row,
                    text=meta_txt,
                    font=FONT_SMALL,
                    text_color=COLOR_TEXT,
                    justify="left",
                    wraplength=470,
                ).pack(side="left", padx=8, pady=8, fill="x", expand=True)

                ctk.CTkButton(
                    p_row,
                    text="Remover",
                    font=FONT_SMALL,
                    fg_color=COLOR_DANGER,
                    width=80,
                    height=30,
                    command=lambda pid=ph["id"]: self._delete_photo(pid),
                ).pack(side="right", padx=(4, 10), pady=8)

                ctk.CTkButton(
                    p_row,
                    text="Legenda",
                    font=FONT_SMALL,
                    fg_color=COLOR_PRIMARY,
                    width=80,
                    height=30,
                    command=lambda photo=ph: self._edit_photo_caption(photo),
                ).pack(side="right", padx=4, pady=8)

        # Navegação sequencial
        nav = ctk.CTkFrame(q_card, fg_color="transparent")
        nav.pack(fill="x", padx=20, pady=(4, 18))

        ctk.CTkButton(
            nav,
            text="◂ Item Anterior",
            font=FONT_BUTTON,
            fg_color="#718096",
            height=42,
            width=150,
            state="normal" if self.current_step_idx > 0 else "disabled",
            command=self._go_prev,
        ).pack(side="left")

        is_last = self.current_step_idx == total - 1
        next_label = "Salvar e Concluir Checklist ✔" if is_last else "Salvar e Próximo Item ▸"
        ctk.CTkButton(
            nav,
            text=next_label,
            font=FONT_BUTTON,
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            height=42,
            width=240,
            command=self._save_and_next,
        ).pack(side="right")

        self._refresh_status_buttons()

    def _select_status(self, code: str) -> None:
        self.selected_status = code
        self._refresh_status_buttons()

    def _refresh_status_buttons(self) -> None:
        for code, _label, color in STATUS_OPTIONS:
            btn = self.status_buttons[code]
            if self.selected_status == code:
                btn.configure(fg_color=color, text_color="#FFFFFF", border_width=0)
            else:
                btn.configure(fg_color="#EDF2F7", text_color=COLOR_TEXT, border_width=1, border_color="#CBD5E0")

    def _save_header(self, silent: bool = False) -> None:
        if not self.active_inspection_id:
            return
        raw_date = self.e_visit_date.get().strip()
        iso_date = raw_date
        try:
            iso_date = datetime.strptime(raw_date, "%d/%m/%Y").strftime("%Y-%m-%d")
        except ValueError:
            pass
        self.db.update_inspection_header(
            self.active_inspection_id,
            unit_sector=self.e_sector.get(),
            companion_name=self.e_companion.get(),
            visit_date=iso_date,
            scope_notes=self.e_scope.get(),
            actor=self.current_user,
        )
        if not silent:
            messagebox.showinfo("Salvo", "Dados da unidade salvos com sucesso.")

    def _save_current_answer(self) -> bool:
        if not self.selected_status:
            messagebox.showwarning(
                "Checklist Sequencial",
                "Selecione a situação deste item (Conforme, Não Conforme, Parcial ou N/A) antes de avançar.",
            )
            return False

        self._save_header(silent=True)
        item = self.sequence_items[self.current_step_idx]
        obs = self.txt_obs.get("1.0", "end").strip()
        prev_ans = self.answers_map.get(item["id"], {})

        self.db.save_inspection_answer(
            inspection_id=self.active_inspection_id,
            item_id=item["id"],
            status=self.selected_status,
            observation=obs,
            action_description=self.e_action_desc.get(),
            action_responsible=self.e_action_resp.get(),
            action_deadline=self.e_action_deadline.get(),
            action_status=self.cb_action_status.get(),
            action_completed_at=prev_ans.get("action_completed_at", ""),
        )
        self.answers_map = self.db.get_inspection_answers_map(self.active_inspection_id)
        return True

    def _go_prev(self) -> None:
        if self.selected_status:
            self._save_current_answer()
        if self.current_step_idx > 0:
            self.current_step_idx -= 1
            self._render_inspection_screen()

    def _save_and_next(self) -> None:
        if not self._save_current_answer():
            return
        if self.current_step_idx < len(self.sequence_items) - 1:
            self.current_step_idx += 1
            self._render_inspection_screen()
        else:
            self.db.mark_inspection_finished(self.active_inspection_id, actor=self.current_user)
            messagebox.showinfo(
                "Checklist Concluído",
                "Todos os itens do checklist sequencial foram salvos!\n\n"
                "Avançando para a tela de Resumo Executivo, Assinatura Dupla e Geração de PDF.",
            )
            self._open_summary(self.active_inspection_id)

    def _open_summary(self, inspection_id: int) -> None:
        if self.on_open_summary:
            self.on_open_summary(inspection_id)
            return
        self._clear()
        self.active_inspection_id = inspection_id
        summary = InspectionSummaryView(
            self,
            self.db,
            self.current_user,
            inspection_id=inspection_id,
            on_back=self._build_list_screen,
            on_edit_checklist=self._open_inspection,
        )
        summary.pack(fill="both", expand=True)

    # ==================== EVIDÊNCIAS FOTOGRÁFICAS (MARCO 3) ====================
    def _save_draft_before_photo_refresh(self) -> None:
        self._save_header(silent=True)
        if self.selected_status:
            item = self.sequence_items[self.current_step_idx]
            prev_ans = self.answers_map.get(item["id"], {})
            self.db.save_inspection_answer(
                inspection_id=self.active_inspection_id,
                item_id=item["id"],
                status=self.selected_status,
                observation=self.txt_obs.get("1.0", "end").strip(),
                action_description=self.e_action_desc.get(),
                action_responsible=self.e_action_resp.get(),
                action_deadline=self.e_action_deadline.get(),
                action_status=self.cb_action_status.get(),
                action_completed_at=prev_ans.get("action_completed_at", ""),
            )
            self.answers_map = self.db.get_inspection_answers_map(self.active_inspection_id)

    def _attach_photo_from_pc(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Selecione a(s) fotografia(s) de evidência",
            filetypes=[("Imagens", "*.jpg;*.jpeg;*.png;*.webp;*.bmp")],
        )
        if not paths:
            return
        self._save_draft_before_photo_refresh()
        for src_path in paths:
            self._save_photo_source(src_path)
        self._render_inspection_screen()

    def _capture_photo_from_camera(self) -> None:
        if has_opencv_camera():
            self._save_draft_before_photo_refresh()
            dlg = CameraCaptureDialog(self.winfo_toplevel())
            self.wait_window(dlg)
            if dlg.captured_temp_path and os.path.isfile(dlg.captured_temp_path):
                try:
                    self._save_photo_source(dlg.captured_temp_path)
                finally:
                    try:
                        os.remove(dlg.captured_temp_path)
                    except OSError:
                        pass
                self._render_inspection_screen()
            return

        # Fallback elegante caso opencv-python não esteja instalado: abre a Câmera nativa do Windows
        open_win_cam = messagebox.askyesno(
            "Câmera do Windows",
            "O módulo OpenCV (webcam embutida) não está instalado neste ambiente.\n\n"
            "Deseja abrir o aplicativo Câmera do Windows para tirar a foto e depois clicar em 'Anexar do PC'?",
        )
        if open_win_cam:
            try:
                os.startfile("microsoft.windows.camera:")
            except Exception as exc:
                messagebox.showerror("Erro ao abrir Câmera", str(exc))

    def _save_photo_source(self, src_path: str) -> None:
        item = self.sequence_items[self.current_step_idx]
        sector = self.e_sector.get().strip()
        caption = simpledialog.askstring(
            f"Legenda da Evidência — Item {item['item_code']}",
            "Digite a legenda / descrição técnica para esta foto (opcional):",
            parent=self,
        )
        if caption is None:
            caption = ""
        try:
            dest_path, file_hash, file_size, captured_at = process_and_save_photo(
                source_path=src_path,
                inspection_id=self.active_inspection_id,
                item_code=item["item_code"],
                sector=sector,
                apply_stamp=True,
            )
            self.db.add_inspection_photo(
                inspection_id=self.active_inspection_id,
                item_id=item["id"],
                file_path=dest_path,
                caption=caption,
                sector=sector,
                captured_at=captured_at,
                actor=self.current_user,
            )
        except Exception as exc:
            messagebox.showerror("Erro ao processar foto", str(exc))

    def _edit_photo_caption(self, photo: Dict[str, Any]) -> None:
        new_cap = simpledialog.askstring(
            "Editar Legenda da Foto",
            "Legenda / descrição técnica:",
            initialvalue=photo.get("caption", ""),
            parent=self,
        )
        if new_cap is None:
            return
        self._save_draft_before_photo_refresh()
        self.db.update_photo_caption(photo["id"], new_cap)
        self._render_inspection_screen()

    def _delete_photo(self, photo_id: int) -> None:
        if not messagebox.askyesno("Remover Foto", "Deseja remover esta foto de evidência?"):
            return
        self._save_draft_before_photo_refresh()
        self.db.delete_inspection_photo(photo_id, actor=self.current_user)
        self._render_inspection_screen()
