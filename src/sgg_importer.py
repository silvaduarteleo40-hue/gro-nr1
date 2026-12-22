"""Leitor nativo de planilhas .xlsx exportadas do sistema SGG (sem dependencias externas)."""

from __future__ import annotations

import os
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from typing import Any, Dict, List, Tuple

from src.config import DATA_DIR

SGG_FOLDER = os.path.join(DATA_DIR, "planos_sgg")
os.makedirs(SGG_FOLDER, exist_ok=True)

NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def _norm(text: str) -> str:
    s = unicodedata.normalize("NFKD", (text or "").strip().lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", s)


def _col_letters_to_index(cell_ref: str) -> int:
    letters = "".join(ch for ch in cell_ref if ch.isalpha()).upper()
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def _read_xlsx_rows(xlsx_path: str) -> List[List[str]]:
    """Lê a aba 'Dados' (ou a primeira aba) de um arquivo .xlsx usando apenas stdlib."""
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        shared_strings: List[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root_ss = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root_ss.findall(f"{{{NS_MAIN}}}si"):
                parts = [t.text or "" for t in si.findall(f".//{{{NS_MAIN}}}t")]
                shared_strings.append("".join(parts))

        # Localiza a primeira sheet (ou sheet1.xml)
        sheet_xml_path = "xl/worksheets/sheet1.xml"
        if sheet_xml_path not in zf.namelist():
            sheets = sorted(n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
            if not sheets:
                raise ValueError("Nenhuma planilha encontrada dentro do arquivo .xlsx.")
            sheet_xml_path = sheets[0]

        root_sh = ET.fromstring(zf.read(sheet_xml_path))
        rows_out: List[List[str]] = []

        for row_el in root_sh.findall(f".//{{{NS_MAIN}}}sheetData/{{{NS_MAIN}}}row"):
            row_map: Dict[int, str] = {}
            max_col = -1
            for c_el in row_el.findall(f"{{{NS_MAIN}}}c"):
                ref = c_el.attrib.get("r", "")
                col_idx = _col_letters_to_index(ref) if ref else (max_col + 1)
                c_type = c_el.attrib.get("t", "")
                val = ""
                if c_type == "s":
                    v_el = c_el.find(f"{{{NS_MAIN}}}v")
                    if v_el is not None and v_el.text is not None:
                        s_idx = int(v_el.text)
                        val = shared_strings[s_idx] if 0 <= s_idx < len(shared_strings) else ""
                elif c_type == "inlineStr":
                    val = "".join(t.text or "" for t in c_el.findall(f".//{{{NS_MAIN}}}t"))
                else:
                    v_el = c_el.find(f"{{{NS_MAIN}}}v")
                    if v_el is not None and v_el.text is not None:
                        val = v_el.text
                row_map[col_idx] = val
                if col_idx > max_col:
                    max_col = col_idx

            if max_col >= 0:
                row_list = [row_map.get(i, "") for i in range(max_col + 1)]
                rows_out.append(row_list)

        return rows_out


def _format_months_schedule(months: List[int]) -> str:
    if not months:
        return ""
    months = sorted(set(months))
    if len(months) == 1:
        return f"Mês {months[0]}"
    # Verifica se é faixa contínua
    if months == list(range(months[0], months[-1] + 1)):
        return f"Meses {months[0]} a {months[-1]}"
    return "Meses " + ", ".join(str(m) for m in months)


def parse_sgg_xlsx(xlsx_path: str) -> List[Dict[str, Any]]:
    """Extrai todas as ações do Plano de Ação exportado do SGG (.xlsx)."""
    if not xlsx_path.lower().endswith(".xlsx"):
        raise ValueError(
            "Formato não suportado diretamente. Salve a planilha do SGG como '.xlsx' (Pasta de Trabalho do Excel) antes de importar."
        )

    rows = _read_xlsx_rows(xlsx_path)
    if not rows:
        return []

    # Procura a linha de cabeçalho que contenha a coluna 'Ação'
    header_idx = -1
    col_map: Dict[str, int] = {}
    month_cols: List[Tuple[int, int]] = []  # (col_idx, month_number)

    for r_idx, row in enumerate(rows[:10]):
        normed = [_norm(c) for c in row]
        if "acao" in normed:
            header_idx = r_idx
            for c_idx, cname in enumerate(normed):
                if cname in ("tipo", "acao", "imediata", "inicio", "prazo", "prioridade", "responsavel"):
                    col_map[cname] = c_idx
                m = re.match(r"^mes\s*(\d+)$", cname)
                if m:
                    month_cols.append((c_idx, int(m.group(1))))
            break

    if header_idx < 0 or "acao" not in col_map:
        raise ValueError("Cabeçalho do SGG não reconhecido (coluna 'Ação' não encontrada).")

    actions: List[Dict[str, Any]] = []
    seq = 1

    for row in rows[header_idx + 1 :]:
        def _get(key: str) -> str:
            idx = col_map.get(key)
            if idx is None or idx >= len(row):
                return ""
            return re.sub(r"\s+", " ", (row[idx] or "").replace("\r", " ").replace("\n", " ")).strip()

        desc = _get("acao")
        if not desc:
            continue

        action_type = _get("tipo") or "Ação"
        imediata_raw = _get("imediata").upper()
        immediate = "S" if imediata_raw.startswith("S") else "N"
        prazo_raw = _get("prazo")
        priority = _get("prioridade") or "Média"
        responsible = _get("responsavel")

        marked_months = []
        for c_idx, m_num in month_cols:
            if c_idx < len(row) and (row[c_idx] or "").strip().upper() == "X":
                marked_months.append(m_num)

        schedule_parts = []
        if immediate == "S":
            schedule_parts.append("IMEDIATA")
        if prazo_raw:
            schedule_parts.append(prazo_raw)
        months_str = _format_months_schedule(marked_months)
        if months_str:
            schedule_parts.append(months_str)
        schedule_text = " | ".join(schedule_parts) or "Conforme cronograma SGG"

        actions.append(
            {
                "action_code": f"SGG-{seq:02d}",
                "action_type": action_type,
                "description": desc,
                "immediate": immediate,
                "schedule_text": schedule_text,
                "priority": priority,
                "responsible": responsible,
            }
        )
        seq += 1

    return actions


def find_matching_sgg_files(client_name: str) -> List[Tuple[str, int]]:
    """Procura arquivos .xlsx em dados_locais/planos_sgg e dados_locais que correspondam ao nome do cliente."""
    target = _norm(client_name)
    if not target:
        return []
    tokens = [t for t in target.split() if len(t) >= 3]
    matches: List[Tuple[str, int]] = []

    search_dirs = [SGG_FOLDER, DATA_DIR]
    seen = set()
    for folder in search_dirs:
        if not os.path.isdir(folder):
            continue
        for fname in os.listdir(folder):
            if not fname.lower().endswith(".xlsx") or fname.startswith("~$"):
                continue
            fpath = os.path.join(folder, fname)
            if fpath in seen:
                continue
            seen.add(fpath)

            fname_norm = _norm(fname)
            matched = target in fname_norm or (tokens and all(t in fname_norm for t in tokens[:2]))
            try:
                parsed = parse_sgg_xlsx(fpath)
            except Exception:
                continue
            if not parsed:
                continue

            if not matched:
                # Verifica se a coluna Responsável dentro da planilha cita o cliente
                for act in parsed:
                    resp_norm = _norm(act.get("responsible", ""))
                    if resp_norm and (target in resp_norm or resp_norm in target):
                        matched = True
                        break

            if matched:
                matches.append((fpath, len(parsed)))

    return matches
