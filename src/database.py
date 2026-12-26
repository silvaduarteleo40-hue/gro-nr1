from contextlib import contextmanager
import json
import os
import platform
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterator, List, Optional

from src.config import DB_PATH, LGPD_TERMS_VERSION
from src.security import compute_file_sha256, hash_password, verify_password
from src.seed_nr1 import AUXILIARY_NR_TEMPLATES, DEFAULT_NR1_BLOCKS

SYNCABLE_TABLES = (
    "users",
    "checklist_blocks",
    "checklist_items",
    "clients",
    "scheduled_visits",
    "inspections",
    "inspection_answers",
    "inspection_photos",
)


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _now_utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _new_uuid() -> str:
    return str(uuid.uuid4())


class Database:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_schema()
        self._run_migrations()
        self._seed_defaults()
        self._backfill_sync_metadata()

    def _ensure_sync_state(self, conn: sqlite3.Connection) -> str:
        row = conn.execute("SELECT device_id FROM sync_state WHERE id = 1").fetchone()
        if row and row["device_id"]:
            return row["device_id"]
        dev_id = _new_uuid()
        dev_name = f"PC-{platform.node() or 'ESCRITORIO'}"
        conn.execute(
            """
            INSERT OR REPLACE INTO sync_state (
                id, device_id, device_name, cloud_provider, cloud_url,
                last_cloud_sync_at, last_local_sync_at, updated_at
            ) VALUES (1, ?, ?, 'supabase', '', '', '', ?)
            """,
            (dev_id, dev_name, _now_utc_iso()),
        )
        return dev_id

    def _run_migrations(self) -> None:
        """Garante compatibilidade com bancos já criados sem perder dados."""
        with self._connect() as conn:
            user_cols = [r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
            if "recovery_hash" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN recovery_hash TEXT DEFAULT ''")
            if "email" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN email TEXT DEFAULT ''")

            visit_cols = [r["name"] for r in conn.execute("PRAGMA table_info(scheduled_visits)").fetchall()]
            if "client_id" not in visit_cols:
                conn.execute("ALTER TABLE scheduled_visits ADD COLUMN client_id INTEGER")
            if "visit_type" not in visit_cols:
                conn.execute("ALTER TABLE scheduled_visits ADD COLUMN visit_type TEXT NOT NULL DEFAULT 'PROGRAMADA'")

            cfg_cols = [r["name"] for r in conn.execute("PRAGMA table_info(company_config)").fetchall()]
            if "max_return_days" not in cfg_cols:
                conn.execute("ALTER TABLE company_config ADD COLUMN max_return_days INTEGER NOT NULL DEFAULT 30")
            if "plan_tier" not in cfg_cols:
                conn.execute("ALTER TABLE company_config ADD COLUMN plan_tier TEXT NOT NULL DEFAULT 'AVALIACAO'")
            if "license_key" not in cfg_cols:
                conn.execute("ALTER TABLE company_config ADD COLUMN license_key TEXT DEFAULT ''")

            insp_cols_ret = [r["name"] for r in conn.execute("PRAGMA table_info(inspections)").fetchall()]
            if "return_visit_date" not in insp_cols_ret:
                conn.execute("ALTER TABLE inspections ADD COLUMN return_visit_date TEXT DEFAULT ''")
            if "return_visit_id" not in insp_cols_ret:
                conn.execute("ALTER TABLE inspections ADD COLUMN return_visit_id INTEGER")

            blk_cols = [r["name"] for r in conn.execute("PRAGMA table_info(checklist_blocks)").fetchall()]
            if "is_default" not in blk_cols:
                conn.execute("ALTER TABLE checklist_blocks ADD COLUMN is_default INTEGER NOT NULL DEFAULT 1")

            # Colunas de sincronização híbrida (Nuvem Supabase + Wi-Fi Local) em todas as tabelas sincronizáveis
            for tbl in SYNCABLE_TABLES:
                cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({tbl})").fetchall()}
                if "sync_uuid" not in cols:
                    conn.execute(f"ALTER TABLE {tbl} ADD COLUMN sync_uuid TEXT DEFAULT ''")
                if "updated_at" not in cols:
                    conn.execute(f"ALTER TABLE {tbl} ADD COLUMN updated_at TEXT DEFAULT ''")
                if "sync_status" not in cols:
                    conn.execute(f"ALTER TABLE {tbl} ADD COLUMN sync_status TEXT NOT NULL DEFAULT 'PENDING'")
                if "synced_at" not in cols:
                    conn.execute(f"ALTER TABLE {tbl} ADD COLUMN synced_at TEXT DEFAULT ''")
                if "origin_device_id" not in cols:
                    conn.execute(f"ALTER TABLE {tbl} ADD COLUMN origin_device_id TEXT DEFAULT ''")

            # Integridade de mídia (fotos e assinaturas) para limpeza segura no APK
            photo_cols = {r["name"] for r in conn.execute("PRAGMA table_info(inspection_photos)").fetchall()}
            if "file_hash" not in photo_cols:
                conn.execute("ALTER TABLE inspection_photos ADD COLUMN file_hash TEXT DEFAULT ''")
            if "file_size" not in photo_cols:
                conn.execute("ALTER TABLE inspection_photos ADD COLUMN file_size INTEGER NOT NULL DEFAULT 0")
            if "remote_url" not in photo_cols:
                conn.execute("ALTER TABLE inspection_photos ADD COLUMN remote_url TEXT DEFAULT ''")

            insp_cols = {r["name"] for r in conn.execute("PRAGMA table_info(inspections)").fetchall()}
            if "inspector_sig_hash" not in insp_cols:
                conn.execute("ALTER TABLE inspections ADD COLUMN inspector_sig_hash TEXT DEFAULT ''")
            if "client_sig_hash" not in insp_cols:
                conn.execute("ALTER TABLE inspections ADD COLUMN client_sig_hash TEXT DEFAULT ''")

    def _backfill_sync_metadata(self) -> None:
        """Preenche sync_uuid/updated_at/device_id em registros antigos e garante índices únicos."""
        with self._connect() as conn:
            dev_id = self._ensure_sync_state(conn)
            now_utc = _now_utc_iso()
            for tbl in SYNCABLE_TABLES:
                rows = conn.execute(
                    f"SELECT id, sync_uuid, updated_at, origin_device_id FROM {tbl} "
                    f"WHERE sync_uuid IS NULL OR sync_uuid = '' OR updated_at IS NULL OR updated_at = '' OR origin_device_id = ''"
                ).fetchall()
                for r in rows:
                    s_uuid = r["sync_uuid"] or _new_uuid()
                    u_at = r["updated_at"] or now_utc
                    o_dev = r["origin_device_id"] or dev_id
                    conn.execute(
                        f"UPDATE {tbl} SET sync_uuid = ?, updated_at = ?, origin_device_id = ? WHERE id = ?",
                        (s_uuid, u_at, o_dev, r["id"]),
                    )
                conn.execute(
                    f"CREATE UNIQUE INDEX IF NOT EXISTS idx_{tbl}_sync_uuid ON {tbl}(sync_uuid)"
                )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS company_config (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    company_name TEXT NOT NULL,
                    cnpj TEXT NOT NULL,
                    address TEXT NOT NULL,
                    phone TEXT NOT NULL,
                    email TEXT DEFAULT '',
                    dpo_contact TEXT DEFAULT '',
                    tech_responsible TEXT NOT NULL,
                    tech_role TEXT NOT NULL,
                    tech_registry TEXT DEFAULT '',
                    logo_path TEXT DEFAULT '',
                    max_return_days INTEGER NOT NULL DEFAULT 30,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS lgpd_consents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    terms_version TEXT NOT NULL,
                    accepted_by_user TEXT DEFAULT '',
                    is_adult_confirmed INTEGER NOT NULL DEFAULT 1,
                    accepted_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    full_name TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('ADM', 'VISTORIADOR')),
                    registry TEXT DEFAULT '',
                    password_hash TEXT NOT NULL,
                    recovery_hash TEXT DEFAULT '',
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    last_login TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    username TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS checklist_blocks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    sort_order INTEGER NOT NULL,
                    is_default INTEGER NOT NULL DEFAULT 1,
                    active INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS inspection_extra_blocks (
                    inspection_id INTEGER NOT NULL,
                    block_id INTEGER NOT NULL,
                    PRIMARY KEY (inspection_id, block_id),
                    FOREIGN KEY (inspection_id) REFERENCES inspections(id) ON DELETE CASCADE,
                    FOREIGN KEY (block_id) REFERENCES checklist_blocks(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS checklist_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    block_id INTEGER NOT NULL,
                    item_code TEXT NOT NULL,
                    question TEXT NOT NULL,
                    sort_order INTEGER NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    FOREIGN KEY (block_id) REFERENCES checklist_blocks(id) ON DELETE CASCADE
                );

                -- Tabelas do Marco 2+ (Clientes, Visitas, Inspeções, Respostas e Fotos)
                CREATE TABLE IF NOT EXISTS clients (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    cnpj TEXT DEFAULT '',
                    address TEXT DEFAULT '',
                    contact_name TEXT NOT NULL,
                    contact_info TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS scheduled_visits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    client_id INTEGER,
                    client_name TEXT NOT NULL,
                    client_cnpj TEXT DEFAULT '',
                    contact_name TEXT NOT NULL,
                    contact_info TEXT NOT NULL,
                    visit_date TEXT NOT NULL,
                    visit_type TEXT NOT NULL DEFAULT 'PROGRAMADA'
                        CHECK (visit_type IN ('PROGRAMADA', 'EXTRAORDINARIA')),
                    inspector_id INTEGER,
                    status TEXT NOT NULL DEFAULT 'AGENDADA'
                        CHECK (status IN ('AGENDADA', 'EM_ANDAMENTO', 'CONCLUIDA', 'CANCELADA')),
                    notes TEXT DEFAULT '',
                    created_by INTEGER,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (client_id) REFERENCES clients(id),
                    FOREIGN KEY (inspector_id) REFERENCES users(id)
                );

                CREATE TABLE IF NOT EXISTS inspections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    visit_id INTEGER,
                    client_name TEXT NOT NULL,
                    client_cnpj TEXT DEFAULT '',
                    unit_sector TEXT DEFAULT '',
                    companion_name TEXT DEFAULT '',
                    visit_date TEXT NOT NULL,
                    date_locked INTEGER NOT NULL DEFAULT 0,
                    scope_notes TEXT DEFAULT '',
                    inspector_id INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'EM_ANDAMENTO'
                        CHECK (status IN ('EM_ANDAMENTO', 'FINALIZADA')),
                    inspector_sig_path TEXT DEFAULT '',
                    inspector_sig_name TEXT DEFAULT '',
                    inspector_sig_role TEXT DEFAULT '',
                    inspector_sig_doc TEXT DEFAULT '',
                    inspector_signed_at TEXT DEFAULT '',
                    client_sig_path TEXT DEFAULT '',
                    client_sig_name TEXT DEFAULT '',
                    client_sig_role TEXT DEFAULT '',
                    client_sig_doc TEXT DEFAULT '',
                    client_signed_at TEXT DEFAULT '',
                    pdf_path TEXT DEFAULT '',
                    return_visit_date TEXT DEFAULT '',
                    return_visit_id INTEGER,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (visit_id) REFERENCES scheduled_visits(id),
                    FOREIGN KEY (inspector_id) REFERENCES users(id)
                );

                CREATE TABLE IF NOT EXISTS inspection_answers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    inspection_id INTEGER NOT NULL,
                    item_id INTEGER NOT NULL,
                    status TEXT DEFAULT ''
                        CHECK (status IN ('', 'CONFORME', 'NAO_CONFORME', 'PARCIAL', 'NA')),
                    observation TEXT DEFAULT '',
                    action_description TEXT DEFAULT '',
                    action_responsible TEXT DEFAULT '',
                    action_deadline TEXT DEFAULT '',
                    action_status TEXT DEFAULT 'PENDENTE'
                        CHECK (action_status IN ('PENDENTE', 'EM_ANDAMENTO', 'FINALIZADA')),
                    action_completed_at TEXT DEFAULT '',
                    answered_at TEXT DEFAULT '',
                    UNIQUE(inspection_id, item_id),
                    FOREIGN KEY (inspection_id) REFERENCES inspections(id) ON DELETE CASCADE,
                    FOREIGN KEY (item_id) REFERENCES checklist_items(id)
                );

                CREATE TABLE IF NOT EXISTS inspection_photos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    inspection_id INTEGER NOT NULL,
                    item_id INTEGER NOT NULL,
                    file_path TEXT NOT NULL,
                    caption TEXT DEFAULT '',
                    sector TEXT DEFAULT '',
                    captured_at TEXT NOT NULL,
                    FOREIGN KEY (inspection_id) REFERENCES inspections(id) ON DELETE CASCADE,
                    FOREIGN KEY (item_id) REFERENCES checklist_items(id)
                );

                -- Plano de Acao importado do sistema SGG por empresa cliente
                CREATE TABLE IF NOT EXISTS client_sgg_actions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    client_id INTEGER,
                    client_name TEXT NOT NULL,
                    action_code TEXT NOT NULL,
                    action_type TEXT NOT NULL DEFAULT 'Ação',
                    description TEXT NOT NULL,
                    immediate TEXT NOT NULL DEFAULT 'N',
                    schedule_text TEXT DEFAULT '',
                    priority TEXT DEFAULT 'Média',
                    responsible TEXT DEFAULT '',
                    active INTEGER NOT NULL DEFAULT 1,
                    imported_at TEXT NOT NULL,
                    FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS inspection_sgg_answers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    inspection_id INTEGER NOT NULL,
                    sgg_action_id INTEGER NOT NULL,
                    status TEXT DEFAULT ''
                        CHECK (status IN ('', 'CONFORME', 'NAO_CONFORME', 'PARCIAL', 'NA')),
                    observation TEXT DEFAULT '',
                    action_description TEXT DEFAULT '',
                    action_responsible TEXT DEFAULT '',
                    action_deadline TEXT DEFAULT '',
                    action_status TEXT DEFAULT 'PENDENTE'
                        CHECK (action_status IN ('PENDENTE', 'EM_ANDAMENTO', 'FINALIZADA')),
                    action_completed_at TEXT DEFAULT '',
                    answered_at TEXT DEFAULT '',
                    UNIQUE(inspection_id, sgg_action_id),
                    FOREIGN KEY (inspection_id) REFERENCES inspections(id) ON DELETE CASCADE,
                    FOREIGN KEY (sgg_action_id) REFERENCES client_sgg_actions(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS inspection_sgg_photos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    inspection_id INTEGER NOT NULL,
                    sgg_action_id INTEGER NOT NULL,
                    file_path TEXT NOT NULL,
                    caption TEXT DEFAULT '',
                    sector TEXT DEFAULT '',
                    captured_at TEXT NOT NULL,
                    file_hash TEXT DEFAULT '',
                    file_size INTEGER DEFAULT 0,
                    FOREIGN KEY (inspection_id) REFERENCES inspections(id) ON DELETE CASCADE,
                    FOREIGN KEY (sgg_action_id) REFERENCES client_sgg_actions(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS sync_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    device_id TEXT NOT NULL,
                    device_name TEXT DEFAULT '',
                    cloud_provider TEXT NOT NULL DEFAULT 'supabase',
                    cloud_url TEXT DEFAULT '',
                    last_cloud_sync_at TEXT DEFAULT '',
                    last_local_sync_at TEXT DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sync_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    channel TEXT NOT NULL CHECK (channel IN ('CLOUD', 'LOCAL_WIFI')),
                    direction TEXT NOT NULL CHECK (direction IN ('PUSH', 'PULL', 'BIDIRECTIONAL')),
                    peer_device_id TEXT DEFAULT '',
                    status TEXT NOT NULL CHECK (status IN ('SUCCESS', 'PARTIAL', 'ERROR')),
                    records_pushed INTEGER NOT NULL DEFAULT 0,
                    records_pulled INTEGER NOT NULL DEFAULT 0,
                    files_transferred INTEGER NOT NULL DEFAULT 0,
                    details TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );
                """
            )

    def _seed_defaults(self) -> None:
        with self._connect() as conn:
            row = conn.execute("SELECT id FROM company_config WHERE id = 1").fetchone()
            if not row:
                conn.execute(
                    """
                    INSERT INTO company_config (
                        id, company_name, cnpj, address, phone, email, dpo_contact,
                        tech_responsible, tech_role, tech_registry, logo_path, updated_at
                    ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "FGS ENGENHARIA DE SEGURANÇA E MEDICINA OCUPACIONAL",
                        "31.421.427/0001-97",
                        "RUA AMÉRICA, 144 CENTRO ARARAS-SP",
                        "(19) 3544-6122",
                        "",
                        "",
                        "ROGÉRIO GONÇALVES",
                        "Engenheiro de Segurança do Trabalho",
                        "",
                        "",
                        _now_iso(),
                    ),
                )

            blocks_count = conn.execute("SELECT COUNT(*) FROM checklist_blocks").fetchone()[0]
            if blocks_count == 0:
                for b_idx, block in enumerate(DEFAULT_NR1_BLOCKS, start=1):
                    cur = conn.execute(
                        "INSERT INTO checklist_blocks (code, title, description, sort_order, active) VALUES (?, ?, ?, ?, 1)",
                        (block["code"], block["title"], block["description"], b_idx),
                    )
                    block_id = cur.lastrowid
                    for i_idx, (item_code, question) in enumerate(block["items"], start=1):
                        conn.execute(
                            "INSERT INTO checklist_items (block_id, item_code, question, sort_order, active) VALUES (?, ?, ?, ?, 1)",
                            (block_id, item_code, question, i_idx),
                        )

    # ==================== LGPD ====================
    def has_accepted_current_terms(self) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id FROM lgpd_consents WHERE terms_version = ? LIMIT 1",
                (LGPD_TERMS_VERSION,),
            ).fetchone()
            return row is not None

    def record_lgpd_consent(self, username: str = "primeiro_acesso") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO lgpd_consents (terms_version, accepted_by_user, is_adult_confirmed, accepted_at) VALUES (?, ?, 1, ?)",
                (LGPD_TERMS_VERSION, username, _now_iso()),
            )

    def get_latest_lgpd_consent(self) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM lgpd_consents ORDER BY id DESC LIMIT 1").fetchone()
            return dict(row) if row else None

    # ==================== EMPRESA ====================
    def get_company_config(self) -> Dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM company_config WHERE id = 1").fetchone()
            return dict(row) if row else {}

    def update_license(self, license_key: str, plan_tier: str, actor: Optional[Dict[str, Any]] = None) -> None:
        clean_key = (license_key or "").strip().upper()
        clean_plan = (plan_tier or "AVALIACAO").strip().upper()
        with self._connect() as conn:
            conn.execute(
                "UPDATE company_config SET license_key = ?, plan_tier = ? WHERE id = 1",
                (clean_key, clean_plan),
            )
        if actor:
            self.log_action(
                actor["id"],
                actor["username"],
                "ATIVAR_LICENCA",
                f"Licença ativada para o plano {clean_plan} ({clean_key[:12]}...).",
            )

    def count_active_users(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM users WHERE active = 1").fetchone()
            return int(row["cnt"]) if row else 0

    def update_company_config(self, data: Dict[str, Any], actor: Optional[Dict[str, Any]] = None) -> None:
        try:
            max_days = max(1, int(str(data.get("max_return_days", "30")).strip() or "30"))
        except ValueError:
            max_days = 30
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE company_config
                SET company_name = ?, cnpj = ?, address = ?, phone = ?, email = ?,
                    dpo_contact = ?, tech_responsible = ?, tech_role = ?,
                    tech_registry = ?, logo_path = ?, max_return_days = ?, updated_at = ?
                WHERE id = 1
                """,
                (
                    str(data.get("company_name", "")).strip(),
                    str(data.get("cnpj", "")).strip(),
                    str(data.get("address", "")).strip(),
                    str(data.get("phone", "")).strip(),
                    str(data.get("email", "")).strip(),
                    str(data.get("dpo_contact", "")).strip(),
                    str(data.get("tech_responsible", "")).strip(),
                    str(data.get("tech_role", "")).strip(),
                    str(data.get("tech_registry", "")).strip(),
                    str(data.get("logo_path", "")).strip(),
                    max_days,
                    _now_iso(),
                ),
            )
        if actor:
            self.log_action(actor["id"], actor["username"], "CONFIG_EMPRESA", f"Atualizou dados/identidade visual da empresa (limite retorno: {max_days} dias).")

    # ==================== USUÁRIOS E AUDITORIA ====================
    def has_any_admin(self) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT id FROM users WHERE role = 'ADM' AND active = 1 LIMIT 1").fetchone()
            return row is not None

    def create_user(
        self,
        username: str,
        full_name: str,
        role: str,
        password: str,
        registry: str = "",
        recovery_phrase: str = "",
        email: str = "",
        sync_uuid: Optional[str] = None,
        actor: Optional[Dict[str, Any]] = None,
    ) -> int:
        uname = username.strip().lower()
        clean_email = email.strip().lower()
        pw_hash = hash_password(password)
        rec_norm = recovery_phrase.strip().lower()
        rec_hash = hash_password(rec_norm) if rec_norm else ""
        final_uuid = (sync_uuid or "").strip() or _new_uuid()
        sync_st = "SYNCED" if sync_uuid else "PENDING"
        with self._connect() as conn:
            dev_id = self._ensure_sync_state(conn)
            cur = conn.execute(
                """
                INSERT INTO users (
                    username, full_name, role, registry, email, password_hash, recovery_hash,
                    active, created_at, sync_uuid, updated_at, sync_status, origin_device_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?)
                """,
                (
                    uname,
                    full_name.strip(),
                    role,
                    registry.strip(),
                    clean_email,
                    pw_hash,
                    rec_hash,
                    _now_iso(),
                    final_uuid,
                    _now_utc_iso(),
                    sync_st,
                    dev_id,
                ),
            )
            new_id = cur.lastrowid
        actor_id = actor["id"] if actor else new_id
        actor_name = actor["username"] if actor else uname
        self.log_action(actor_id, actor_name, "CRIAR_USUARIO", f"Usuário '{uname}' ({role}) criado.")
        return new_id

    def authenticate_user(self, username: str, password: str) -> Optional[Dict[str, Any]]:
        uname = username.strip().lower()
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE username = ?", (uname,)).fetchone()
            if not row or not row["active"]:
                self.log_action(None, uname or "(vazio)", "LOGIN_FALHA", "Tentativa de login com usuário inexistente ou inativo.")
                return None
            if not verify_password(password, row["password_hash"]):
                self.log_action(row["id"], uname, "LOGIN_FALHA", "Senha incorreta.")
                return None
            conn.execute("UPDATE users SET last_login = ? WHERE id = ?", (_now_iso(), row["id"]))
            user = dict(row)
        self.log_action(user["id"], user["username"], "LOGIN_SUCESSO", f"Acesso realizado ({user['role']}).")
        return user

    def list_users(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, username, full_name, role, registry, email, active, created_at, last_login FROM users ORDER BY role, full_name"
            ).fetchall()
            return [dict(r) for r in rows]

    def set_user_active(self, user_id: int, active: bool, actor: Dict[str, Any]) -> None:
        with self._connect() as conn:
            row = conn.execute("SELECT username, role FROM users WHERE id = ?", (user_id,)).fetchone()
            if not row:
                return
            conn.execute(
                "UPDATE users SET active = ?, updated_at = ?, sync_status = 'PENDING' WHERE id = ?",
                (1 if active else 0, _now_utc_iso(), user_id),
            )
        status_txt = "ativado" if active else "desativado"
        self.log_action(actor["id"], actor["username"], "STATUS_USUARIO", f"Usuário '{row['username']}' {status_txt}.")

    def reset_user_password(self, user_id: int, new_password: str, actor: Dict[str, Any]) -> None:
        pw_hash = hash_password(new_password)
        with self._connect() as conn:
            row = conn.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
            if not row:
                return
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (pw_hash, user_id))
        self.log_action(actor["id"], actor["username"], "REDEFINIR_SENHA", f"Senha redefinida para '{row['username']}'.")

    def set_recovery_phrase(self, user_id: int, phrase: str, actor: Dict[str, Any]) -> None:
        rec_norm = phrase.strip().lower()
        rec_hash = hash_password(rec_norm) if rec_norm else ""
        with self._connect() as conn:
            row = conn.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
            if not row:
                return
            conn.execute("UPDATE users SET recovery_hash = ? WHERE id = ?", (rec_hash, user_id))
        self.log_action(actor["id"], actor["username"], "PALAVRA_RECUPERACAO", f"Palavra de recuperação atualizada para '{row['username']}'.")

    def recover_password_with_phrase(self, username: str, phrase: str, new_password: str) -> tuple[bool, str]:
        uname = username.strip().lower()
        rec_norm = phrase.strip().lower()
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE username = ?", (uname,)).fetchone()
            if not row or not row["active"]:
                self.log_action(None, uname or "(vazio)", "RECUPERACAO_FALHA", "Usuário inexistente ou inativo.")
                return False, "Usuário não encontrado ou desativado."
            if not row["recovery_hash"]:
                return False, "Este usuário ainda não possui Palavra de Recuperação cadastrada. Peça liberação ao ADM."
            if not verify_password(rec_norm, row["recovery_hash"]):
                self.log_action(row["id"], uname, "RECUPERACAO_FALHA", "Palavra de recuperação incorreta.")
                return False, "Palavra de recuperação incorreta."
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(new_password), row["id"]))
        self.log_action(row["id"], uname, "RECUPERACAO_SENHA", "Senha redefinida usando Palavra de Recuperação.")
        return True, "Senha alterada com sucesso! Já pode entrar com a nova senha."

    def recover_password_with_admin(
        self, target_username: str, admin_username: str, admin_password: str, new_password: str
    ) -> tuple[bool, str]:
        t_uname = target_username.strip().lower()
        a_uname = admin_username.strip().lower()
        with self._connect() as conn:
            adm = conn.execute("SELECT * FROM users WHERE username = ? AND role = 'ADM' AND active = 1", (a_uname,)).fetchone()
            if not adm or not verify_password(admin_password, adm["password_hash"]):
                self.log_action(None, a_uname or "(vazio)", "RECUPERACAO_FALHA", f"Falha na autorização ADM para '{t_uname}'.")
                return False, "Usuário ou senha do Administrador inválidos."
            target = conn.execute("SELECT * FROM users WHERE username = ?", (t_uname,)).fetchone()
            if not target:
                return False, "Usuário informado não foi encontrado."
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(new_password), target["id"]))
        self.log_action(adm["id"], adm["username"], "RECUPERACAO_SENHA_ADM", f"ADM autorizou nova senha para '{t_uname}'.")
        return True, f"Senha de '{t_uname}' alterada com sucesso! Já pode entrar."

    def log_action(self, user_id: Optional[int], username: str, action: str, details: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO audit_logs (user_id, username, action, details, created_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, username, action, details, _now_iso()),
            )

    def list_audit_logs(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    # ==================== CHECKLIST NR-1 E BLOCOS AUXILIARES ====================
    def list_blocks(self, only_active: bool = False, only_auxiliary: bool = False) -> List[Dict[str, Any]]:
        clauses = []
        if only_active:
            clauses.append("active = 1")
        if only_auxiliary:
            clauses.append("is_default = 0")
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        q = f"SELECT * FROM checklist_blocks {where_sql} ORDER BY is_default DESC, sort_order ASC, id ASC"
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(q).fetchall()]

    def create_checklist_block(
        self,
        code: str,
        title: str,
        description: str,
        is_default: bool,
        actor: Dict[str, Any],
    ) -> int:
        clean_code = code.strip().upper().replace(" ", "")
        now_utc = _now_utc_iso()
        with self._connect() as conn:
            dev_id = self._ensure_sync_state(conn)
            max_order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) FROM checklist_blocks").fetchone()[0]
            cur = conn.execute(
                """
                INSERT INTO checklist_blocks (
                    code, title, description, sort_order, is_default, active,
                    sync_uuid, updated_at, sync_status, origin_device_id
                ) VALUES (?, ?, ?, ?, ?, 1, ?, ?, 'PENDING', ?)
                """,
                (
                    clean_code,
                    title.strip(),
                    description.strip(),
                    max_order + 1,
                    1 if is_default else 0,
                    _new_uuid(),
                    now_utc,
                    dev_id,
                ),
            )
            bid = cur.lastrowid
        kind_lbl = "Padrão" if is_default else "Auxiliar"
        self.log_action(actor["id"], actor["username"], "CHECKLIST_NOVO_BLOCO", f"Criou bloco [{clean_code}] ({kind_lbl}): {title.strip()}.")
        return bid

    def update_checklist_block(
        self,
        block_id: int,
        title: str,
        description: str,
        is_default: bool,
        active: bool,
        actor: Dict[str, Any],
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE checklist_blocks
                SET title = ?, description = ?, is_default = ?, active = ?,
                    updated_at = ?, sync_status = 'PENDING'
                WHERE id = ?
                """,
                (title.strip(), description.strip(), 1 if is_default else 0, 1 if active else 0, _now_utc_iso(), block_id),
            )
        self.log_action(actor["id"], actor["username"], "CHECKLIST_EDITAR_BLOCO", f"Atualizou bloco ID {block_id} ('{title.strip()}').")

    def seed_auxiliary_nr_templates(self, actor: Dict[str, Any]) -> int:
        """Insere os modelos prontos de NR-10, NR-12, NR-23 e NR-35 como blocos auxiliares sem duplicar."""
        added_blocks = 0
        now_utc = _now_utc_iso()
        with self._connect() as conn:
            dev_id = self._ensure_sync_state(conn)
            max_order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) FROM checklist_blocks").fetchone()[0]
            for tpl in AUXILIARY_NR_TEMPLATES:
                exists = conn.execute("SELECT id FROM checklist_blocks WHERE UPPER(code) = UPPER(?)", (tpl["code"],)).fetchone()
                if exists:
                    continue
                max_order += 1
                cur = conn.execute(
                    """
                    INSERT INTO checklist_blocks (
                        code, title, description, sort_order, is_default, active,
                        sync_uuid, updated_at, sync_status, origin_device_id
                    ) VALUES (?, ?, ?, ?, 0, 1, ?, ?, 'PENDING', ?)
                    """,
                    (tpl["code"], tpl["title"], tpl["description"], max_order, _new_uuid(), now_utc, dev_id),
                )
                bid = cur.lastrowid
                for i_idx, (icode, question) in enumerate(tpl["items"], start=1):
                    conn.execute(
                        """
                        INSERT INTO checklist_items (
                            block_id, item_code, question, sort_order, active,
                            sync_uuid, updated_at, sync_status, origin_device_id
                        ) VALUES (?, ?, ?, ?, 1, ?, ?, 'PENDING', ?)
                        """,
                        (bid, icode, question, i_idx, _new_uuid(), now_utc, dev_id),
                    )
                added_blocks += 1
        if added_blocks:
            self.log_action(actor["id"], actor["username"], "CHECKLIST_MODELOS_NR", f"Carregou {added_blocks} blocos auxiliares (NR-10/12/23/35).")
        return added_blocks

    def get_inspection_extra_block_ids(self, inspection_id: int) -> List[int]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT block_id FROM inspection_extra_blocks WHERE inspection_id = ?",
                (inspection_id,),
            ).fetchall()
            return [r["block_id"] for r in rows]

    def set_inspection_extra_blocks(self, inspection_id: int, block_ids: List[int], actor: Dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM inspection_extra_blocks WHERE inspection_id = ?", (inspection_id,))
            for bid in sorted(set(block_ids)):
                conn.execute(
                    "INSERT OR IGNORE INTO inspection_extra_blocks (inspection_id, block_id) VALUES (?, ?)",
                    (inspection_id, int(bid)),
                )
            conn.execute("UPDATE inspections SET updated_at = ? WHERE id = ?", (_now_utc_iso(), inspection_id))
        self.log_action(
            actor["id"],
            actor["username"],
            "INSPECAO_BLOCOS_AUX",
            f"Atualizou blocos auxiliares da inspeção #{inspection_id} ({len(set(block_ids))} blocos selecionados).",
        )

    def get_checklist_sequence_for_inspection(self, inspection_id: int) -> List[Dict[str, Any]]:
        """Retorna itens ativos dos blocos Padrão (is_default=1) + Auxiliares selecionados para esta inspeção."""
        sql = """
            SELECT ci.id, ci.block_id, ci.item_code, ci.question, ci.sort_order,
                   cb.code AS block_code, cb.title AS block_title, cb.is_default
            FROM checklist_items ci
            JOIN checklist_blocks cb ON cb.id = ci.block_id
            WHERE ci.active = 1
              AND cb.active = 1
              AND (
                    cb.is_default = 1
                    OR cb.id IN (SELECT block_id FROM inspection_extra_blocks WHERE inspection_id = ?)
                  )
            ORDER BY cb.is_default DESC, cb.sort_order ASC, ci.sort_order ASC, ci.id ASC
        """
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql, (inspection_id,)).fetchall()]

    def list_items_by_block(self, block_id: int, only_active: bool = False) -> List[Dict[str, Any]]:
        q = "SELECT * FROM checklist_items WHERE block_id = ?"
        if only_active:
            q += " AND active = 1"
        q += " ORDER BY sort_order, id"
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(q, (block_id,)).fetchall()]

    def add_checklist_item(self, block_id: int, item_code: str, question: str, actor: Dict[str, Any]) -> int:
        with self._connect() as conn:
            max_order = conn.execute(
                "SELECT COALESCE(MAX(sort_order), 0) FROM checklist_items WHERE block_id = ?",
                (block_id,),
            ).fetchone()[0]
            dev_id = self._ensure_sync_state(conn)
            cur = conn.execute(
                """
                INSERT INTO checklist_items (
                    block_id, item_code, question, sort_order, active,
                    sync_uuid, updated_at, sync_status, origin_device_id
                ) VALUES (?, ?, ?, ?, 1, ?, ?, 'PENDING', ?)
                """,
                (block_id, item_code.strip(), question.strip(), max_order + 1, _new_uuid(), _now_utc_iso(), dev_id),
            )
            new_id = cur.lastrowid
        self.log_action(actor["id"], actor["username"], "CHECKLIST_ADICIONAR", f"Adicionou item {item_code.strip()} ao bloco {block_id}.")
        return new_id

    def update_checklist_item(self, item_id: int, item_code: str, question: str, actor: Dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE checklist_items SET item_code = ?, question = ?, updated_at = ?, sync_status = 'PENDING' WHERE id = ?",
                (item_code.strip(), question.strip(), _now_utc_iso(), item_id),
            )
        self.log_action(actor["id"], actor["username"], "CHECKLIST_EDITAR", f"Editou item ID {item_id} ({item_code.strip()}).")

    def toggle_checklist_item(self, item_id: int, active: bool, actor: Dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE checklist_items SET active = ?, updated_at = ?, sync_status = 'PENDING' WHERE id = ?",
                (1 if active else 0, _now_utc_iso(), item_id),
            )
        status_txt = "ativado" if active else "desativado"
        self.log_action(actor["id"], actor["username"], "CHECKLIST_STATUS", f"Item ID {item_id} {status_txt}.")

    # ==================== CLIENTES (EMPRESAS ATENDIDAS) ====================
    def create_client(
        self,
        name: str,
        cnpj: str,
        address: str,
        contact_name: str,
        contact_info: str,
        actor: Dict[str, Any],
    ) -> int:
        with self._connect() as conn:
            dev_id = self._ensure_sync_state(conn)
            cur = conn.execute(
                """
                INSERT INTO clients (
                    name, cnpj, address, contact_name, contact_info, active, created_at,
                    sync_uuid, updated_at, sync_status, origin_device_id
                )
                VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, 'PENDING', ?)
                """,
                (
                    name.strip(),
                    cnpj.strip(),
                    address.strip(),
                    contact_name.strip(),
                    contact_info.strip(),
                    _now_iso(),
                    _new_uuid(),
                    _now_utc_iso(),
                    dev_id,
                ),
            )
            cid = cur.lastrowid
        self.log_action(actor["id"], actor["username"], "CRIAR_CLIENTE", f"Cadastrou empresa cliente '{name.strip()}'.")
        return cid

    def update_client(
        self,
        client_id: int,
        name: str,
        cnpj: str,
        address: str,
        contact_name: str,
        contact_info: str,
        actor: Dict[str, Any],
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE clients
                SET name = ?, cnpj = ?, address = ?, contact_name = ?, contact_info = ?,
                    updated_at = ?, sync_status = 'PENDING'
                WHERE id = ?
                """,
                (name.strip(), cnpj.strip(), address.strip(), contact_name.strip(), contact_info.strip(), _now_utc_iso(), client_id),
            )
        self.log_action(actor["id"], actor["username"], "EDITAR_CLIENTE", f"Atualizou cliente ID {client_id} ('{name.strip()}').")

    def set_client_active(self, client_id: int, active: bool, actor: Dict[str, Any]) -> None:
        with self._connect() as conn:
            row = conn.execute("SELECT name FROM clients WHERE id = ?", (client_id,)).fetchone()
            if not row:
                return
            conn.execute(
                "UPDATE clients SET active = ?, updated_at = ?, sync_status = 'PENDING' WHERE id = ?",
                (1 if active else 0, _now_utc_iso(), client_id),
            )
        status_txt = "ativado" if active else "desativado"
        self.log_action(actor["id"], actor["username"], "STATUS_CLIENTE", f"Cliente '{row['name']}' {status_txt}.")

    def list_clients(self, only_active: bool = False) -> List[Dict[str, Any]]:
        q = "SELECT * FROM clients"
        if only_active:
            q += " WHERE active = 1"
        q += " ORDER BY name"
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(q).fetchall()]

    def get_client(self, client_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
            return dict(row) if row else None

    # ==================== CALENDÁRIO DE VISITAS TÉCNICAS ====================
    def create_visit(
        self,
        client_id: Optional[int],
        client_name: str,
        client_cnpj: str,
        contact_name: str,
        contact_info: str,
        visit_date: str,
        visit_type: str,
        inspector_id: Optional[int],
        notes: str,
        actor: Dict[str, Any],
    ) -> int:
        vtype = visit_type if visit_type in ("PROGRAMADA", "EXTRAORDINARIA") else "PROGRAMADA"
        with self._connect() as conn:
            dev_id = self._ensure_sync_state(conn)
            cur = conn.execute(
                """
                INSERT INTO scheduled_visits (
                    client_id, client_name, client_cnpj, contact_name, contact_info,
                    visit_date, visit_type, inspector_id, status, notes, created_by, created_at,
                    sync_uuid, updated_at, sync_status, origin_device_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'AGENDADA', ?, ?, ?, ?, ?, 'PENDING', ?)
                """,
                (
                    client_id,
                    client_name.strip(),
                    client_cnpj.strip(),
                    contact_name.strip(),
                    contact_info.strip(),
                    visit_date.strip(),
                    vtype,
                    inspector_id,
                    notes.strip(),
                    actor["id"],
                    _now_iso(),
                    _new_uuid(),
                    _now_utc_iso(),
                    dev_id,
                ),
            )
            vid = cur.lastrowid
        self.log_action(
            actor["id"],
            actor["username"],
            "AGENDAR_VISITA",
            f"Agendou visita {vtype} para '{client_name.strip()}' em {visit_date.strip()}.",
        )
        return vid

    def update_visit_status_or_date(
        self,
        visit_id: int,
        actor: Dict[str, Any],
        new_date: Optional[str] = None,
        new_status: Optional[str] = None,
    ) -> None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM scheduled_visits WHERE id = ?", (visit_id,)).fetchone()
            if not row:
                return
            if new_date is not None:
                if actor["role"] != "ADM":
                    raise PermissionError("Apenas o ADM pode alterar a data de uma visita agendada.")
                conn.execute(
                    "UPDATE scheduled_visits SET visit_date = ?, updated_at = ?, sync_status = 'PENDING' WHERE id = ?",
                    (new_date.strip(), _now_utc_iso(), visit_id),
                )
            if new_status is not None:
                conn.execute(
                    "UPDATE scheduled_visits SET status = ?, updated_at = ?, sync_status = 'PENDING' WHERE id = ?",
                    (new_status, _now_utc_iso(), visit_id),
                )
        changes = []
        if new_date is not None:
            changes.append(f"data -> {new_date.strip()}")
        if new_status is not None:
            changes.append(f"status -> {new_status}")
        self.log_action(actor["id"], actor["username"], "ATUALIZAR_VISITA", f"Visita ID {visit_id} ({', '.join(changes)}).")

    def list_visits(
        self,
        year_month: Optional[str] = None,
        inspector_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """year_month no formato 'YYYY-MM' (ex.: '2026-12')."""
        clauses = []
        params: List[Any] = []
        if year_month:
            clauses.append("sv.visit_date LIKE ?")
            params.append(f"{year_month}-%")
        if inspector_id is not None:
            clauses.append("(sv.inspector_id = ? OR sv.inspector_id IS NULL)")
            params.append(inspector_id)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT sv.*, COALESCE(u.full_name, 'Qualquer vistoriador') AS inspector_name
            FROM scheduled_visits sv
            LEFT JOIN users u ON u.id = sv.inspector_id
            {where_sql}
            ORDER BY sv.visit_date ASC, sv.id ASC
        """
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def get_visit(self, visit_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT sv.*, COALESCE(u.full_name, 'Não definido') AS inspector_name
                FROM scheduled_visits sv
                LEFT JOIN users u ON u.id = sv.inspector_id
                WHERE sv.id = ?
                """,
                (visit_id,),
            ).fetchone()
            return dict(row) if row else None

    # ==================== INSPEÇÕES NR-1 E CHECKLIST SEQUENCIAL ====================
    def get_active_checklist_sequence(self) -> List[Dict[str, Any]]:
        """Retorna todos os itens ativos dos blocos ativos em ordem sequencial."""
        sql = """
            SELECT ci.id, ci.block_id, ci.item_code, ci.question, ci.sort_order,
                   cb.code AS block_code, cb.title AS block_title
            FROM checklist_items ci
            JOIN checklist_blocks cb ON cb.id = ci.block_id
            WHERE ci.active = 1 AND cb.active = 1
            ORDER BY cb.sort_order ASC, ci.sort_order ASC, ci.id ASC
        """
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql).fetchall()]

    def start_or_open_inspection_for_visit(self, visit_id: int, actor: Dict[str, Any]) -> int:
        """Abre inspeção já vinculada à visita ou cria uma nova com data travada (date_locked=1)."""
        with self._connect() as conn:
            existing = conn.execute("SELECT id FROM inspections WHERE visit_id = ? LIMIT 1", (visit_id,)).fetchone()
            if existing:
                return existing["id"]
            visit = conn.execute("SELECT * FROM scheduled_visits WHERE id = ?", (visit_id,)).fetchone()
            if not visit:
                raise ValueError("Visita agendada não encontrada.")
            now = _now_iso()
            now_utc = _now_utc_iso()
            dev_id = self._ensure_sync_state(conn)
            cur = conn.execute(
                """
                INSERT INTO inspections (
                    visit_id, client_name, client_cnpj, unit_sector, companion_name,
                    visit_date, date_locked, scope_notes, inspector_id, status, created_at, updated_at,
                    sync_uuid, sync_status, origin_device_id
                ) VALUES (?, ?, ?, '', ?, ?, 1, ?, ?, 'EM_ANDAMENTO', ?, ?, ?, 'PENDING', ?)
                """,
                (
                    visit_id,
                    visit["client_name"],
                    visit["client_cnpj"],
                    visit["contact_name"],
                    visit["visit_date"],
                    f"Visita {visit['visit_type']} — {visit['notes']}".strip(" —"),
                    actor["id"],
                    now,
                    now_utc,
                    _new_uuid(),
                    dev_id,
                ),
            )
            insp_id = cur.lastrowid
            conn.execute(
                "UPDATE scheduled_visits SET status = 'EM_ANDAMENTO', updated_at = ?, sync_status = 'PENDING' WHERE id = ?",
                (now_utc, visit_id),
            )
        self.log_action(
            actor["id"],
            actor["username"],
            "INICIAR_INSPECAO",
            f"Iniciou inspeção #{insp_id} para '{visit['client_name']}' (visita {visit['visit_date']} - data travada).",
        )
        return insp_id

    def create_standalone_inspection(
        self,
        client_name: str,
        client_cnpj: str,
        unit_sector: str,
        companion_name: str,
        visit_date: str,
        scope_notes: str,
        actor: Dict[str, Any],
    ) -> int:
        now = _now_iso()
        now_utc = _now_utc_iso()
        with self._connect() as conn:
            dev_id = self._ensure_sync_state(conn)
            cur = conn.execute(
                """
                INSERT INTO inspections (
                    visit_id, client_name, client_cnpj, unit_sector, companion_name,
                    visit_date, date_locked, scope_notes, inspector_id, status, created_at, updated_at,
                    sync_uuid, sync_status, origin_device_id
                ) VALUES (NULL, ?, ?, ?, ?, ?, 0, ?, ?, 'EM_ANDAMENTO', ?, ?, ?, 'PENDING', ?)
                """,
                (
                    client_name.strip(),
                    client_cnpj.strip(),
                    unit_sector.strip(),
                    companion_name.strip(),
                    visit_date.strip(),
                    scope_notes.strip(),
                    actor["id"],
                    now,
                    now_utc,
                    _new_uuid(),
                    dev_id,
                ),
            )
            insp_id = cur.lastrowid
        self.log_action(actor["id"], actor["username"], "INICIAR_INSPECAO", f"Criou inspeção avulsa #{insp_id} para '{client_name.strip()}'.")
        return insp_id

    def update_inspection_header(
        self,
        inspection_id: int,
        unit_sector: str,
        companion_name: str,
        visit_date: str,
        scope_notes: str,
        actor: Dict[str, Any],
    ) -> None:
        with self._connect() as conn:
            row = conn.execute("SELECT visit_date, date_locked FROM inspections WHERE id = ?", (inspection_id,)).fetchone()
            if not row:
                return
            final_date = row["visit_date"]
            # Regra crítica: no dia agendado da visita, vistoriador NÃO pode alterar a data!
            if row["date_locked"] and actor["role"] != "ADM":
                final_date = row["visit_date"]
            else:
                final_date = visit_date.strip() or row["visit_date"]

            conn.execute(
                """
                UPDATE inspections
                SET unit_sector = ?, companion_name = ?, visit_date = ?, scope_notes = ?,
                    updated_at = ?, sync_status = 'PENDING'
                WHERE id = ?
                """,
                (unit_sector.strip(), companion_name.strip(), final_date, scope_notes.strip(), _now_utc_iso(), inspection_id),
            )

    def get_inspection(self, inspection_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT i.*, u.full_name AS inspector_name, u.registry AS inspector_registry
                FROM inspections i
                LEFT JOIN users u ON u.id = i.inspector_id
                WHERE i.id = ?
                """,
                (inspection_id,),
            ).fetchone()
            return dict(row) if row else None

    def list_inspections(self, inspector_id: Optional[int] = None) -> List[Dict[str, Any]]:
        where_sql = "WHERE i.inspector_id = ?" if inspector_id is not None else ""
        params = (inspector_id,) if inspector_id is not None else ()
        sql = f"""
            SELECT i.*, u.full_name AS inspector_name,
                   (SELECT COUNT(*) FROM inspection_answers ia WHERE ia.inspection_id = i.id AND ia.status != '') AS answered_count
            FROM inspections i
            LEFT JOIN users u ON u.id = i.inspector_id
            {where_sql}
            ORDER BY i.updated_at DESC, i.id DESC
        """
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def get_dashboard_stats(
        self,
        client_name: Optional[str] = None,
        inspector_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Retorna métricas consolidadas para os gráficos do Dashboard (geral ou por empresa cliente)."""
        clauses = []
        params: List[Any] = []
        if client_name and client_name != "Todas as Empresas":
            clauses.append("i.client_name = ?")
            params.append(client_name)
        if inspector_id is not None:
            clauses.append("i.inspector_id = ?")
            params.append(inspector_id)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        status_counts = {"CONFORME": 0, "PARCIAL": 0, "NAO_CONFORME": 0, "NA": 0}
        action_counts = {"PENDENTE": 0, "EM_ANDAMENTO": 0, "FINALIZADA": 0}

        with self._connect() as conn:
            insp_rows = conn.execute(f"SELECT i.id FROM inspections i {where_sql}", params).fetchall()
            insp_ids = [r["id"] for r in insp_rows]

            if insp_ids:
                ph = ",".join("?" for _ in insp_ids)
                ans_rows = conn.execute(
                    f"""
                    SELECT status, action_description, action_status
                    FROM inspection_answers
                    WHERE inspection_id IN ({ph})
                    """,
                    insp_ids,
                ).fetchall()
                for r in ans_rows:
                    st = (r["status"] or "").strip()
                    if st in status_counts:
                        status_counts[st] += 1
                    has_action = bool((r["action_description"] or "").strip()) or st in ("NAO_CONFORME", "PARCIAL")
                    if has_action:
                        ast = (r["action_status"] or "PENDENTE").strip()
                        if ast in action_counts:
                            action_counts[ast] += 1

            # Lista de empresas disponíveis para o filtro
            names_set = set()
            for r in conn.execute("SELECT name FROM clients WHERE active = 1").fetchall():
                if r["name"]:
                    names_set.add(r["name"])
            insp_where = "WHERE inspector_id = ?" if inspector_id is not None else ""
            insp_params = (inspector_id,) if inspector_id is not None else ()
            for r in conn.execute(f"SELECT DISTINCT client_name FROM inspections {insp_where}", insp_params).fetchall():
                if r["client_name"]:
                    names_set.add(r["client_name"])

        applicable = status_counts["CONFORME"] + status_counts["PARCIAL"] + status_counts["NAO_CONFORME"]
        compliance_pct = round((status_counts["CONFORME"] * 100.0 / applicable), 1) if applicable > 0 else 0.0
        total_actions = sum(action_counts.values())
        resolved_pct = round((action_counts["FINALIZADA"] * 100.0 / total_actions), 1) if total_actions > 0 else 0.0

        return {
            "inspections_count": len(insp_ids),
            "status_counts": status_counts,
            "applicable": applicable,
            "compliance_pct": compliance_pct,
            "action_counts": action_counts,
            "total_actions": total_actions,
            "resolved_pct": resolved_pct,
            "client_options": ["Todas as Empresas"] + sorted(names_set),
        }

    def get_inspection_answers_map(self, inspection_id: int) -> Dict[int, Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM inspection_answers WHERE inspection_id = ?",
                (inspection_id,),
            ).fetchall()
            return {r["item_id"]: dict(r) for r in rows}

    def save_inspection_answer(
        self,
        inspection_id: int,
        item_id: int,
        status: str,
        observation: str,
        action_description: str,
        action_responsible: str,
        action_deadline: str,
        action_status: str,
        action_completed_at: str = "",
    ) -> None:
        now = _now_iso()
        completed_at = action_completed_at.strip()
        if action_status == "FINALIZADA" and not completed_at:
            completed_at = datetime.now().strftime("%d/%m/%Y %H:%M")
        elif action_status != "FINALIZADA":
            completed_at = ""

        now_utc = _now_utc_iso()
        with self._connect() as conn:
            dev_id = self._ensure_sync_state(conn)
            conn.execute(
                """
                INSERT INTO inspection_answers (
                    inspection_id, item_id, status, observation,
                    action_description, action_responsible, action_deadline,
                    action_status, action_completed_at, answered_at,
                    sync_uuid, updated_at, sync_status, origin_device_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?)
                ON CONFLICT(inspection_id, item_id) DO UPDATE SET
                    status = excluded.status,
                    observation = excluded.observation,
                    action_description = excluded.action_description,
                    action_responsible = excluded.action_responsible,
                    action_deadline = excluded.action_deadline,
                    action_status = excluded.action_status,
                    action_completed_at = excluded.action_completed_at,
                    answered_at = excluded.answered_at,
                    updated_at = excluded.updated_at,
                    sync_status = 'PENDING'
                """,
                (
                    inspection_id,
                    item_id,
                    status,
                    observation.strip(),
                    action_description.strip(),
                    action_responsible.strip(),
                    action_deadline.strip(),
                    action_status,
                    completed_at,
                    now,
                    _new_uuid(),
                    now_utc,
                    dev_id,
                ),
            )
            conn.execute(
                "UPDATE inspections SET updated_at = ?, sync_status = 'PENDING' WHERE id = ?",
                (now_utc, inspection_id),
            )

    def mark_inspection_finished(self, inspection_id: int, actor: Dict[str, Any]) -> None:
        now_utc = _now_utc_iso()
        with self._connect() as conn:
            row = conn.execute("SELECT visit_id, client_name FROM inspections WHERE id = ?", (inspection_id,)).fetchone()
            if not row:
                return
            conn.execute(
                "UPDATE inspections SET status = 'FINALIZADA', updated_at = ?, sync_status = 'PENDING' WHERE id = ?",
                (now_utc, inspection_id),
            )
            if row["visit_id"]:
                conn.execute(
                    "UPDATE scheduled_visits SET status = 'CONCLUIDA', updated_at = ?, sync_status = 'PENDING' WHERE id = ?",
                    (now_utc, row["visit_id"]),
                )
        self.log_action(
            actor["id"],
            actor["username"],
            "FINALIZAR_INSPECAO",
            f"Finalizou checklist da inspeção #{inspection_id} ('{row['client_name']}').",
        )

    def update_answer_action_status(self, answer_id: int, new_status: str, actor: Dict[str, Any]) -> None:
        if new_status not in ("PENDENTE", "EM_ANDAMENTO", "FINALIZADA"):
            return
        completed_at = datetime.now().strftime("%d/%m/%Y %H:%M") if new_status == "FINALIZADA" else ""
        now_utc = _now_utc_iso()
        with self._connect() as conn:
            row = conn.execute("SELECT inspection_id FROM inspection_answers WHERE id = ?", (answer_id,)).fetchone()
            if not row:
                return
            conn.execute(
                """
                UPDATE inspection_answers
                SET action_status = ?, action_completed_at = ?, updated_at = ?, sync_status = 'PENDING'
                WHERE id = ?
                """,
                (new_status, completed_at, now_utc, answer_id),
            )
            conn.execute(
                "UPDATE inspections SET updated_at = ?, sync_status = 'PENDING' WHERE id = ?",
                (now_utc, row["inspection_id"]),
            )
        self.log_action(actor["id"], actor["username"], "ATUALIZAR_ACAO", f"Ação #{answer_id} alterada para {new_status}.")

    def save_inspection_signatures(
        self,
        inspection_id: int,
        inspector_sig_path: str,
        inspector_sig_name: str,
        inspector_sig_role: str,
        inspector_sig_doc: str,
        client_sig_path: str,
        client_sig_name: str,
        client_sig_role: str,
        client_sig_doc: str,
        actor: Dict[str, Any],
    ) -> None:
        now_br = datetime.now().strftime("%d/%m/%Y %H:%M")
        now_utc = _now_utc_iso()
        insp_hash = compute_file_sha256(inspector_sig_path) if inspector_sig_path and os.path.isfile(inspector_sig_path) else ""
        cli_hash = compute_file_sha256(client_sig_path) if client_sig_path and os.path.isfile(client_sig_path) else ""

        with self._connect() as conn:
            conn.execute(
                """
                UPDATE inspections
                SET inspector_sig_path = ?, inspector_sig_name = ?, inspector_sig_role = ?,
                    inspector_sig_doc = ?, inspector_signed_at = ?, inspector_sig_hash = ?,
                    client_sig_path = ?, client_sig_name = ?, client_sig_role = ?,
                    client_sig_doc = ?, client_signed_at = ?, client_sig_hash = ?,
                    updated_at = ?, sync_status = 'PENDING'
                WHERE id = ?
                """,
                (
                    inspector_sig_path,
                    inspector_sig_name.strip(),
                    inspector_sig_role.strip(),
                    inspector_sig_doc.strip(),
                    now_br if inspector_sig_path else "",
                    insp_hash,
                    client_sig_path,
                    client_sig_name.strip(),
                    client_sig_role.strip(),
                    client_sig_doc.strip(),
                    now_br if client_sig_path else "",
                    cli_hash,
                    now_utc,
                    inspection_id,
                ),
            )
        self.log_action(
            actor["id"],
            actor["username"],
            "ASSINAR_INSPECAO",
            f"Registrou assinaturas de aceite na inspeção #{inspection_id} (Cliente: {client_sig_name.strip()}).",
        )

    def save_inspection_pdf_path(self, inspection_id: int, pdf_path: str, actor: Dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE inspections SET pdf_path = ?, updated_at = ? WHERE id = ?",
                (pdf_path, _now_utc_iso(), inspection_id),
            )
        self.log_action(
            actor["id"],
            actor["username"],
            "GERAR_PDF",
            f"Gerou relatório PDF da inspeção #{inspection_id}: {os.path.basename(pdf_path)}.",
        )

    def schedule_or_update_return_visit(
        self,
        inspection_id: int,
        return_date_iso: str,
        actor: Dict[str, Any],
    ) -> int:
        """Agenda ou atualiza automaticamente a visita de retorno (EXTRAORDINARIA) no Calendário."""
        r_date = (return_date_iso or "").strip()
        if not r_date:
            return 0
        try:
            dt_ret = datetime.strptime(r_date, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError("Data de retorno inválida. Use DD/MM/AAAA.") from exc

        cfg = self.get_company_config()
        max_days = int(cfg.get("max_return_days") or 30)

        with self._connect() as conn:
            insp = conn.execute("SELECT * FROM inspections WHERE id = ?", (inspection_id,)).fetchone()
            if not insp:
                raise ValueError("Inspeção não encontrada.")

            try:
                dt_base = datetime.strptime((insp["visit_date"] or "").strip(), "%Y-%m-%d")
            except ValueError:
                dt_base = datetime.now()

            dt_limit = dt_base + timedelta(days=max_days)
            if dt_ret.date() < dt_base.date():
                raise ValueError("A data de retorno não pode ser anterior à data da vistoria.")
            if dt_ret.date() > dt_limit.date() and actor["role"] != "ADM":
                raise ValueError(
                    f"A data de retorno ultrapassa o limite técnico estipulado pelo ADM ({max_days} dias — até {dt_limit.strftime('%d/%m/%Y')})."
                )

            now_iso = _now_iso()
            now_utc = _now_utc_iso()
            dev_id = self._ensure_sync_state(conn)

            # Tenta recuperar client_id e contato da visita original ou da tabela clients
            client_id = None
            contact_info = ""
            if insp["visit_id"]:
                orig_v = conn.execute("SELECT client_id, contact_info FROM scheduled_visits WHERE id = ?", (insp["visit_id"],)).fetchone()
                if orig_v:
                    client_id = orig_v["client_id"]
                    contact_info = orig_v["contact_info"] or ""
            if not client_id:
                cl = conn.execute("SELECT id, contact_info FROM clients WHERE name = ? LIMIT 1", (insp["client_name"],)).fetchone()
                if cl:
                    client_id = cl["id"]
                    contact_info = contact_info or (cl["contact_info"] or "")

            ret_visit_id = insp["return_visit_id"]
            if ret_visit_id:
                conn.execute(
                    """
                    UPDATE scheduled_visits
                    SET visit_date = ?, status = 'AGENDADA', updated_at = ?, sync_status = 'PENDING'
                    WHERE id = ?
                    """,
                    (r_date, now_utc, ret_visit_id),
                )
            else:
                cur = conn.execute(
                    """
                    INSERT INTO scheduled_visits (
                        client_id, client_name, client_cnpj, contact_name, contact_info,
                        visit_date, visit_type, inspector_id, status, notes, created_by, created_at,
                        sync_uuid, updated_at, sync_status, origin_device_id
                    ) VALUES (?, ?, ?, ?, ?, ?, 'EXTRAORDINARIA', ?, 'AGENDADA', ?, ?, ?, ?, ?, 'PENDING', ?)
                    """,
                    (
                        client_id,
                        insp["client_name"],
                        insp["client_cnpj"] or "",
                        insp["client_sig_name"] or insp["companion_name"] or "Responsável",
                        contact_info or "Ver cadastro do cliente",
                        r_date,
                        insp["inspector_id"],
                        f"Retorno NR-1 — Verificação de Não Conformidades (Inspeção #{inspection_id})",
                        actor["id"],
                        now_iso,
                        _new_uuid(),
                        now_utc,
                        dev_id,
                    ),
                )
                ret_visit_id = cur.lastrowid

            conn.execute(
                """
                UPDATE inspections
                SET return_visit_date = ?, return_visit_id = ?, updated_at = ?, sync_status = 'PENDING'
                WHERE id = ?
                """,
                (r_date, ret_visit_id, now_utc, inspection_id),
            )

        self.log_action(
            actor["id"],
            actor["username"],
            "AGENDAR_RETORNO_NR1",
            f"Agendou retorno automático da inspeção #{inspection_id} ('{insp['client_name']}') para {r_date} (Visita #{ret_visit_id}).",
        )
        return ret_visit_id

    # ==================== EXPORTAÇÃO E EXCLUSÃO LGPD ====================
    def export_all_data_json(self, output_path: str, actor: Dict[str, Any]) -> None:
        """Exporta dados locais (sem expor hashes de senha) em JSON para atender Art. 18 LGPD."""
        with self._connect() as conn:
            payload = {
                "exported_at": _now_iso(),
                "exported_by": actor["username"],
                "company_config": self.get_company_config(),
                "lgpd_consents": [dict(r) for r in conn.execute("SELECT * FROM lgpd_consents").fetchall()],
                "users": [
                    dict(r)
                    for r in conn.execute(
                        "SELECT id, username, full_name, role, registry, active, created_at, last_login FROM users"
                    ).fetchall()
                ],
                "clients": self.list_clients(),
                "checklist_blocks": self.list_blocks(),
                "checklist_items": [dict(r) for r in conn.execute("SELECT * FROM checklist_items ORDER BY block_id, sort_order").fetchall()],
                "scheduled_visits": [dict(r) for r in conn.execute("SELECT * FROM scheduled_visits").fetchall()],
                "inspections": [dict(r) for r in conn.execute("SELECT * FROM inspections").fetchall()],
                "audit_logs": self.list_audit_logs(limit=500),
            }
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        self.log_action(actor["id"], actor["username"], "LGPD_EXPORTAR", f"Exportou cópia dos dados locais para {os.path.basename(output_path)}.")

    def purge_operational_data(self, actor: Dict[str, Any]) -> None:
        """Remove inspeções, respostas, fotos registradas e visitas agendadas (direito de exclusão LGPD)."""
        with self._connect() as conn:
            conn.execute("DELETE FROM inspection_photos")
            conn.execute("DELETE FROM inspection_answers")
            conn.execute("DELETE FROM inspections")
            conn.execute("DELETE FROM scheduled_visits")
        self.log_action(actor["id"], actor["username"], "LGPD_EXCLUSAO", "Removeu registros operacionais (visitas, inspeções e evidências) do banco local.")

    # ==================== FOTOS DE EVIDÊNCIA E SINCRONIZAÇÃO HÍBRIDA ====================
    def add_inspection_photo(
        self,
        inspection_id: int,
        item_id: int,
        file_path: str,
        caption: str = "",
        sector: str = "",
        captured_at: str = "",
        sync_uuid: str = "",
        remote_url: str = "",
        actor: Optional[Dict[str, Any]] = None,
    ) -> int:
        """Registra foto de evidência com hash SHA-256 e tamanho para integridade no sync."""
        file_hash = compute_file_sha256(file_path)
        file_size = os.path.getsize(file_path) if file_path and os.path.isfile(file_path) else 0
        now_utc = _now_utc_iso()
        with self._connect() as conn:
            dev_id = self._ensure_sync_state(conn)
            cur = conn.execute(
                """
                INSERT INTO inspection_photos (
                    inspection_id, item_id, file_path, caption, sector, captured_at,
                    file_hash, file_size, remote_url,
                    sync_uuid, updated_at, sync_status, origin_device_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?)
                """,
                (
                    inspection_id,
                    item_id,
                    file_path,
                    caption.strip(),
                    sector.strip(),
                    captured_at or _now_iso(),
                    file_hash,
                    file_size,
                    remote_url.strip(),
                    sync_uuid or _new_uuid(),
                    now_utc,
                    dev_id,
                ),
            )
            photo_id = cur.lastrowid
            conn.execute(
                "UPDATE inspections SET updated_at = ?, sync_status = 'PENDING' WHERE id = ?",
                (now_utc, inspection_id),
            )
        if actor:
            self.log_action(
                actor["id"],
                actor["username"],
                "ANEXAR_FOTO",
                f"Adicionou foto #{photo_id} na inspeção #{inspection_id} (item ID {item_id}).",
            )
        return photo_id

    def update_photo_caption(self, photo_id: int, caption: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE inspection_photos SET caption = ?, updated_at = ?, sync_status = 'PENDING' WHERE id = ?",
                (caption.strip(), _now_utc_iso(), photo_id),
            )

    def delete_inspection_photo(self, photo_id: int, actor: Optional[Dict[str, Any]] = None) -> None:
        with self._connect() as conn:
            row = conn.execute("SELECT inspection_id, file_path FROM inspection_photos WHERE id = ?", (photo_id,)).fetchone()
            if not row:
                return
            conn.execute("DELETE FROM inspection_photos WHERE id = ?", (photo_id,))
            conn.execute(
                "UPDATE inspections SET updated_at = ?, sync_status = 'PENDING' WHERE id = ?",
                (_now_utc_iso(), row["inspection_id"]),
            )
        if row["file_path"] and os.path.isfile(row["file_path"]):
            try:
                os.remove(row["file_path"])
            except OSError:
                pass
        if actor:
            self.log_action(
                actor["id"],
                actor["username"],
                "REMOVER_FOTO",
                f"Removeu foto #{photo_id} da inspeção #{row['inspection_id']}.",
            )

    def list_inspection_photos(self, inspection_id: int, item_id: Optional[int] = None) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if item_id is not None:
                rows = conn.execute(
                    "SELECT * FROM inspection_photos WHERE inspection_id = ? AND item_id = ? ORDER BY id ASC",
                    (inspection_id, item_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM inspection_photos WHERE inspection_id = ? ORDER BY item_id ASC, id ASC",
                    (inspection_id,),
                ).fetchall()
            return [dict(r) for r in rows]

    def get_sync_state(self) -> Dict[str, Any]:
        with self._connect() as conn:
            self._ensure_sync_state(conn)
            row = conn.execute("SELECT * FROM sync_state WHERE id = 1").fetchone()
            return dict(row) if row else {}

    def update_cloud_config(self, cloud_url: str, actor: Optional[Dict[str, Any]] = None) -> None:
        """Salva apenas a URL pública do projeto Supabase (nunca chaves administrativas)."""
        with self._connect() as conn:
            self._ensure_sync_state(conn)
            conn.execute(
                "UPDATE sync_state SET cloud_url = ?, updated_at = ? WHERE id = 1",
                (cloud_url.strip().rstrip("/"), _now_utc_iso()),
            )
        if actor:
            self.log_action(actor["id"], actor["username"], "CONFIG_SYNC_NUVEM", "Atualizou URL de sincronização em nuvem.")

    def get_pending_sync_counts(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        with self._connect() as conn:
            for tbl in SYNCABLE_TABLES:
                counts[tbl] = conn.execute(
                    f"SELECT COUNT(*) FROM {tbl} WHERE sync_status != 'SYNCED'"
                ).fetchone()[0]
        return counts

    def mark_records_synced(self, table_name: str, sync_uuids: List[str]) -> int:
        if table_name not in SYNCABLE_TABLES or not sync_uuids:
            return 0
        now_utc = _now_utc_iso()
        placeholders = ",".join("?" for _ in sync_uuids)
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE {table_name} SET sync_status = 'SYNCED', synced_at = ? WHERE sync_uuid IN ({placeholders})",
                [now_utc, *sync_uuids],
            )
            return cur.rowcount

    def record_sync_log(
        self,
        channel: str,
        direction: str,
        status: str,
        peer_device_id: str = "",
        records_pushed: int = 0,
        records_pulled: int = 0,
        files_transferred: int = 0,
        details: str = "",
    ) -> int:
        now_utc = _now_utc_iso()
        with self._connect() as conn:
            self._ensure_sync_state(conn)
            cur = conn.execute(
                """
                INSERT INTO sync_logs (
                    channel, direction, peer_device_id, status,
                    records_pushed, records_pulled, files_transferred, details, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    channel,
                    direction,
                    peer_device_id,
                    status,
                    records_pushed,
                    records_pulled,
                    files_transferred,
                    details,
                    now_utc,
                ),
            )
            if status in ("SUCCESS", "PARTIAL"):
                col = "last_cloud_sync_at" if channel == "CLOUD" else "last_local_sync_at"
                conn.execute(f"UPDATE sync_state SET {col} = ?, updated_at = ? WHERE id = 1", (now_utc, now_utc))
            return cur.lastrowid

    def list_sync_logs(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM sync_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]

    # ==================== PLANO DE AÇÃO IMPORTADO DO SGG ====================
    def import_sgg_actions_for_client(
        self,
        client_name: str,
        actions: List[Dict[str, Any]],
        actor: Dict[str, Any],
        client_id: Optional[int] = None,
        replace_existing: bool = True,
    ) -> int:
        cname = client_name.strip()
        now = _now_iso()
        with self._connect() as conn:
            if client_id is None:
                row = conn.execute("SELECT id FROM clients WHERE LOWER(name) = LOWER(?) LIMIT 1", (cname,)).fetchone()
                if row:
                    client_id = row["id"]

            if replace_existing:
                if client_id is not None:
                    conn.execute(
                        "UPDATE client_sgg_actions SET active = 0 WHERE client_id = ? OR LOWER(client_name) = LOWER(?)",
                        (client_id, cname),
                    )
                else:
                    conn.execute("UPDATE client_sgg_actions SET active = 0 WHERE LOWER(client_name) = LOWER(?)", (cname,))

            count = 0
            for act in actions:
                conn.execute(
                    """
                    INSERT INTO client_sgg_actions (
                        client_id, client_name, action_code, action_type, description,
                        immediate, schedule_text, priority, responsible, active, imported_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (
                        client_id,
                        cname,
                        act.get("action_code", f"SGG-{count+1:02d}"),
                        act.get("action_type", "Ação"),
                        act.get("description", "").strip(),
                        act.get("immediate", "N"),
                        act.get("schedule_text", ""),
                        act.get("priority", "Média"),
                        act.get("responsible", "") or cname,
                        now,
                    ),
                )
                count += 1

        self.log_action(
            actor["id"],
            actor["username"],
            "IMPORTAR_SGG",
            f"Importou {count} ações do SGG para o cliente '{cname}'.",
        )
        return count

    def list_sgg_actions_for_client(
        self,
        client_name: str,
        client_id: Optional[int] = None,
        only_active: bool = True,
    ) -> List[Dict[str, Any]]:
        cname = (client_name or "").strip()
        act_clause = "AND active = 1" if only_active else ""
        with self._connect() as conn:
            if client_id is not None:
                rows = conn.execute(
                    f"""
                    SELECT * FROM client_sgg_actions
                    WHERE (client_id = ? OR LOWER(client_name) = LOWER(?)) {act_clause}
                    ORDER BY id ASC
                    """,
                    (client_id, cname),
                ).fetchall()
            else:
                rows = conn.execute(
                    f"""
                    SELECT * FROM client_sgg_actions
                    WHERE LOWER(client_name) = LOWER(?) {act_clause}
                    ORDER BY id ASC
                    """,
                    (cname,),
                ).fetchall()
            return [dict(r) for r in rows]

    def get_inspection_sgg_answers_map(self, inspection_id: int) -> Dict[int, Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM inspection_sgg_answers WHERE inspection_id = ?",
                (inspection_id,),
            ).fetchall()
            return {r["sgg_action_id"]: dict(r) for r in rows}

    def save_inspection_sgg_answer(
        self,
        inspection_id: int,
        sgg_action_id: int,
        status: str,
        observation: str,
        action_description: str,
        action_responsible: str,
        action_deadline: str,
        action_status: str,
        action_completed_at: str = "",
    ) -> None:
        now = _now_iso()
        completed_at = action_completed_at.strip()
        if action_status == "FINALIZADA" and not completed_at:
            completed_at = datetime.now().strftime("%d/%m/%Y %H:%M")
        elif action_status != "FINALIZADA":
            completed_at = ""

        with self._connect() as conn:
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
                    inspection_id,
                    sgg_action_id,
                    status,
                    observation.strip(),
                    action_description.strip(),
                    action_responsible.strip(),
                    action_deadline.strip(),
                    action_status,
                    completed_at,
                    now,
                ),
            )
            conn.execute("UPDATE inspections SET updated_at = ? WHERE id = ?", (_now_utc_iso(), inspection_id))

    def update_sgg_answer_action_status(self, answer_id: int, new_status: str, actor: Dict[str, Any]) -> None:
        if new_status not in ("PENDENTE", "EM_ANDAMENTO", "FINALIZADA"):
            return
        completed_at = datetime.now().strftime("%d/%m/%Y %H:%M") if new_status == "FINALIZADA" else ""
        with self._connect() as conn:
            conn.execute(
                "UPDATE inspection_sgg_answers SET action_status = ?, action_completed_at = ? WHERE id = ?",
                (new_status, completed_at, answer_id),
            )
        self.log_action(actor["id"], actor["username"], "ATUALIZAR_ACAO_SGG", f"Ação SGG #{answer_id} alterada para {new_status}.")

    def add_inspection_sgg_photo(
        self,
        inspection_id: int,
        sgg_action_id: int,
        file_path: str,
        caption: str = "",
        sector: str = "",
        captured_at: str = "",
        actor: Optional[Dict[str, Any]] = None,
    ) -> int:
        file_hash = compute_file_sha256(file_path)
        file_size = os.path.getsize(file_path) if file_path and os.path.isfile(file_path) else 0
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO inspection_sgg_photos (
                    inspection_id, sgg_action_id, file_path, caption, sector, captured_at, file_hash, file_size
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    inspection_id,
                    sgg_action_id,
                    file_path,
                    caption.strip(),
                    sector.strip(),
                    captured_at or _now_iso(),
                    file_hash,
                    file_size,
                ),
            )
            pid = cur.lastrowid
        if actor:
            self.log_action(actor["id"], actor["username"], "ANEXAR_FOTO_SGG", f"Foto SGG #{pid} na inspeção #{inspection_id}.")
        return pid

    def list_inspection_sgg_photos(self, inspection_id: int, sgg_action_id: Optional[int] = None) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if sgg_action_id is not None:
                rows = conn.execute(
                    "SELECT * FROM inspection_sgg_photos WHERE inspection_id = ? AND sgg_action_id = ? ORDER BY id ASC",
                    (inspection_id, sgg_action_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM inspection_sgg_photos WHERE inspection_id = ? ORDER BY sgg_action_id ASC, id ASC",
                    (inspection_id,),
                ).fetchall()
            return [dict(r) for r in rows]

    def update_sgg_photo_caption(self, photo_id: int, caption: str) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE inspection_sgg_photos SET caption = ? WHERE id = ?", (caption.strip(), photo_id))

    def delete_inspection_sgg_photo(self, photo_id: int, actor: Optional[Dict[str, Any]] = None) -> None:
        with self._connect() as conn:
            row = conn.execute("SELECT inspection_id, file_path FROM inspection_sgg_photos WHERE id = ?", (photo_id,)).fetchone()
            if not row:
                return
            conn.execute("DELETE FROM inspection_sgg_photos WHERE id = ?", (photo_id,))
        if row["file_path"] and os.path.isfile(row["file_path"]):
            try:
                os.remove(row["file_path"])
            except OSError:
                pass
        if actor:
            self.log_action(actor["id"], actor["username"], "REMOVER_FOTO_SGG", f"Removeu foto SGG #{photo_id}.")
