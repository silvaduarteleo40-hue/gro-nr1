"""Motor de Sincronizacao Hibrida (Opcao A: Wi-Fi Local + Opcao C: Supabase).

Usa apenas a biblioteca padrao do Python (http.server, urllib, threading,
secrets, hmac, json) para manter o .exe leve e sem dependencias extras.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
import re
import secrets
import socket
import threading
from typing import Any, Dict, List, Optional, Tuple
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest

from src.config import MOBILE_WEB_DIR, PHOTOS_DIR, SIGNATURES_DIR
from src.database import Database, _new_uuid, _now_iso, _now_utc_iso
from src.security import compute_file_sha256

MAX_MEDIA_BYTES = 10 * 1024 * 1024  # 10 MB de limite de seguranca no upload local
SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]")


def get_local_lan_ip() -> str:
    """Descobre o IP local da rede Wi-Fi/LAN sem enviar dados para a internet."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 80))
        ip = s.getsockname()[0]
    except OSError:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip


def _sanitize_filename(name: str, fallback_ext: str = ".jpg") -> str:
    base = os.path.basename((name or "").strip())
    clean = SAFE_FILENAME_RE.sub("_", base)
    if not clean or clean in (".", ".."):
        clean = f"media_{_new_uuid()[:8]}{fallback_ext}"
    if "." not in clean:
        clean += fallback_ext
    return clean[:120]


def _is_newer_or_equal(incoming_ts: str, current_ts: str) -> bool:
    if not current_ts:
        return True
    if not incoming_ts:
        return False
    return incoming_ts >= current_ts


# ==================== PACOTE ENXUTO PARA O APK (PULL) ====================
def build_field_package(db: Database, inspector_username: Optional[str] = None) -> Dict[str, Any]:
    """Monta pacote enxuto de campo: somente checklist ativo, clientes ativos e visitas abertas.

    Nao envia historico antigo nem fotos antigas, mantendo o APK sempre leve.
    """
    state = db.get_sync_state()
    inspector_filter_id: Optional[int] = None
    inspector_sync_uuid: Optional[str] = None

    with db._connect() as conn:
        if inspector_username:
            u = conn.execute(
                "SELECT id, sync_uuid FROM users WHERE username = ? AND active = 1",
                (inspector_username.strip().lower(),),
            ).fetchone()
            if u:
                inspector_filter_id = u["id"]
                inspector_sync_uuid = u["sync_uuid"]

        blocks = [
            dict(r)
            for r in conn.execute(
                "SELECT sync_uuid, code, title, description, sort_order, is_default, active, updated_at "
                "FROM checklist_blocks WHERE active = 1 ORDER BY is_default DESC, sort_order, id"
            ).fetchall()
        ]

        items = [
            dict(r)
            for r in conn.execute(
                """
                SELECT ci.sync_uuid, cb.sync_uuid AS block_sync_uuid, ci.item_code,
                       ci.question, ci.sort_order, ci.active, ci.updated_at
                FROM checklist_items ci
                JOIN checklist_blocks cb ON cb.id = ci.block_id
                WHERE ci.active = 1 AND cb.active = 1
                ORDER BY cb.sort_order, ci.sort_order, ci.id
                """
            ).fetchall()
        ]

        clients = [
            dict(r)
            for r in conn.execute(
                "SELECT sync_uuid, name, cnpj, address, contact_name, contact_info, active, updated_at "
                "FROM clients WHERE active = 1 ORDER BY name"
            ).fetchall()
        ]

        visit_clauses = ["sv.status IN ('AGENDADA', 'EM_ANDAMENTO')"]
        visit_params: List[Any] = []
        if inspector_filter_id is not None:
            visit_clauses.append("(sv.inspector_id = ? OR sv.inspector_id IS NULL)")
            visit_params.append(inspector_filter_id)

        visits = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT sv.sync_uuid, c.sync_uuid AS client_sync_uuid, sv.client_name, sv.client_cnpj,
                       sv.contact_name, sv.contact_info, sv.visit_date, sv.visit_type,
                       u.sync_uuid AS inspector_sync_uuid, COALESCE(u.username, '') AS inspector_username,
                       sv.status, sv.notes, sv.updated_at
                FROM scheduled_visits sv
                LEFT JOIN clients c ON c.id = sv.client_id
                LEFT JOIN users u ON u.id = sv.inspector_id
                WHERE {' AND '.join(visit_clauses)}
                ORDER BY sv.visit_date ASC, sv.id ASC
                """,
                visit_params,
            ).fetchall()
        ]

        users_public = [
            dict(r)
            for r in conn.execute(
                "SELECT sync_uuid, username, full_name, role, registry, active, updated_at "
                "FROM users WHERE active = 1 ORDER BY full_name"
            ).fetchall()
        ]

        sgg_actions = [
            {
                "sync_uuid": f"sgg-{r['id']}",
                "sgg_action_id": r["id"],
                "client_name": r["client_name"],
                "action_code": r["action_code"],
                "action_type": r["action_type"],
                "description": r["description"],
                "immediate": r["immediate"],
                "schedule_text": r["schedule_text"],
                "priority": r["priority"],
                "responsible": r["responsible"],
            }
            for r in conn.execute(
                "SELECT * FROM client_sgg_actions WHERE active = 1 ORDER BY id ASC"
            ).fetchall()
        ]

    return {
        "protocol_version": "1.1",
        "generated_at": _now_utc_iso(),
        "pc_device_id": state.get("device_id", ""),
        "inspector_sync_uuid": inspector_sync_uuid or "",
        "company": db.get_company_config(),
        "users": users_public,
        "checklist_blocks": blocks,
        "checklist_items": items,
        "clients": clients,
        "scheduled_visits": visits,
        "client_sgg_actions": sgg_actions,
    }


# ==================== MERGE SEGURO DE DADOS RECEBIDOS (PUSH) ====================
def apply_incoming_payload(
    db: Database,
    payload: Dict[str, Any],
    channel: str = "LOCAL_WIFI",
    peer_device_id: str = "",
) -> Dict[str, Any]:
    """Aplica inspecoes, respostas e metadados de fotos vindos do APK ou da Nuvem.

    Regras de seguranca:
    - Correspondencia sempre por sync_uuid (evita colisao de IDs AUTOINCREMENT).
    - Respeita updated_at (Last-Write-Wins).
    - Nunca permite alterar visit_date de uma inspecao com date_locked=1.
    """
    confirmed: Dict[str, List[str]] = {
        "scheduled_visits": [],
        "inspections": [],
        "inspection_answers": [],
        "inspection_sgg_answers": [],
        "inspection_photos": [],
    }
    now_utc = _now_utc_iso()
    total_applied = 0

    with db._connect() as conn:
        # Mapas auxiliares sync_uuid -> id local
        user_by_uuid = {
            r["sync_uuid"]: r["id"]
            for r in conn.execute("SELECT id, sync_uuid FROM users").fetchall()
            if r["sync_uuid"]
        }
        user_by_name = {
            r["username"].lower(): r["id"]
            for r in conn.execute("SELECT id, username FROM users").fetchall()
        }
        fallback_user = conn.execute("SELECT id FROM users ORDER BY id ASC LIMIT 1").fetchone()
        fallback_user_id = fallback_user["id"] if fallback_user else None

        block_by_uuid = {
            r["sync_uuid"]: r["id"]
            for r in conn.execute("SELECT id, sync_uuid FROM checklist_blocks").fetchall()
            if r["sync_uuid"]
        }
        item_by_uuid = {
            r["sync_uuid"]: r["id"]
            for r in conn.execute("SELECT id, sync_uuid FROM checklist_items").fetchall()
            if r["sync_uuid"]
        }
        visit_by_uuid = {
            r["sync_uuid"]: r["id"]
            for r in conn.execute("SELECT id, sync_uuid FROM scheduled_visits").fetchall()
            if r["sync_uuid"]
        }
        insp_by_uuid = {
            r["sync_uuid"]: r["id"]
            for r in conn.execute("SELECT id, sync_uuid FROM inspections").fetchall()
            if r["sync_uuid"]
        }

        # 1. Atualizacao de status de visitas vindas do campo
        for v in payload.get("scheduled_visits", []):
            suuid = (v.get("sync_uuid") or "").strip()
            if not suuid or suuid not in visit_by_uuid:
                continue
            vid = visit_by_uuid[suuid]
            cur_row = conn.execute("SELECT status, updated_at FROM scheduled_visits WHERE id = ?", (vid,)).fetchone()
            inc_ts = (v.get("updated_at") or now_utc).strip()
            new_status = (v.get("status") or "").strip()
            if new_status in ("AGENDADA", "EM_ANDAMENTO", "CONCLUIDA", "CANCELADA") and _is_newer_or_equal(
                inc_ts, cur_row["updated_at"] or ""
            ):
                conn.execute(
                    "UPDATE scheduled_visits SET status = ?, updated_at = ?, sync_status = 'SYNCED', synced_at = ? WHERE id = ?",
                    (new_status, inc_ts, now_utc, vid),
                )
                total_applied += 1
            confirmed["scheduled_visits"].append(suuid)

        # 2. Inspecoes
        for ins in payload.get("inspections", []):
            suuid = (ins.get("sync_uuid") or "").strip()
            if not suuid:
                continue
            inc_ts = (ins.get("updated_at") or now_utc).strip()
            visit_id = visit_by_uuid.get((ins.get("visit_sync_uuid") or "").strip())
            inspector_id = (
                user_by_uuid.get((ins.get("inspector_sync_uuid") or "").strip())
                or user_by_name.get((ins.get("inspector_username") or "").strip().lower())
                or fallback_user_id
            )
            if inspector_id is None:
                continue

            existing = conn.execute(
                "SELECT id, visit_date, date_locked, updated_at FROM inspections WHERE sync_uuid = ?",
                (suuid,),
            ).fetchone()

            if existing:
                if _is_newer_or_equal(inc_ts, existing["updated_at"] or ""):
                    final_date = (
                        existing["visit_date"]
                        if existing["date_locked"]
                        else (ins.get("visit_date") or existing["visit_date"])
                    )
                    conn.execute(
                        """
                        UPDATE inspections
                        SET unit_sector = ?, companion_name = ?, visit_date = ?, scope_notes = ?,
                            status = ?, inspector_sig_name = ?, inspector_sig_role = ?,
                            inspector_sig_doc = ?, inspector_signed_at = ?, inspector_sig_hash = ?,
                            client_sig_name = ?, client_sig_role = ?, client_sig_doc = ?,
                            client_signed_at = ?, client_sig_hash = ?, return_visit_date = ?,
                            updated_at = ?, sync_status = 'SYNCED', synced_at = ?
                        WHERE id = ?
                        """,
                        (
                            (ins.get("unit_sector") or "").strip(),
                            (ins.get("companion_name") or "").strip(),
                            final_date,
                            (ins.get("scope_notes") or "").strip(),
                            ins.get("status") if ins.get("status") in ("EM_ANDAMENTO", "FINALIZADA") else "EM_ANDAMENTO",
                            (ins.get("inspector_sig_name") or "").strip(),
                            (ins.get("inspector_sig_role") or "").strip(),
                            (ins.get("inspector_sig_doc") or "").strip(),
                            (ins.get("inspector_signed_at") or "").strip(),
                            (ins.get("inspector_sig_hash") or "").strip(),
                            (ins.get("client_sig_name") or "").strip(),
                            (ins.get("client_sig_role") or "").strip(),
                            (ins.get("client_sig_doc") or "").strip(),
                            (ins.get("client_signed_at") or "").strip(),
                            (ins.get("client_sig_hash") or "").strip(),
                            (ins.get("return_visit_date") or "").strip(),
                            inc_ts,
                            now_utc,
                            existing["id"],
                        ),
                    )
                    total_applied += 1
                insp_by_uuid[suuid] = existing["id"]
            else:
                cur = conn.execute(
                    """
                    INSERT INTO inspections (
                        visit_id, client_name, client_cnpj, unit_sector, companion_name,
                        visit_date, date_locked, scope_notes, inspector_id, status,
                        inspector_sig_name, inspector_sig_role, inspector_sig_doc, inspector_signed_at, inspector_sig_hash,
                        client_sig_name, client_sig_role, client_sig_doc, client_signed_at, client_sig_hash,
                        return_visit_date,
                        created_at, updated_at, sync_uuid, sync_status, synced_at, origin_device_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'SYNCED', ?, ?)
                    """,
                    (
                        visit_id,
                        (ins.get("client_name") or "Cliente").strip(),
                        (ins.get("client_cnpj") or "").strip(),
                        (ins.get("unit_sector") or "").strip(),
                        (ins.get("companion_name") or "").strip(),
                        (ins.get("visit_date") or datetime.now().strftime("%Y-%m-%d")).strip(),
                        1 if ins.get("date_locked") else 0,
                        (ins.get("scope_notes") or "").strip(),
                        inspector_id,
                        ins.get("status") if ins.get("status") in ("EM_ANDAMENTO", "FINALIZADA") else "EM_ANDAMENTO",
                        (ins.get("inspector_sig_name") or "").strip(),
                        (ins.get("inspector_sig_role") or "").strip(),
                        (ins.get("inspector_sig_doc") or "").strip(),
                        (ins.get("inspector_signed_at") or "").strip(),
                        (ins.get("inspector_sig_hash") or "").strip(),
                        (ins.get("client_sig_name") or "").strip(),
                        (ins.get("client_sig_role") or "").strip(),
                        (ins.get("client_sig_doc") or "").strip(),
                        (ins.get("client_signed_at") or "").strip(),
                        (ins.get("client_sig_hash") or "").strip(),
                        (ins.get("return_visit_date") or "").strip(),
                        (ins.get("created_at") or _now_iso()).strip(),
                        inc_ts,
                        suuid,
                        now_utc,
                        (ins.get("origin_device_id") or peer_device_id).strip(),
                    ),
                )
                insp_by_uuid[suuid] = cur.lastrowid
                total_applied += 1
            # Blocos auxiliares (Outras NRs) ativados em campo para esta inspecao
            extra_uuids = ins.get("extra_block_sync_uuids")
            if isinstance(extra_uuids, list):
                cur_insp_id = insp_by_uuid[suuid]
                conn.execute("DELETE FROM inspection_extra_blocks WHERE inspection_id = ?", (cur_insp_id,))
                for buuid in extra_uuids:
                    bid = block_by_uuid.get((buuid or "").strip())
                    if bid:
                        conn.execute(
                            "INSERT OR IGNORE INTO inspection_extra_blocks (inspection_id, block_id) VALUES (?, ?)",
                            (cur_insp_id, bid),
                        )
            confirmed["inspections"].append(suuid)

        # 3. Respostas do checklist
        for ans in payload.get("inspection_answers", []):
            suuid = (ans.get("sync_uuid") or "").strip()
            insp_id = insp_by_uuid.get((ans.get("inspection_sync_uuid") or "").strip())
            item_id = item_by_uuid.get((ans.get("item_sync_uuid") or "").strip())
            if not suuid or not insp_id or not item_id:
                continue
            inc_ts = (ans.get("updated_at") or now_utc).strip()
            existing = conn.execute(
                "SELECT id, updated_at FROM inspection_answers WHERE inspection_id = ? AND item_id = ?",
                (insp_id, item_id),
            ).fetchone()
            status_val = ans.get("status") if ans.get("status") in ("", "CONFORME", "NAO_CONFORME", "PARCIAL", "NA") else ""
            act_status = (
                ans.get("action_status")
                if ans.get("action_status") in ("PENDENTE", "EM_ANDAMENTO", "FINALIZADA")
                else "PENDENTE"
            )

            if existing:
                if _is_newer_or_equal(inc_ts, existing["updated_at"] or ""):
                    conn.execute(
                        """
                        UPDATE inspection_answers
                        SET status = ?, observation = ?, action_description = ?, action_responsible = ?,
                            action_deadline = ?, action_status = ?, action_completed_at = ?,
                            answered_at = ?, updated_at = ?, sync_status = 'SYNCED', synced_at = ?
                        WHERE id = ?
                        """,
                        (
                            status_val,
                            (ans.get("observation") or "").strip(),
                            (ans.get("action_description") or "").strip(),
                            (ans.get("action_responsible") or "").strip(),
                            (ans.get("action_deadline") or "").strip(),
                            act_status,
                            (ans.get("action_completed_at") or "").strip(),
                            (ans.get("answered_at") or _now_iso()).strip(),
                            inc_ts,
                            now_utc,
                            existing["id"],
                        ),
                    )
                    total_applied += 1
            else:
                conn.execute(
                    """
                    INSERT INTO inspection_answers (
                        inspection_id, item_id, status, observation,
                        action_description, action_responsible, action_deadline,
                        action_status, action_completed_at, answered_at,
                        sync_uuid, updated_at, sync_status, synced_at, origin_device_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'SYNCED', ?, ?)
                    """,
                    (
                        insp_id,
                        item_id,
                        status_val,
                        (ans.get("observation") or "").strip(),
                        (ans.get("action_description") or "").strip(),
                        (ans.get("action_responsible") or "").strip(),
                        (ans.get("action_deadline") or "").strip(),
                        act_status,
                        (ans.get("action_completed_at") or "").strip(),
                        (ans.get("answered_at") or _now_iso()).strip(),
                        suuid,
                        inc_ts,
                        now_utc,
                        (ans.get("origin_device_id") or peer_device_id).strip(),
                    ),
                )
                total_applied += 1
            confirmed["inspection_answers"].append(suuid)

        # 3.5. Respostas de auditoria do Plano de Acao SGG vindas do campo
        for sa in payload.get("inspection_sgg_answers", []):
            suuid = (sa.get("sync_uuid") or "").strip()
            insp_id = insp_by_uuid.get((sa.get("inspection_sync_uuid") or "").strip())
            sgg_id = sa.get("sgg_action_id")
            if not suuid or not insp_id or not sgg_id:
                continue
            status_val = sa.get("status") if sa.get("status") in ("", "CONFORME", "NAO_CONFORME", "PARCIAL", "NA") else ""
            act_status = (
                sa.get("action_status")
                if sa.get("action_status") in ("PENDENTE", "EM_ANDAMENTO", "FINALIZADA")
                else "PENDENTE"
            )
            conn.execute(
                """
                INSERT INTO inspection_sgg_answers (
                    inspection_id, sgg_action_id, status, observation,
                    action_description, action_responsible, action_deadline,
                    action_status, action_completed_at, answered_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(inspection_id, sgg_action_id) DO UPDATE SET
                    status = excluded.status,
                    observation = excluded.observation,
                    action_description = excluded.action_description,
                    action_responsible = excluded.action_responsible,
                    action_deadline = excluded.action_deadline,
                    action_status = excluded.action_status,
                    action_completed_at = excluded.action_completed_at,
                    answered_at = excluded.answered_at
                """,
                (
                    insp_id,
                    int(sgg_id),
                    status_val,
                    (sa.get("observation") or "").strip(),
                    (sa.get("action_description") or "").strip(),
                    (sa.get("action_responsible") or "").strip(),
                    (sa.get("action_deadline") or "").strip(),
                    act_status,
                    (sa.get("action_completed_at") or "").strip(),
                    (sa.get("answered_at") or _now_iso()).strip(),
                ),
            )
            total_applied += 1
            confirmed["inspection_sgg_answers"].append(suuid)

        # 4. Metadados de fotos (o binario e enviado em /upload-media ou Storage)
        for ph in payload.get("inspection_photos", []):
            suuid = (ph.get("sync_uuid") or "").strip()
            insp_id = insp_by_uuid.get((ph.get("inspection_sync_uuid") or "").strip())
            item_id = item_by_uuid.get((ph.get("item_sync_uuid") or "").strip())
            if not suuid or not insp_id or not item_id:
                continue
            inc_ts = (ph.get("updated_at") or now_utc).strip()
            existing = conn.execute("SELECT id FROM inspection_photos WHERE sync_uuid = ?", (suuid,)).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE inspection_photos
                    SET caption = ?, sector = ?, file_hash = COALESCE(NULLIF(?, ''), file_hash),
                        file_size = CASE WHEN ? > 0 THEN ? ELSE file_size END,
                        remote_url = COALESCE(NULLIF(?, ''), remote_url),
                        updated_at = ?, sync_status = 'SYNCED', synced_at = ?
                    WHERE id = ?
                    """,
                    (
                        (ph.get("caption") or "").strip(),
                        (ph.get("sector") or "").strip(),
                        (ph.get("file_hash") or "").strip(),
                        int(ph.get("file_size") or 0),
                        int(ph.get("file_size") or 0),
                        (ph.get("storage_path") or ph.get("remote_url") or "").strip(),
                        inc_ts,
                        now_utc,
                        existing["id"],
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO inspection_photos (
                        inspection_id, item_id, file_path, caption, sector, captured_at,
                        file_hash, file_size, remote_url,
                        sync_uuid, updated_at, sync_status, synced_at, origin_device_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'SYNCED', ?, ?)
                    """,
                    (
                        insp_id,
                        item_id,
                        (ph.get("file_path") or "").strip(),
                        (ph.get("caption") or "").strip(),
                        (ph.get("sector") or "").strip(),
                        (ph.get("captured_at") or _now_iso()).strip(),
                        (ph.get("file_hash") or "").strip(),
                        int(ph.get("file_size") or 0),
                        (ph.get("storage_path") or ph.get("remote_url") or "").strip(),
                        suuid,
                        inc_ts,
                        now_utc,
                        (ph.get("origin_device_id") or peer_device_id).strip(),
                    ),
                )
                total_applied += 1
            confirmed["inspection_photos"].append(suuid)

    db.record_sync_log(
        channel=channel,
        direction="PULL",
        status="SUCCESS",
        peer_device_id=peer_device_id,
        records_pulled=total_applied,
        details=f"Merge concluido ({total_applied} registros aplicados).",
    )
    return {"applied": total_applied, "confirmed": confirmed}


# ==================== CANAL A: SERVIDOR WI-FI LOCAL (OPCAO A) ====================
class LocalWifiSyncServer:
    """Servidor HTTP local sob demanda com PIN temporario de 6 digitos e verificacao SHA-256."""

    def __init__(self, db: Database, host: str = "0.0.0.0", port: int = 8765):
        self.db = db
        self.host = host
        self.requested_port = port
        self.bound_port: int = port
        self.pin: str = ""
        self.lan_ip: str = get_local_lan_ip()
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    @property
    def is_running(self) -> bool:
        return self._server is not None and self._thread is not None and self._thread.is_alive()

    def pairing_url(self) -> str:
        qs = urlparse.urlencode({"host": self.lan_ip, "port": self.bound_port, "pin": self.pin})
        return f"http://{self.lan_ip}:{self.bound_port}/?{qs}"

    def pairing_payload(self) -> Dict[str, Any]:
        state = self.db.get_sync_state()
        return {
            "app": "FGS_GRO_NR1",
            "mode": "LOCAL_WIFI",
            "host": self.lan_ip,
            "port": self.bound_port,
            "pin": self.pin,
            "url": self.pairing_url(),
            "device_id": state.get("device_id", ""),
        }

    def start(self) -> Dict[str, Any]:
        if self.is_running:
            return self.pairing_payload()

        self.pin = f"{secrets.randbelow(1_000_000):06d}"
        self.lan_ip = get_local_lan_ip()
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return  # silencioso para nao poluir console do .exe

            def _send_json(self, code: int, data: Dict[str, Any]) -> None:
                raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, X-FGS-PIN, X-Device-Id, X-File-Type, X-Sync-Uuid, X-Expected-Sha256, X-Filename")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.end_headers()
                self.wfile.write(raw)

            def _authorized(self) -> bool:
                provided = (self.headers.get("X-FGS-PIN") or "").strip()
                if not provided or not hmac.compare_digest(provided, parent.pin):
                    self._send_json(401, {"ok": False, "error": "PIN invalido ou ausente."})
                    return False
                return True

            def do_OPTIONS(self) -> None:
                self._send_json(200, {"ok": True})

            def _serve_mobile_web(self, req_path: str) -> None:
                web_root = os.path.abspath(MOBILE_WEB_DIR)
                if not os.path.isdir(web_root):
                    msg = (
                        "<html><body style='font-family:sans-serif;padding:24px'>"
                        "<h2>FGS GRO NR-1 — Servidor Wi-Fi Ativo</h2>"
                        "<p>Interface web mobile nao encontrada neste pacote. Use o APK instalado no celular.</p>"
                        "</body></html>"
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(msg)))
                    self.end_headers()
                    self.wfile.write(msg)
                    return

                rel = urlparse.unquote(req_path).lstrip("/")
                if not rel:
                    rel = "index.html"
                candidate = os.path.abspath(os.path.join(web_root, rel))
                # Protecao contra path traversal
                if os.path.commonpath([web_root, candidate]) != web_root:
                    self._send_json(403, {"ok": False, "error": "Acesso negado."})
                    return

                if not os.path.isfile(candidate):
                    # Fallback SPA para index.html
                    candidate = os.path.join(web_root, "index.html")
                    if not os.path.isfile(candidate):
                        self._send_json(404, {"ok": False, "error": "Pagina mobile nao encontrada."})
                        return

                ctype, _ = mimetypes.guess_type(candidate)
                if candidate.endswith(".webmanifest"):
                    ctype = "application/manifest+json"
                elif candidate.endswith(".js"):
                    ctype = "application/javascript; charset=utf-8"
                elif not ctype:
                    ctype = "application/octet-stream"

                with open(candidate, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self) -> None:
                parsed = urlparse.urlparse(self.path)

                # Pagina web/PWA mobile servida na raiz; APIs de dados continuam 100% protegidas pelo PIN
                if not parsed.path.startswith("/api/sync/"):
                    self._serve_mobile_web(parsed.path)
                    return

                if not self._authorized():
                    return
                if parsed.path == "/api/sync/ping":
                    state = parent.db.get_sync_state()
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "device_id": state.get("device_id", ""),
                            "device_name": state.get("device_name", ""),
                            "server_time_utc": _now_utc_iso(),
                        },
                    )
                    return

                if parsed.path == "/api/sync/pull":
                    qs = urlparse.parse_qs(parsed.query)
                    inspector = (qs.get("inspector") or [None])[0]
                    pkg = build_field_package(parent.db, inspector_username=inspector)
                    peer = (self.headers.get("X-Device-Id") or "APK").strip()
                    parent.db.record_sync_log(
                        channel="LOCAL_WIFI",
                        direction="PUSH",
                        status="SUCCESS",
                        peer_device_id=peer,
                        records_pushed=len(pkg["scheduled_visits"]) + len(pkg["checklist_items"]),
                        details="Enviou pacote enxuto de campo para o APK.",
                    )
                    self._send_json(200, {"ok": True, "package": pkg})
                    return

                self._send_json(404, {"ok": False, "error": "Rota nao encontrada."})

            def do_POST(self) -> None:
                if not self._authorized():
                    return
                parsed = urlparse.urlparse(self.path)
                peer = (self.headers.get("X-Device-Id") or "APK").strip()
                try:
                    length = int(self.headers.get("Content-Length") or "0")
                except ValueError:
                    self._send_json(400, {"ok": False, "error": "Content-Length invalido."})
                    return

                if parsed.path == "/api/sync/push":
                    if length <= 0 or length > MAX_MEDIA_BYTES:
                        self._send_json(400, {"ok": False, "error": "Tamanho de payload invalido."})
                        return
                    try:
                        payload = json.loads(self.rfile.read(length).decode("utf-8"))
                    except Exception:
                        self._send_json(400, {"ok": False, "error": "JSON invalido."})
                        return
                    result = apply_incoming_payload(parent.db, payload, channel="LOCAL_WIFI", peer_device_id=peer)
                    self._send_json(200, {"ok": True, **result})
                    return

                if parsed.path == "/api/sync/upload-media":
                    if length <= 0 or length > MAX_MEDIA_BYTES:
                        self._send_json(400, {"ok": False, "error": "Arquivo vazio ou acima de 10 MB."})
                        return
                    file_type = (self.headers.get("X-File-Type") or "photo").strip().lower()
                    sync_uuid = (self.headers.get("X-Sync-Uuid") or "").strip()
                    expected_hash = (self.headers.get("X-Expected-Sha256") or "").strip().lower()
                    raw_name = self.headers.get("X-Filename") or f"{sync_uuid or 'media'}.jpg"
                    if not sync_uuid:
                        self._send_json(400, {"ok": False, "error": "Cabecalho X-Sync-Uuid obrigatorio."})
                        return

                    target_dir = SIGNATURES_DIR if file_type in ("signature", "inspector_sig", "client_sig") else PHOTOS_DIR
                    os.makedirs(target_dir, exist_ok=True)
                    safe_name = f"{sync_uuid[:8]}_{_sanitize_filename(raw_name)}"
                    dest_path = os.path.join(target_dir, safe_name)

                    data = self.rfile.read(length)
                    with open(dest_path, "wb") as f:
                        f.write(data)

                    actual_hash = compute_file_sha256(dest_path)
                    if expected_hash and not hmac.compare_digest(actual_hash, expected_hash):
                        try:
                            os.remove(dest_path)
                        except OSError:
                            pass
                        self._send_json(
                            400,
                            {
                                "ok": False,
                                "verified": False,
                                "error": "Hash SHA-256 divergente; arquivo corrompido descartado.",
                            },
                        )
                        return

                    # Atualiza caminho local e hash no SQLite
                    with parent.db._connect() as conn:
                        if file_type == "photo":
                            conn.execute(
                                "UPDATE inspection_photos SET file_path = ?, file_hash = ?, file_size = ?, sync_status = 'SYNCED', synced_at = ? WHERE sync_uuid = ?",
                                (dest_path, actual_hash, len(data), _now_utc_iso(), sync_uuid),
                            )
                        elif file_type == "inspector_sig":
                            conn.execute(
                                "UPDATE inspections SET inspector_sig_path = ?, inspector_sig_hash = ?, updated_at = ? WHERE sync_uuid = ?",
                                (dest_path, actual_hash, _now_utc_iso(), sync_uuid),
                            )
                        elif file_type == "client_sig":
                            conn.execute(
                                "UPDATE inspections SET client_sig_path = ?, client_sig_hash = ?, updated_at = ? WHERE sync_uuid = ?",
                                (dest_path, actual_hash, _now_utc_iso(), sync_uuid),
                            )

                    parent.db.record_sync_log(
                        channel="LOCAL_WIFI",
                        direction="PULL",
                        status="SUCCESS",
                        peer_device_id=peer,
                        files_transferred=1,
                        details=f"Midia ({file_type}) validada via SHA-256: {safe_name}",
                    )
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "verified": True,
                            "sha256": actual_hash,
                            "bytes": len(data),
                            "safe_to_delete_local": True,
                        },
                    )
                    return

                self._send_json(404, {"ok": False, "error": "Rota nao encontrada."})

        self._server = ThreadingHTTPServer((self.host, self.requested_port), Handler)
        self.bound_port = int(self._server.server_address[1])
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self.pairing_payload()

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
        self._thread = None


# ==================== CANAL C: CONECTOR SUPABASE (OPCAO C) ====================
class SupabaseCloudSyncClient:
    """Conector REST leve para Supabase (Auth + PostgREST + Storage Privado).

    Seguranca:
    - Usa apenas URL publica + chave anon + login real de usuario (JWT com RLS).
    - Nunca utiliza nem armazena chave service_role.
    """

    def __init__(self, db: Database, cloud_url: str, anon_key: str):
        self.db = db
        self.cloud_url = cloud_url.strip().rstrip("/")
        self.anon_key = anon_key.strip()
        self.access_token: str = ""
        self.user_id: str = ""
        self.tenant_id: str = ""
        self.profile_sync_uuid: str = ""

    def _request_json(
        self,
        method: str,
        path: str,
        body: Any = None,
        extra_headers: Optional[Dict[str, str]] = None,
        timeout: int = 20,
    ) -> Tuple[int, Any]:
        url = f"{self.cloud_url}{path}"
        headers = {
            "apikey": self.anon_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        if extra_headers:
            headers.update(extra_headers)

        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        req = urlrequest.Request(url, data=data, headers=headers, method=method)
        try:
            with urlrequest.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, (json.loads(raw) if raw.strip() else {})
        except urlerror.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Erro HTTP {e.code} no Supabase ({path}): {err_body[:240]}") from e
        except urlerror.URLError as e:
            raise RuntimeError(f"Sem conexao com o Supabase: {e.reason}") from e

    def sign_in(self, email: str, password: str) -> Dict[str, Any]:
        _, data = self._request_json(
            "POST",
            "/auth/v1/token?grant_type=password",
            body={"email": email.strip(), "password": password},
        )
        token = data.get("access_token")
        if not token:
            raise RuntimeError("Autenticacao Supabase nao retornou token de sessao.")
        self.access_token = token
        self.user_id = (data.get("user") or {}).get("id") or ""

        # Descobre automaticamente o tenant_id do usuario autenticado (Multi-Tenant)
        _, profs = self._request_json("GET", "/rest/v1/profiles?select=tenant_id,sync_uuid,role,active&limit=1")
        if not isinstance(profs, list) or not profs or not profs[0].get("tenant_id"):
            raise RuntimeError(
                "Usuario autenticado sem perfil/tenant ativo em public.profiles (ou consultoria suspensa)."
            )
        self.tenant_id = profs[0]["tenant_id"]
        self.profile_sync_uuid = profs[0].get("sync_uuid") or ""
        return data

    def _upsert_table(self, table: str, rows: List[Dict[str, Any]]) -> int:
        if not rows:
            return 0
        self._request_json(
            "POST",
            f"/rest/v1/{table}?on_conflict=sync_uuid",
            body=rows,
            extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
        )
        return len(rows)

    def _upload_storage_file(self, storage_path: str, local_path: str) -> bool:
        if not local_path or not os.path.isfile(local_path):
            return False
        ext = os.path.splitext(local_path)[1].lower()
        ctype = "image/png" if ext == ".png" else "image/jpeg"
        with open(local_path, "rb") as f:
            raw = f.read()
        url = f"{self.cloud_url}/storage/v1/object/gro-evidencias/{urlparse.quote(storage_path, safe='/')}"
        headers = {
            "apikey": self.anon_key,
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": ctype,
            "x-upsert": "true",
        }
        req = urlrequest.Request(url, data=raw, headers=headers, method="POST")
        with urlrequest.urlopen(req, timeout=30) as resp:
            return 200 <= resp.status < 300

    def _download_storage_file(self, storage_path: str, dest_path: str, expected_hash: str = "") -> bool:
        if not storage_path:
            return False
        if os.path.isfile(dest_path) and os.path.getsize(dest_path) > 0:
            return False
        url = f"{self.cloud_url}/storage/v1/object/gro-evidencias/{urlparse.quote(storage_path, safe='/')}"
        headers = {
            "apikey": self.anon_key,
            "Authorization": f"Bearer {self.access_token}",
        }
        req = urlrequest.Request(url, headers=headers, method="GET")
        try:
            with urlrequest.urlopen(req, timeout=30) as resp:
                data = resp.read()
            os.makedirs(os.path.dirname(dest_path), exist_ok=True)
            with open(dest_path, "wb") as f:
                f.write(data)
            if expected_hash:
                actual = compute_file_sha256(dest_path)
                if not hmac.compare_digest(actual, expected_hash.lower()):
                    os.remove(dest_path)
                    return False
            return True
        except Exception:
            return False

    def sync_now(self) -> Dict[str, Any]:
        """Executa sincronizacao bidirecional Multi-Tenant (PUSH completo + PULL + download de midias)."""
        if not self.access_token or not self.tenant_id:
            raise RuntimeError("Faca login no Supabase antes de sincronizar.")

        state = self.db.get_sync_state()
        since = state.get("last_cloud_sync_at") or ""
        pushed = 0
        files_up = 0
        files_down = 0
        tid = self.tenant_id

        # 1. PUSH: enviar registros pendentes do PC para o Supabase (sempre com tenant_id)
        with self.db._connect() as conn:
            blocks = [
                {
                    "sync_uuid": r["sync_uuid"],
                    "tenant_id": tid,
                    "code": r["code"],
                    "title": r["title"],
                    "description": r["description"],
                    "sort_order": r["sort_order"],
                    "active": bool(r["active"]),
                    "origin_device_id": r["origin_device_id"],
                    "updated_at": r["updated_at"],
                }
                for r in conn.execute("SELECT * FROM checklist_blocks WHERE sync_status != 'SYNCED'").fetchall()
            ]
            items = [
                {
                    "sync_uuid": r["sync_uuid"],
                    "tenant_id": tid,
                    "block_sync_uuid": r["block_sync_uuid"],
                    "item_code": r["item_code"],
                    "question": r["question"],
                    "sort_order": r["sort_order"],
                    "active": bool(r["active"]),
                    "origin_device_id": r["origin_device_id"],
                    "updated_at": r["updated_at"],
                }
                for r in conn.execute(
                    """
                    SELECT ci.*, cb.sync_uuid AS block_sync_uuid
                    FROM checklist_items ci
                    JOIN checklist_blocks cb ON cb.id = ci.block_id
                    WHERE ci.sync_status != 'SYNCED'
                    """
                ).fetchall()
            ]
            clients = [
                {
                    "sync_uuid": r["sync_uuid"],
                    "tenant_id": tid,
                    "name": r["name"],
                    "cnpj": r["cnpj"],
                    "address": r["address"],
                    "contact_name": r["contact_name"],
                    "contact_info": r["contact_info"],
                    "active": bool(r["active"]),
                    "origin_device_id": r["origin_device_id"],
                    "updated_at": r["updated_at"],
                }
                for r in conn.execute("SELECT * FROM clients WHERE sync_status != 'SYNCED'").fetchall()
            ]
            visits = [
                {
                    "sync_uuid": r["sync_uuid"],
                    "tenant_id": tid,
                    "client_sync_uuid": r["client_sync_uuid"],
                    "client_name": r["client_name"],
                    "client_cnpj": r["client_cnpj"],
                    "contact_name": r["contact_name"],
                    "contact_info": r["contact_info"],
                    "visit_date": r["visit_date"],
                    "visit_type": r["visit_type"],
                    "inspector_sync_uuid": r["inspector_sync_uuid"],
                    "inspector_username": r["inspector_username"] or "",
                    "status": r["status"],
                    "notes": r["notes"],
                    "origin_device_id": r["origin_device_id"],
                    "updated_at": r["updated_at"],
                }
                for r in conn.execute(
                    """
                    SELECT sv.*, c.sync_uuid AS client_sync_uuid,
                           u.sync_uuid AS inspector_sync_uuid, u.username AS inspector_username
                    FROM scheduled_visits sv
                    LEFT JOIN clients c ON c.id = sv.client_id
                    LEFT JOIN users u ON u.id = sv.inspector_id
                    WHERE sv.sync_status != 'SYNCED'
                    """
                ).fetchall()
            ]
            insps_pending = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT i.*, sv.sync_uuid AS visit_sync_uuid,
                           rv.sync_uuid AS return_visit_sync_uuid,
                           u.sync_uuid AS inspector_sync_uuid, u.username AS inspector_username
                    FROM inspections i
                    LEFT JOIN scheduled_visits sv ON sv.id = i.visit_id
                    LEFT JOIN scheduled_visits rv ON rv.id = i.return_visit_id
                    LEFT JOIN users u ON u.id = i.inspector_id
                    WHERE i.sync_status != 'SYNCED'
                    """
                ).fetchall()
            ]
            answers_pending = [
                {
                    "sync_uuid": r["sync_uuid"],
                    "tenant_id": tid,
                    "inspection_sync_uuid": r["inspection_sync_uuid"],
                    "item_sync_uuid": r["item_sync_uuid"],
                    "status": r["status"],
                    "observation": r["observation"],
                    "action_description": r["action_description"],
                    "action_responsible": r["action_responsible"],
                    "action_deadline": r["action_deadline"],
                    "action_status": r["action_status"],
                    "action_completed_at": r["action_completed_at"],
                    "answered_at": r["answered_at"],
                    "origin_device_id": r["origin_device_id"],
                    "updated_at": r["updated_at"],
                }
                for r in conn.execute(
                    """
                    SELECT ia.*, i.sync_uuid AS inspection_sync_uuid, ci.sync_uuid AS item_sync_uuid
                    FROM inspection_answers ia
                    JOIN inspections i ON i.id = ia.inspection_id
                    JOIN checklist_items ci ON ci.id = ia.item_id
                    WHERE ia.sync_status != 'SYNCED'
                    """
                ).fetchall()
            ]
            photos_pending = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT p.*, i.sync_uuid AS inspection_sync_uuid, ci.sync_uuid AS item_sync_uuid
                    FROM inspection_photos p
                    JOIN inspections i ON i.id = p.inspection_id
                    JOIN checklist_items ci ON ci.id = p.item_id
                    WHERE p.sync_status != 'SYNCED'
                    """
                ).fetchall()
            ]

        for tbl, rows in [
            ("checklist_blocks", blocks),
            ("checklist_items", items),
            ("clients", clients),
            ("scheduled_visits", visits),
        ]:
            if rows:
                pushed += self._upsert_table(tbl, rows)
                self.db.mark_records_synced(tbl, [r["sync_uuid"] for r in rows])

        if insps_pending:
            insp_rows = []
            for ins in insps_pending:
                insp_sig_storage = ""
                if ins.get("inspector_sig_path") and os.path.isfile(ins["inspector_sig_path"]):
                    insp_sig_storage = f"{tid}/assinaturas/{ins['sync_uuid']}_tecnico.png"
                    if self._upload_storage_file(insp_sig_storage, ins["inspector_sig_path"]):
                        files_up += 1
                cli_sig_storage = ""
                if ins.get("client_sig_path") and os.path.isfile(ins["client_sig_path"]):
                    cli_sig_storage = f"{tid}/assinaturas/{ins['sync_uuid']}_cliente.png"
                    if self._upload_storage_file(cli_sig_storage, ins["client_sig_path"]):
                        files_up += 1

                insp_rows.append(
                    {
                        "sync_uuid": ins["sync_uuid"],
                        "tenant_id": tid,
                        "visit_sync_uuid": ins["visit_sync_uuid"],
                        "client_name": ins["client_name"],
                        "client_cnpj": ins["client_cnpj"],
                        "unit_sector": ins["unit_sector"],
                        "companion_name": ins["companion_name"],
                        "visit_date": ins["visit_date"],
                        "date_locked": bool(ins["date_locked"]),
                        "scope_notes": ins["scope_notes"],
                        "inspector_sync_uuid": ins["inspector_sync_uuid"] or self.profile_sync_uuid or None,
                        "inspector_username": ins["inspector_username"] or "",
                        "status": ins["status"],
                        "inspector_sig_storage_path": insp_sig_storage,
                        "inspector_sig_hash": ins.get("inspector_sig_hash") or "",
                        "inspector_sig_name": ins.get("inspector_sig_name") or "",
                        "inspector_sig_role": ins.get("inspector_sig_role") or "",
                        "inspector_sig_doc": ins.get("inspector_sig_doc") or "",
                        "inspector_signed_at": ins.get("inspector_signed_at") or "",
                        "client_sig_storage_path": cli_sig_storage,
                        "client_sig_hash": ins.get("client_sig_hash") or "",
                        "client_sig_name": ins.get("client_sig_name") or "",
                        "client_sig_role": ins.get("client_sig_role") or "",
                        "client_sig_doc": ins.get("client_sig_doc") or "",
                        "client_signed_at": ins.get("client_signed_at") or "",
                        "return_visit_date": ins.get("return_visit_date") or "",
                        "return_visit_sync_uuid": ins.get("return_visit_sync_uuid"),
                        "origin_device_id": ins["origin_device_id"],
                        "updated_at": ins["updated_at"],
                    }
                )
            pushed += self._upsert_table("inspections", insp_rows)
            self.db.mark_records_synced("inspections", [r["sync_uuid"] for r in insp_rows])

        if answers_pending:
            pushed += self._upsert_table("inspection_answers", answers_pending)
            self.db.mark_records_synced("inspection_answers", [r["sync_uuid"] for r in answers_pending])

        if photos_pending:
            photo_rows = []
            for p in photos_pending:
                storage_path = p["remote_url"] or f"{tid}/fotos/{p['inspection_sync_uuid']}/{p['sync_uuid']}.jpg"
                if not storage_path.startswith(f"{tid}/"):
                    storage_path = f"{tid}/fotos/{p['inspection_sync_uuid']}/{p['sync_uuid']}.jpg"
                if self._upload_storage_file(storage_path, p["file_path"]):
                    files_up += 1
                photo_rows.append(
                    {
                        "sync_uuid": p["sync_uuid"],
                        "tenant_id": tid,
                        "inspection_sync_uuid": p["inspection_sync_uuid"],
                        "item_sync_uuid": p["item_sync_uuid"],
                        "storage_path": storage_path,
                        "file_hash": p["file_hash"],
                        "file_size": p["file_size"],
                        "caption": p["caption"],
                        "sector": p["sector"],
                        "captured_at": p["captured_at"],
                        "origin_device_id": p["origin_device_id"],
                        "updated_at": p["updated_at"],
                    }
                )
            pushed += self._upsert_table("inspection_photos", photo_rows)
            self.db.mark_records_synced("inspection_photos", [r["sync_uuid"] for r in photo_rows])

        # 2. PULL: baixar atualizacoes vindas de outros PCs/APKs do mesmo tenant (RLS ja isola por tenant_id)
        q_filter = f"&updated_at=gte.{urlparse.quote(since)}" if since else ""
        _, inc_visits = self._request_json("GET", f"/rest/v1/scheduled_visits?select=*{q_filter}")
        _, inc_insps = self._request_json("GET", f"/rest/v1/inspections?select=*{q_filter}")
        _, inc_answers = self._request_json("GET", f"/rest/v1/inspection_answers?select=*{q_filter}")
        _, inc_photos = self._request_json("GET", f"/rest/v1/inspection_photos?select=*{q_filter}")

        inc_insps_list = inc_insps if isinstance(inc_insps, list) else []
        inc_photos_list = inc_photos if isinstance(inc_photos, list) else []

        merge_res = apply_incoming_payload(
            self.db,
            {
                "scheduled_visits": inc_visits if isinstance(inc_visits, list) else [],
                "inspections": inc_insps_list,
                "inspection_answers": inc_answers if isinstance(inc_answers, list) else [],
                "inspection_photos": inc_photos_list,
            },
            channel="CLOUD",
            peer_device_id="SUPABASE",
        )

        # 3. Download automatico de fotos e assinaturas que faltam neste PC (para gerar PDF completo)
        with self.db._connect() as conn:
            for ph in inc_photos_list:
                spath = (ph.get("storage_path") or "").strip()
                suuid = (ph.get("sync_uuid") or "").strip()
                if not spath or not suuid:
                    continue
                local_dest = os.path.join(PHOTOS_DIR, f"{suuid[:12]}_cloud.jpg")
                if self._download_storage_file(spath, local_dest, expected_hash=ph.get("file_hash") or ""):
                    conn.execute("UPDATE inspection_photos SET file_path = ? WHERE sync_uuid = ?", (local_dest, suuid))
                    files_down += 1

            for ins in inc_insps_list:
                suuid = (ins.get("sync_uuid") or "").strip()
                if not suuid:
                    continue
                i_spath = (ins.get("inspector_sig_storage_path") or "").strip()
                if i_spath:
                    dest_i = os.path.join(SIGNATURES_DIR, f"{suuid[:12]}_tecnico_cloud.png")
                    if self._download_storage_file(i_spath, dest_i, expected_hash=ins.get("inspector_sig_hash") or ""):
                        conn.execute("UPDATE inspections SET inspector_sig_path = ? WHERE sync_uuid = ?", (dest_i, suuid))
                        files_down += 1
                c_spath = (ins.get("client_sig_storage_path") or "").strip()
                if c_spath:
                    dest_c = os.path.join(SIGNATURES_DIR, f"{suuid[:12]}_cliente_cloud.png")
                    if self._download_storage_file(c_spath, dest_c, expected_hash=ins.get("client_sig_hash") or ""):
                        conn.execute("UPDATE inspections SET client_sig_path = ? WHERE sync_uuid = ?", (dest_c, suuid))
                        files_down += 1

        total_files = files_up + files_down
        self.db.record_sync_log(
            channel="CLOUD",
            direction="BIDIRECTIONAL",
            status="SUCCESS",
            peer_device_id="SUPABASE",
            records_pushed=pushed,
            records_pulled=merge_res["applied"],
            files_transferred=total_files,
            details=f"Nuvem Multi-Tenant sincronizada: {pushed} enviados, {merge_res['applied']} recebidos, {files_up} subidos, {files_down} baixados.",
        )
        return {
            "pushed": pushed,
            "pulled": merge_res["applied"],
            "files_transferred": total_files,
        }

    def create_cloud_user(
        self,
        email: str,
        password: str,
        username: str,
        full_name: str,
        role: str,
        registry: str = "",
    ) -> Dict[str, Any]:
        """Chama a Edge Function admin-create-user usando o JWT do ADM autenticado."""
        if not self.access_token:
            raise RuntimeError("Conecte sua conta ADM no Supabase (aba Sincronização) antes de criar usuários na nuvem.")
        status, data = self._request_json(
            "POST",
            "/functions/v1/admin-create-user",
            body={
                "email": email.strip().lower(),
                "password": password,
                "username": username.strip().lower(),
                "full_name": full_name.strip(),
                "role": role.strip().upper(),
                "registry": registry.strip(),
            },
        )
        if not isinstance(data, dict) or not data.get("ok"):
            err_msg = (data.get("error") if isinstance(data, dict) else str(data)) or f"HTTP {status}"
            raise RuntimeError(err_msg)
        return data


class CloudAutoSyncManager:
    """Gerencia a sessao Supabase e o Auto-Sync em segundo plano no Desktop (padrao: 60s)."""

    def __init__(self, db: Database, interval_seconds: int = 60):
        self.db = db
        self.interval_seconds = max(15, int(interval_seconds))
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._client: Optional[SupabaseCloudSyncClient] = None
        self.cloud_url: str = ""
        self.anon_key: str = ""
        self.email: str = ""
        self._password: str = ""
        self.auto_enabled: bool = False
        self.last_sync_at: str = ""
        self.last_summary: str = ""
        self.last_error: str = ""

    @property
    def is_running(self) -> bool:
        return self.auto_enabled and self._thread is not None and self._thread.is_alive()

    @property
    def is_authenticated(self) -> bool:
        return self._client is not None and bool(self._client.access_token)

    def create_cloud_user(
        self,
        email: str,
        password: str,
        username: str,
        full_name: str,
        role: str,
        registry: str = "",
    ) -> Dict[str, Any]:
        with self._lock:
            if self._client is None or not self._client.access_token:
                raise RuntimeError(
                    "Conecte sua conta ADM na aba 'Sincronização' (Supabase) antes de cadastrar usuários na nuvem."
                )
            try:
                return self._client.create_cloud_user(email, password, username, full_name, role, registry=registry)
            except Exception as exc:
                if "401" in str(exc) and self.email and self._password:
                    self._client.sign_in(self.email, self._password)
                    return self._client.create_cloud_user(email, password, username, full_name, role, registry=registry)
                raise

    def connect_and_sync(
        self,
        cloud_url: str,
        anon_key: str,
        email: str,
        password: str,
        enable_auto: bool = True,
    ) -> Dict[str, Any]:
        with self._lock:
            client = SupabaseCloudSyncClient(self.db, cloud_url, anon_key)
            client.sign_in(email, password)
            res = client.sync_now()
            self._client = client
            self.cloud_url = cloud_url.strip()
            self.anon_key = anon_key.strip()
            self.email = email.strip()
            self._password = password if enable_auto else ""
            self.auto_enabled = bool(enable_auto)
            self.last_sync_at = datetime.now().strftime("%H:%M:%S")
            self.last_summary = (
                f"Enviados: {res['pushed']} | Recebidos: {res['pulled']} | Arquivos: {res['files_transferred']}"
            )
            self.last_error = ""

        if enable_auto:
            self._ensure_loop()
        else:
            self.pause_auto()
        return res

    def _ensure_loop(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()

        def _loop() -> None:
            while not self._stop_event.wait(self.interval_seconds):
                if not self.auto_enabled or self._client is None:
                    continue
                with self._lock:
                    if not self.auto_enabled or self._client is None:
                        continue
                    try:
                        res = self._client.sync_now()
                        self.last_sync_at = datetime.now().strftime("%H:%M:%S")
                        self.last_summary = (
                            f"Enviados: {res['pushed']} | Recebidos: {res['pulled']} | Arquivos: {res['files_transferred']}"
                        )
                        self.last_error = ""
                    except Exception as exc:
                        # Tenta reautenticar uma vez se o token JWT tiver expirado (HTTP 401)
                        if "401" in str(exc) and self.email and self._password:
                            try:
                                self._client.sign_in(self.email, self._password)
                                res = self._client.sync_now()
                                self.last_sync_at = datetime.now().strftime("%H:%M:%S")
                                self.last_summary = (
                                    f"Enviados: {res['pushed']} | Recebidos: {res['pulled']} | Arquivos: {res['files_transferred']}"
                                )
                                self.last_error = ""
                                continue
                            except Exception as exc2:
                                self.last_error = str(exc2)
                        else:
                            self.last_error = str(exc)

        self._thread = threading.Thread(target=_loop, name="gro-cloud-autosync", daemon=True)
        self._thread.start()

    def pause_auto(self) -> None:
        self.auto_enabled = False
        self._stop_event.set()
        self._password = ""

    def stop(self) -> None:
        self.pause_auto()
        self._client = None
