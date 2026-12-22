"""Gerador de Relatório Técnico PDF Profissional NR-1 (GRO / PGR) — White-Label via ReportLab."""

from __future__ import annotations

from datetime import datetime
import os
import re
from typing import Any, Dict, List, Tuple

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image as RLImage,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from xml.sax.saxutils import escape

from src.config import ASSETS_DIR, REPORTS_DIR
from src.database import Database

# Paleta 60 / 30 / 10
C_PRIMARY = colors.HexColor("#1B365D")
C_ACCENT = colors.HexColor("#1E8E5A")
C_DANGER = colors.HexColor("#C53030")
C_WARNING = colors.HexColor("#D97706")
C_INFO = colors.HexColor("#2B6CB0")
C_MUTED = colors.HexColor("#64748B")
C_DARK = colors.HexColor("#1A202C")
C_LIGHT_BG = colors.HexColor("#F4F6F9")
C_BORDER = colors.HexColor("#CBD5E0")
C_PSY_BG = colors.HexColor("#EBF8FF")

STATUS_LABEL = {
    "CONFORME": ("CONFORME", C_ACCENT),
    "NAO_CONFORME": ("NÃO CONFORME", C_DANGER),
    "PARCIAL": ("PARCIAL", C_WARNING),
    "NA": ("N/A", C_MUTED),
    "": ("NÃO RESPONDIDO", C_MUTED),
}


def _iso_to_br(iso_str: str) -> str:
    try:
        return datetime.strptime((iso_str or "").strip(), "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        return iso_str or "-"


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", (name or "Cliente").strip())
    return cleaned.strip("_")[:45] or "Cliente"


def _p(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(text or "").replace("\n", "<br/>"), style)


def _p_html(markup: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(markup, style)


def _scaled_rl_image(path: str, max_w: float, max_h: float) -> RLImage:
    from PIL import Image as PILImage

    with PILImage.open(path) as im:
        w, h = im.size
    ratio = min(max_w / float(w or 1), max_h / float(h or 1))
    return RLImage(path, width=w * ratio, height=h * ratio)


def compute_inspection_metrics(
    sequence_items: List[Dict[str, Any]],
    answers_map: Dict[int, Dict[str, Any]],
    sgg_actions: List[Dict[str, Any]] | None = None,
    sgg_answers_map: Dict[int, Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    counts = {"CONFORME": 0, "NAO_CONFORME": 0, "PARCIAL": 0, "NA": 0, "": 0}
    block_stats: Dict[Any, Dict[str, Any]] = {}
    pending_actions: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []
    finished_actions: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []
    psy_items: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []

    sgg_list = sgg_actions or []
    sgg_map = sgg_answers_map or {}

    if sgg_list:
        block_stats["SGG"] = {
            "code": "SGG",
            "title": "0. Auditoria do Plano de Ação (SGG)",
            "CONFORME": 0,
            "NAO_CONFORME": 0,
            "PARCIAL": 0,
            "NA": 0,
            "total": 0,
        }
        for act in sgg_list:
            ans = sgg_map.get(act["id"], {})
            st = ans.get("status", "")
            counts[st] = counts.get(st, 0) + 1
            block_stats["SGG"]["total"] += 1
            if st in block_stats["SGG"]:
                block_stats["SGG"][st] += 1

            item_like = {
                "id": act["id"],
                "item_code": act["action_code"],
                "question": act["description"],
                "is_sgg": True,
            }
            has_action = bool((ans.get("action_description") or "").strip()) or st in ("NAO_CONFORME", "PARCIAL")
            if has_action:
                if ans.get("action_status") == "FINALIZADA":
                    finished_actions.append((item_like, ans))
                else:
                    pending_actions.append((item_like, ans))

    for it in sequence_items:
        ans = answers_map.get(it["id"], {})
        st = ans.get("status", "")
        counts[st] = counts.get(st, 0) + 1

        bid = it["block_id"]
        if bid not in block_stats:
            block_stats[bid] = {
                "code": it["block_code"],
                "title": it["block_title"],
                "CONFORME": 0,
                "NAO_CONFORME": 0,
                "PARCIAL": 0,
                "NA": 0,
                "total": 0,
            }
        block_stats[bid]["total"] += 1
        if st in block_stats[bid]:
            block_stats[bid][st] += 1

        # Ações (pendentes/em andamento vs finalizadas)
        has_action = bool((ans.get("action_description") or "").strip()) or st in ("NAO_CONFORME", "PARCIAL")
        if has_action:
            if ans.get("action_status") == "FINALIZADA":
                finished_actions.append((it, ans))
            else:
                pending_actions.append((it, ans))

        q_low = (it["question"] or "").lower()
        if "psicossoc" in q_low or "assédio" in q_low or "sobrecarga" in q_low:
            psy_items.append((it, ans))

    applicable = counts["CONFORME"] + counts["NAO_CONFORME"] + counts["PARCIAL"]
    compliance_pct = round((counts["CONFORME"] * 100.0 / applicable), 1) if applicable > 0 else 0.0

    return {
        "counts": counts,
        "applicable": applicable,
        "compliance_pct": compliance_pct,
        "blocks": list(block_stats.values()),
        "pending_actions": pending_actions,
        "finished_actions": finished_actions,
        "psy_items": psy_items,
    }


def generate_inspection_pdf(db: Database, inspection_id: int, actor: Dict[str, Any]) -> str:
    """Gera o relatório PDF profissional no padrão NR1_NomeCliente_AAAA-MM-DD.pdf."""
    insp = db.get_inspection(inspection_id)
    if not insp:
        raise ValueError("Inspeção não encontrada.")

    cfg = db.get_company_config()
    seq_items = db.get_checklist_sequence_for_inspection(inspection_id)
    answers_map = db.get_inspection_answers_map(inspection_id)
    sgg_actions = db.list_sgg_actions_for_client(insp.get("client_name", ""), only_active=True)
    sgg_answers_map = db.get_inspection_sgg_answers_map(inspection_id)
    all_photos = db.list_inspection_photos(inspection_id)
    photos_by_item: Dict[int, List[Dict[str, Any]]] = {}
    for ph in all_photos:
        photos_by_item.setdefault(ph["item_id"], []).append(ph)

    all_sgg_photos = db.list_inspection_sgg_photos(inspection_id)
    sgg_photos_by_action: Dict[int, List[Dict[str, Any]]] = {}
    for ph in all_sgg_photos:
        sgg_photos_by_action.setdefault(ph["sgg_action_id"], []).append(ph)

    metrics = compute_inspection_metrics(seq_items, answers_map, sgg_actions=sgg_actions, sgg_answers_map=sgg_answers_map)

    os.makedirs(REPORTS_DIR, exist_ok=True)
    date_part = (insp.get("visit_date") or datetime.now().strftime("%Y-%m-%d")).strip()
    filename = f"NR1_{_safe_filename(insp.get('client_name', 'Cliente'))}_{date_part}.pdf"
    output_path = os.path.join(REPORTS_DIR, filename)

    styles = getSampleStyleSheet()
    st_title = ParagraphStyle("TitleNR1", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=20, leading=25, textColor=colors.white)
    st_sub = ParagraphStyle("SubNR1", parent=styles["Normal"], fontName="Helvetica", fontSize=11, leading=15, textColor=colors.HexColor("#E2E8F0"))
    st_h1 = ParagraphStyle("H1NR1", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=13, leading=17, textColor=C_PRIMARY, spaceBefore=10, spaceAfter=6)
    st_h2 = ParagraphStyle("H2NR1", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=10.5, leading=14, textColor=C_INFO, spaceBefore=8, spaceAfter=4)
    st_body = ParagraphStyle("BodyNR1", parent=styles["Normal"], fontName="Helvetica", fontSize=9.2, leading=13, textColor=C_DARK)
    st_bold = ParagraphStyle("BoldNR1", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=9.2, leading=13, textColor=C_DARK)
    st_small = ParagraphStyle("SmallNR1", parent=styles["Normal"], fontName="Helvetica", fontSize=8, leading=11, textColor=C_MUTED)
    st_center = ParagraphStyle("CenterNR1", parent=st_body, alignment=TA_CENTER)

    company_name = (cfg.get("company_name") or "Consultoria SST").strip()
    doc_code = f"NR1-GRO-{insp['id']:04d}"

    def _draw_header_footer(canvas, doc_obj):
        canvas.saveState()
        w, h = A4
        if doc_obj.page > 1:
            # Cabeçalho discreto
            canvas.setStrokeColor(C_BORDER)
            canvas.setLineWidth(0.6)
            canvas.line(1.6 * cm, h - 1.45 * cm, w - 1.6 * cm, h - 1.45 * cm)
            canvas.setFont("Helvetica-Bold", 8)
            canvas.setFillColor(C_PRIMARY)
            canvas.drawString(1.6 * cm, h - 1.25 * cm, company_name[:68])
            canvas.setFont("Helvetica", 8)
            canvas.setFillColor(C_MUTED)
            canvas.drawRightString(w - 1.6 * cm, h - 1.25 * cm, f"Relatório {doc_code}  |  {_iso_to_br(date_part)}")

        # Rodapé institucional em todas as páginas (preservando sempre CNPJ e Telefone completos)
        canvas.setStrokeColor(C_BORDER)
        canvas.setLineWidth(0.6)
        canvas.line(1.6 * cm, 1.35 * cm, w - 1.6 * cm, 1.35 * cm)
        canvas.setFont("Helvetica", 7.8)
        canvas.setFillColor(C_MUTED)
        short_company = company_name[:56] + ("..." if len(company_name) > 56 else "")
        footer_left = f"{short_company}  •  CNPJ: {cfg.get('cnpj', '-')}  •  Tel: {cfg.get('phone', '-')}"
        canvas.drawString(1.6 * cm, 0.9 * cm, footer_left)
        canvas.drawRightString(w - 1.6 * cm, 0.9 * cm, f"Página {doc_obj.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.9 * cm,
        bottomMargin=1.8 * cm,
        title=f"Relatório NR-1 - {insp.get('client_name', '')}",
        author=company_name,
    )

    story: List[Any] = []
    usable_w = A4[0] - 3.2 * cm

    # ==================== PÁGINA 1: CAPA PROFISSIONAL ====================
    logo_path = cfg.get("logo_path", "")
    if not (logo_path and os.path.isfile(logo_path)):
        fallback_logo = os.path.join(ASSETS_DIR, "fgs_icon.png")
        logo_path = fallback_logo if os.path.isfile(fallback_logo) else ""

    if logo_path:
        try:
            logo_rl = _scaled_rl_image(logo_path, 4.2 * cm, 2.4 * cm)
            logo_rl.hAlign = "LEFT"
            story.append(logo_rl)
            story.append(Spacer(1, 0.4 * cm))
        except Exception:
            pass

    banner_tbl = Table(
        [
            [_p("RELATÓRIO TÉCNICO DE INSPEÇÃO", st_sub)],
            [_p("GERENCIAMENTO DE RISCOS OCUPACIONAIS (NR-1 / GRO)", st_title)],
            [_p("Base Normativa: NR-1 atualizada pela Portaria MTE nº 1.419/2024 (incluindo Fatores Psicossociais)", st_sub)],
        ],
        colWidths=[usable_w],
    )
    banner_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), C_PRIMARY),
                ("LINEBELOW", (0, -1), (-1, -1), 4, C_ACCENT),
                ("LEFTPADDING", (0, 0), (-1, -1), 16),
                ("RIGHTPADDING", (0, 0), (-1, -1), 16),
                ("TOPPADDING", (0, 0), (-1, 0), 16),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 16),
            ]
        )
    )
    story.append(banner_tbl)
    story.append(Spacer(1, 0.7 * cm))

    # Quadro: Unidade Avaliada
    story.append(_p("1. IDENTIFICAÇÃO DA EMPRESA AVALIADA", st_h1))
    client_tbl = Table(
        [
            [_p("Empresa Cliente", st_bold), _p(insp.get("client_name", "-"), st_body)],
            [_p("CNPJ", st_bold), _p(insp.get("client_cnpj") or "Não informado", st_body)],
            [_p("Unidade / Setor Avaliado", st_bold), _p(insp.get("unit_sector") or "Geral", st_body)],
            [_p("Acompanhante da Visita", st_bold), _p(insp.get("companion_name") or "Não informado", st_body)],
            [_p("Data da Vistoria", st_bold), _p(_iso_to_br(insp.get("visit_date", "")), st_body)],
            [_p("Código / Status", st_bold), _p(f"{doc_code}  |  {insp.get('status', '')}", st_body)],
            [_p("Escopo / Observações", st_bold), _p(insp.get("scope_notes") or "Inspeção de conformidade NR-1 (GRO / PGR)", st_body)],
        ],
        colWidths=[5.2 * cm, usable_w - 5.2 * cm],
    )
    client_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, C_BORDER),
                ("BACKGROUND", (0, 0), (0, -1), C_LIGHT_BG),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(client_tbl)
    story.append(Spacer(1, 0.6 * cm))

    # Quadro: Empresa Emissora (White-Label)
    story.append(_p("2. EMPRESA EMISSORA E RESPONSÁVEL TÉCNICO", st_h1))
    issuer_tbl = Table(
        [
            [_p("Consultoria / Emissora", st_bold), _p(company_name, st_body)],
            [_p("CNPJ", st_bold), _p(cfg.get("cnpj") or "-", st_body)],
            [_p("Endereço", st_bold), _p(cfg.get("address") or "-", st_body)],
            [_p("Contato", st_bold), _p(f"{cfg.get('phone') or '-'}  |  {cfg.get('email') or ''}".strip(" |"), st_body)],
            [
                _p("Vistoriador / Responsável", st_bold),
                _p(f"{insp.get('inspector_name') or cfg.get('tech_responsible', '-')}  ({cfg.get('tech_role', 'SST')})", st_body),
            ],
            [_p("Emissão do Relatório", st_bold), _p(datetime.now().strftime("%d/%m/%Y às %H:%M"), st_body)],
        ],
        colWidths=[5.2 * cm, usable_w - 5.2 * cm],
    )
    issuer_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, C_BORDER),
                ("BACKGROUND", (0, 0), (0, -1), C_LIGHT_BG),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(issuer_tbl)
    story.append(PageBreak())

    # ==================== PÁGINA 2: RESUMO EXECUTIVO E GRÁFICO ====================
    story.append(_p("3. RESUMO EXECUTIVO E INDICADORES DE CONFORMIDADE", st_h1))

    c = metrics["counts"]
    kpi_tbl = Table(
        [
            [
                _p_html(f"<b>{metrics['compliance_pct']}%</b><br/>Conformidade", ParagraphStyle("K1", parent=st_center, textColor=C_PRIMARY, fontSize=11)),
                _p_html(f"<b>{c['CONFORME']}</b><br/>Conformes", ParagraphStyle("K2", parent=st_center, textColor=C_ACCENT, fontSize=11)),
                _p_html(f"<b>{c['NAO_CONFORME']}</b><br/>Não Conformes", ParagraphStyle("K3", parent=st_center, textColor=C_DANGER, fontSize=11)),
                _p_html(f"<b>{c['PARCIAL']}</b><br/>Parciais", ParagraphStyle("K4", parent=st_center, textColor=C_WARNING, fontSize=11)),
                _p_html(f"<b>{len(metrics['finished_actions'])}</b><br/>Ações Finalizadas", ParagraphStyle("K5", parent=st_center, textColor=C_INFO, fontSize=11)),
            ]
        ],
        colWidths=[usable_w / 5.0] * 5,
    )
    kpi_tbl.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.8, C_BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, C_BORDER),
                ("BACKGROUND", (0, 0), (-1, -1), C_LIGHT_BG),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    story.append(kpi_tbl)
    story.append(Spacer(1, 0.5 * cm))

    # Gráfico de barras empilhadas por bloco (a altura de cada coluna bate exatamente com o total de itens do bloco)
    if metrics["blocks"]:
        max_total = max((b["total"] for b in metrics["blocks"]), default=6)
        drawing = Drawing(usable_w, 206)
        drawing.add(String(0, 190, "Distribuição de Conformidade por Bloco NR-1", fontName="Helvetica-Bold", fontSize=10, fillColor=C_PRIMARY))
        bc = VerticalBarChart()
        bc.x = 30
        bc.y = 48
        bc.height = 122
        bc.width = usable_w - 50
        bc.categoryAxis.style = "stacked"
        bc.data = [
            [b["CONFORME"] for b in metrics["blocks"]],
            [b["PARCIAL"] for b in metrics["blocks"]],
            [b["NAO_CONFORME"] for b in metrics["blocks"]],
            [b["NA"] for b in metrics["blocks"]],
        ]
        bc.categoryAxis.categoryNames = [f"{b['code']} ({b['total']} itens)" for b in metrics["blocks"]]
        bc.categoryAxis.labels.dy = -6
        bc.valueAxis.valueMin = 0
        bc.valueAxis.valueMax = max(max_total, 1)
        bc.valueAxis.valueStep = 1 if max_total <= 12 else max(1, round(max_total / 6))
        bc.valueAxis.visibleGrid = 1
        bc.valueAxis.gridStrokeColor = colors.HexColor("#E2E8F0")
        bc.valueAxis.gridStrokeWidth = 0.5
        bc.barLabelFormat = lambda v: str(int(v)) if v and v > 0 else ""
        bc.barLabels.nudge = -8
        bc.barLabels.fontName = "Helvetica-Bold"
        bc.barLabels.fontSize = 8
        bc.barLabels.fillColor = colors.white
        bc.bars[0].fillColor = C_ACCENT
        bc.bars[1].fillColor = C_WARNING
        bc.bars[2].fillColor = C_DANGER
        bc.bars[3].fillColor = C_MUTED
        drawing.add(bc)
        drawing.add(String(30, 8, "Verde: Conforme   |   Âmbar: Parcial   |   Vermelho: Não Conforme   |   Cinza: N/A", fontName="Helvetica", fontSize=8.2, fillColor=C_MUTED))
        story.append(drawing)
        story.append(Spacer(1, 0.4 * cm))

    # Bloco Humanizado NR-1 (Fatores Psicossociais)
    if metrics["psy_items"]:
        psy_lines = []
        for pit, pans in metrics["psy_items"]:
            lbl, _col = STATUS_LABEL.get(pans.get("status", ""), ("NÃO RESPONDIDO", C_MUTED))
            obs_txt = f" — {pans['observation']}" if pans.get("observation") else ""
            psy_lines.append(f"• Item {pit['item_code']} ({lbl}){obs_txt}")
        psy_tbl = Table(
            [
                [_p("OLHAR HUMANIZADO — FATORES DE RISCO PSICOSSOCIAIS (PORTARIA MTE Nº 1.419/2024)", st_h2)],
                [_p("Avaliação focada em organização do trabalho, ritmo, metas, autonomia e suporte de liderança (sem registro de dados clínicos individuais, em conformidade com a LGPD).", st_small)],
                [_p("\n".join(psy_lines), st_body)],
            ],
            colWidths=[usable_w],
        )
        psy_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), C_PSY_BG),
                    ("LINEBEFORE", (0, 0), (0, -1), 3, C_INFO),
                    ("LEFTPADDING", (0, 0), (-1, -1), 10),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(psy_tbl)
        story.append(Spacer(1, 0.5 * cm))

    # ==================== DETALHAMENTO DO CHECKLIST + FOTOS JUNTO AOS ITENS ====================
    story.append(_p("4. AUDITORIA DO PLANO SGG, CHECKLIST NR-1 E EVIDÊNCIAS FOTOGRÁFICAS", st_h1))

    def _render_audit_entry(code: str, title_text: str, extra_meta: str, ans: Dict[str, Any], photos_list: List[Dict[str, Any]]) -> None:
        st_code = ans.get("status", "")
        st_lbl, st_col = STATUS_LABEL.get(st_code, ("NÃO RESPONDIDO", C_MUTED))

        st_badge_style = ParagraphStyle("Badge", parent=st_bold, textColor=colors.white, alignment=TA_CENTER, fontSize=8)
        item_rows = [
            [
                _p_html(f"<b>[{escape(code)}]</b> {escape(title_text)}", st_body),
                _p(st_lbl, st_badge_style),
            ]
        ]
        if extra_meta:
            item_rows.append([_p(extra_meta, st_small), ""])
        if ans.get("observation"):
            item_rows.append([_p_html(f"<b>Observação:</b> {escape(ans['observation'])}", st_small), ""])
        if ans.get("action_description"):
            act_info = f"<b>Ação ({escape(ans.get('action_status', 'PENDENTE'))}):</b> {escape(ans['action_description'])}"
            if ans.get("action_responsible"):
                act_info += f"  |  <b>Resp.:</b> {escape(ans['action_responsible'])}"
            if ans.get("action_deadline"):
                act_info += f"  |  <b>Prazo:</b> {escape(ans['action_deadline'])}"
            item_rows.append([_p_html(act_info, st_small), ""])

        item_tbl = Table(item_rows, colWidths=[usable_w - 3.2 * cm, 3.2 * cm])
        t_style = [
            ("BOX", (0, 0), (-1, -1), 0.5, C_BORDER),
            ("BACKGROUND", (1, 0), (1, 0), st_col),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]
        if len(item_rows) > 1:
            for r_i in range(1, len(item_rows)):
                t_style.append(("SPAN", (0, r_i), (1, r_i)))
                t_style.append(("BACKGROUND", (0, r_i), (1, r_i), C_LIGHT_BG))
        item_tbl.setStyle(TableStyle(t_style))

        block_elements: List[Any] = [item_tbl]
        valid_photos = [p for p in photos_list if p.get("file_path") and os.path.isfile(p["file_path"])]
        if valid_photos:
            photo_grid_rows = []
            pair_cells = []
            cell_w = usable_w / 2.0
            for ph in valid_photos:
                try:
                    img_flow = _scaled_rl_image(ph["file_path"], cell_w - 0.8 * cm, 5.2 * cm)
                    cap = ph.get("caption") or "Evidência fotográfica"
                    meta = f"{ph.get('captured_at', '')}  |  Setor: {ph.get('sector') or '-'}"
                    cell_content = [
                        img_flow,
                        Spacer(1, 0.12 * cm),
                        _p_html(f"<b>{escape(cap)}</b><br/>{escape(meta)}", st_small),
                    ]
                    pair_cells.append(cell_content)
                except Exception:
                    continue
                if len(pair_cells) == 2:
                    photo_grid_rows.append(pair_cells)
                    pair_cells = []
            if pair_cells:
                pair_cells.append("")
                photo_grid_rows.append(pair_cells)

            if photo_grid_rows:
                ph_tbl = Table(photo_grid_rows, colWidths=[cell_w, cell_w])
                ph_tbl.setStyle(
                    TableStyle(
                        [
                            ("BOX", (0, 0), (-1, -1), 0.4, C_BORDER),
                            ("INNERGRID", (0, 0), (-1, -1), 0.3, C_BORDER),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("LEFTPADDING", (0, 0), (-1, -1), 6),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                            ("TOPPADDING", (0, 0), (-1, -1), 6),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                        ]
                    )
                )
                block_elements.append(ph_tbl)

        block_elements.append(Spacer(1, 0.25 * cm))
        story.append(KeepTogether(block_elements))

    # 1º: Ações importadas do SGG (auditadas primeiro!)
    if sgg_actions:
        story.append(_p("0. Auditoria do Plano de Ação PGR (Importado do SGG)", st_h2))
        for act in sgg_actions:
            meta_sgg = (
                f"Tipo: {act.get('action_type', 'Ação')}  |  Prioridade: {act.get('priority', 'Média')}  |  "
                f"Imediata: {act.get('immediate', 'N')}  |  Cronograma SGG: {act.get('schedule_text') or '-'}  |  "
                f"Responsável: {act.get('responsible') or '-'}"
            )
            _render_audit_entry(
                code=act["action_code"],
                title_text=act["description"],
                extra_meta=meta_sgg,
                ans=sgg_answers_map.get(act["id"], {}),
                photos_list=sgg_photos_by_action.get(act["id"], []),
            )

    # 2º: Blocos NR-1 padrão
    current_block = None
    for it in seq_items:
        if it["block_id"] != current_block:
            current_block = it["block_id"]
            story.append(_p(it["block_title"], st_h2))

        _render_audit_entry(
            code=it["item_code"],
            title_text=it["question"],
            extra_meta="",
            ans=answers_map.get(it["id"], {}),
            photos_list=photos_by_item.get(it["id"], []),
        )

    # ==================== PLANO DE AÇÃO CONSOLIDADO + AÇÕES FINALIZADAS ====================
    story.append(PageBreak())
    story.append(_p("5. PLANO DE AÇÃO CONSOLIDADO — PENDENTES E EM ANDAMENTO", st_h1))
    if not metrics["pending_actions"]:
        story.append(_p("Nenhuma ação pendente registrada nesta inspeção.", st_body))
    else:
        th_style = ParagraphStyle("TH", parent=st_bold, textColor=colors.white)
        p_rows = [[_p("Item", th_style), _p("Ação Recomendada", th_style), _p("Responsável", th_style), _p("Prazo", th_style), _p("Status", th_style)]]
        for it, ans in metrics["pending_actions"]:
            p_rows.append(
                [
                    _p(it["item_code"], st_body),
                    _p(ans.get("action_description") or f"Tratar item {it['item_code']} ({ans.get('status')})", st_body),
                    _p(ans.get("action_responsible") or "-", st_body),
                    _p(ans.get("action_deadline") or "-", st_body),
                    _p(ans.get("action_status") or "PENDENTE", st_body),
                ]
            )
        ptbl = Table(p_rows, colWidths=[1.4 * cm, usable_w - 7.8 * cm, 2.6 * cm, 2.0 * cm, 1.8 * cm], repeatRows=1)
        ptbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), C_PRIMARY),
                    ("GRID", (0, 0), (-1, -1), 0.5, C_BORDER),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, C_LIGHT_BG]),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(ptbl)

    story.append(Spacer(1, 0.6 * cm))
    story.append(_p("6. AÇÕES FINALIZADAS / CONCLUÍDAS", st_h1))
    if not metrics["finished_actions"]:
        story.append(_p("Nenhuma ação marcada como finalizada até o momento.", st_body))
    else:
        f_rows = [
            [
                _p("Item", ParagraphStyle("TH2", parent=st_bold, textColor=colors.white)),
                _p("Ação Executada", ParagraphStyle("TH2", parent=st_bold, textColor=colors.white)),
                _p("Responsável", ParagraphStyle("TH2", parent=st_bold, textColor=colors.white)),
                _p("Concluída em", ParagraphStyle("TH2", parent=st_bold, textColor=colors.white)),
            ]
        ]
        for it, ans in metrics["finished_actions"]:
            f_rows.append(
                [
                    _p(it["item_code"], st_body),
                    _p(ans.get("action_description") or f"Item {it['item_code']} regularizado", st_body),
                    _p(ans.get("action_responsible") or "-", st_body),
                    _p(ans.get("action_completed_at") or "-", st_body),
                ]
            )
        ftbl = Table(f_rows, colWidths=[1.5 * cm, usable_w - 7.3 * cm, 3.0 * cm, 2.8 * cm], repeatRows=1)
        ftbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), C_ACCENT),
                    ("GRID", (0, 0), (-1, -1), 0.5, C_BORDER),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, C_LIGHT_BG]),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(ftbl)

    # ==================== TERMO DE ACEITE E ASSINATURA DUPLA ====================
    story.append(Spacer(1, 0.8 * cm))
    story.append(_p("7. TERMO DE CIÊNCIA, ACEITE E ASSINATURAS", st_h1))
    termo_txt = (
        "Declaramos ciência das verificações técnicas realizadas conforme a NR-1 (Gerenciamento de Riscos Ocupacionais — GRO / PGR), "
        "das evidências fotográficas anexadas e dos prazos definidos no Plano de Ação acima."
    )
    if insp.get("return_visit_date"):
        termo_txt += (
            f"\nVisita de Retorno / Reavaliação combinada em comum acordo para: {_iso_to_br(insp['return_visit_date'])} "
            "(observando-se que, conforme a NR-1, situações de Risco Ocupacional Evidente ou Grave e Iminente exigem ação/paralisação imediata)."
        )
    story.append(_p(termo_txt, st_body))
    story.append(Spacer(1, 0.4 * cm))

    def _sig_block(title: str, path: str, name: str, role: str, doc_num: str, signed_at: str) -> List[Any]:
        elems: List[Any] = [_p_html(f"<b>{escape(title)}</b>", st_center), Spacer(1, 0.15 * cm)]
        if path and os.path.isfile(path):
            try:
                sig_im = _scaled_rl_image(path, 6.2 * cm, 2.2 * cm)
                sig_im.hAlign = "CENTER"
                elems.append(sig_im)
            except Exception:
                elems.append(Spacer(1, 1.8 * cm))
        else:
            elems.append(Spacer(1, 1.8 * cm))
        elems.append(_p("________________________________________", st_center))
        elems.append(_p_html(f"<b>{escape(name or 'Não assinado')}</b>", st_center))
        elems.append(_p(f"{role or '-'}  |  Doc/Reg: {doc_num or '-'}", ParagraphStyle("SC", parent=st_small, alignment=TA_CENTER)))
        elems.append(_p(f"Assinado em: {signed_at or '-'}", ParagraphStyle("SC2", parent=st_small, alignment=TA_CENTER)))
        return elems

    sig_tbl = Table(
        [
            [
                _sig_block(
                    "RESPONSÁVEL TÉCNICO (INSPETOR)",
                    insp.get("inspector_sig_path", ""),
                    insp.get("inspector_sig_name") or insp.get("inspector_name", ""),
                    insp.get("inspector_sig_role") or cfg.get("tech_role", ""),
                    insp.get("inspector_sig_doc") or insp.get("inspector_registry", ""),
                    insp.get("inspector_signed_at", ""),
                ),
                _sig_block(
                    "ACEITE DO REPRESENTANTE DO CLIENTE",
                    insp.get("client_sig_path", ""),
                    insp.get("client_sig_name") or insp.get("companion_name", ""),
                    insp.get("client_sig_role", ""),
                    insp.get("client_sig_doc", ""),
                    insp.get("client_signed_at", ""),
                ),
            ]
        ],
        colWidths=[usable_w / 2.0, usable_w / 2.0],
    )
    sig_tbl.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.6, C_BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, C_BORDER),
                ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    story.append(KeepTogether([sig_tbl]))

    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    db.save_inspection_pdf_path(inspection_id, output_path, actor=actor)
    return output_path
