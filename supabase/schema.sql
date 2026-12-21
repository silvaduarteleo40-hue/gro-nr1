-- ============================================================================
-- FGS GRO NR-1 — Esquema Supabase (PostgreSQL + RLS + Storage Privado)
-- Versao: 1.0 (17/12/2026)
-- Como usar:
--   1. Crie um projeto dedicado para a FGS Engenharia no Supabase.
--   2. Cole este script no SQL Editor e clique em Run.
--   3. Crie o primeiro usuario ADM em Authentication > Users e vincule na
--      tabela public.profiles com role = 'ADM'.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. PERFIS DE USUARIO (vinculados ao auth.users do Supabase)
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    sync_uuid UUID NOT NULL UNIQUE DEFAULT gen_random_uuid(),
    username TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('ADM', 'VISTORIADOR')),
    registry TEXT NOT NULL DEFAULT '',
    active BOOLEAN NOT NULL DEFAULT TRUE,
    origin_device_id TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Funcoes auxiliares de seguranca para RLS
CREATE OR REPLACE FUNCTION public.is_fgs_active_user()
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.profiles
        WHERE id = auth.uid() AND active = TRUE
    );
$$;

CREATE OR REPLACE FUNCTION public.is_fgs_admin()
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.profiles
        WHERE id = auth.uid() AND active = TRUE AND role = 'ADM'
    );
$$;

CREATE OR REPLACE FUNCTION public.current_fgs_sync_uuid()
RETURNS UUID
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT sync_uuid FROM public.profiles WHERE id = auth.uid() LIMIT 1;
$$;

-- 2. CHECKLIST NR-1 (Blocos e Itens)
CREATE TABLE IF NOT EXISTS public.checklist_blocks (
    sync_uuid UUID PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    origin_device_id TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.checklist_items (
    sync_uuid UUID PRIMARY KEY,
    block_sync_uuid UUID NOT NULL REFERENCES public.checklist_blocks(sync_uuid) ON DELETE CASCADE,
    item_code TEXT NOT NULL,
    question TEXT NOT NULL,
    sort_order INTEGER NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    origin_device_id TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. EMPRESAS CLIENTES
CREATE TABLE IF NOT EXISTS public.clients (
    sync_uuid UUID PRIMARY KEY,
    name TEXT NOT NULL,
    cnpj TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    contact_name TEXT NOT NULL,
    contact_info TEXT NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    origin_device_id TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. VISITAS AGENDADAS
CREATE TABLE IF NOT EXISTS public.scheduled_visits (
    sync_uuid UUID PRIMARY KEY,
    client_sync_uuid UUID REFERENCES public.clients(sync_uuid) ON DELETE SET NULL,
    client_name TEXT NOT NULL,
    client_cnpj TEXT NOT NULL DEFAULT '',
    contact_name TEXT NOT NULL,
    contact_info TEXT NOT NULL,
    visit_date TEXT NOT NULL,
    visit_type TEXT NOT NULL DEFAULT 'PROGRAMADA' CHECK (visit_type IN ('PROGRAMADA', 'EXTRAORDINARIA')),
    inspector_sync_uuid UUID,
    inspector_username TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'AGENDADA' CHECK (status IN ('AGENDADA', 'EM_ANDAMENTO', 'CONCLUIDA', 'CANCELADA')),
    notes TEXT NOT NULL DEFAULT '',
    origin_device_id TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. INSPECOES NR-1
CREATE TABLE IF NOT EXISTS public.inspections (
    sync_uuid UUID PRIMARY KEY,
    visit_sync_uuid UUID REFERENCES public.scheduled_visits(sync_uuid) ON DELETE SET NULL,
    client_name TEXT NOT NULL,
    client_cnpj TEXT NOT NULL DEFAULT '',
    unit_sector TEXT NOT NULL DEFAULT '',
    companion_name TEXT NOT NULL DEFAULT '',
    visit_date TEXT NOT NULL,
    date_locked BOOLEAN NOT NULL DEFAULT FALSE,
    scope_notes TEXT NOT NULL DEFAULT '',
    inspector_sync_uuid UUID,
    inspector_username TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'EM_ANDAMENTO' CHECK (status IN ('EM_ANDAMENTO', 'FINALIZADA')),
    inspector_sig_storage_path TEXT NOT NULL DEFAULT '',
    inspector_sig_hash TEXT NOT NULL DEFAULT '',
    inspector_sig_name TEXT NOT NULL DEFAULT '',
    inspector_sig_role TEXT NOT NULL DEFAULT '',
    inspector_sig_doc TEXT NOT NULL DEFAULT '',
    inspector_signed_at TEXT NOT NULL DEFAULT '',
    client_sig_storage_path TEXT NOT NULL DEFAULT '',
    client_sig_hash TEXT NOT NULL DEFAULT '',
    client_sig_name TEXT NOT NULL DEFAULT '',
    client_sig_role TEXT NOT NULL DEFAULT '',
    client_sig_doc TEXT NOT NULL DEFAULT '',
    client_signed_at TEXT NOT NULL DEFAULT '',
    origin_device_id TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 6. RESPOSTAS DO CHECKLIST
CREATE TABLE IF NOT EXISTS public.inspection_answers (
    sync_uuid UUID PRIMARY KEY,
    inspection_sync_uuid UUID NOT NULL REFERENCES public.inspections(sync_uuid) ON DELETE CASCADE,
    item_sync_uuid UUID NOT NULL REFERENCES public.checklist_items(sync_uuid) ON DELETE RESTRICT,
    status TEXT NOT NULL DEFAULT '' CHECK (status IN ('', 'CONFORME', 'NAO_CONFORME', 'PARCIAL', 'NA')),
    observation TEXT NOT NULL DEFAULT '',
    action_description TEXT NOT NULL DEFAULT '',
    action_responsible TEXT NOT NULL DEFAULT '',
    action_deadline TEXT NOT NULL DEFAULT '',
    action_status TEXT NOT NULL DEFAULT 'PENDENTE' CHECK (action_status IN ('PENDENTE', 'EM_ANDAMENTO', 'FINALIZADA')),
    action_completed_at TEXT NOT NULL DEFAULT '',
    answered_at TEXT NOT NULL DEFAULT '',
    origin_device_id TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (inspection_sync_uuid, item_sync_uuid)
);

-- 7. FOTOS DE EVIDENCIA (arquivos ficam no Storage privado com verificacao SHA-256)
CREATE TABLE IF NOT EXISTS public.inspection_photos (
    sync_uuid UUID PRIMARY KEY,
    inspection_sync_uuid UUID NOT NULL REFERENCES public.inspections(sync_uuid) ON DELETE CASCADE,
    item_sync_uuid UUID NOT NULL REFERENCES public.checklist_items(sync_uuid) ON DELETE RESTRICT,
    storage_path TEXT NOT NULL,
    file_hash TEXT NOT NULL DEFAULT '',
    file_size BIGINT NOT NULL DEFAULT 0,
    caption TEXT NOT NULL DEFAULT '',
    sector TEXT NOT NULL DEFAULT '',
    captured_at TEXT NOT NULL DEFAULT '',
    origin_device_id TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. AUDITORIA DE SINCRONIZACAO (LGPD / NR-1)
CREATE TABLE IF NOT EXISTS public.sync_audit_logs (
    id BIGSERIAL PRIMARY KEY,
    user_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    device_id TEXT NOT NULL,
    channel TEXT NOT NULL CHECK (channel IN ('CLOUD', 'LOCAL_WIFI')),
    direction TEXT NOT NULL CHECK (direction IN ('PUSH', 'PULL', 'BIDIRECTIONAL')),
    records_count INTEGER NOT NULL DEFAULT 0,
    files_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indices para pull incremental por updated_at
CREATE INDEX IF NOT EXISTS idx_visits_updated_at ON public.scheduled_visits(updated_at);
CREATE INDEX IF NOT EXISTS idx_inspections_updated_at ON public.inspections(updated_at);
CREATE INDEX IF NOT EXISTS idx_answers_updated_at ON public.inspection_answers(updated_at);
CREATE INDEX IF NOT EXISTS idx_photos_updated_at ON public.inspection_photos(updated_at);

-- ============================================================================
-- ROW LEVEL SECURITY (RLS) — Obrigatorio para LGPD e seguranca multi-usuario
-- ============================================================================

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.checklist_blocks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.checklist_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.clients ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.scheduled_visits ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.inspections ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.inspection_answers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.inspection_photos ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.sync_audit_logs ENABLE ROW LEVEL SECURITY;

-- Profiles: usuario le o proprio perfil; ADM gerencia todos
CREATE POLICY "profiles_select_own_or_admin" ON public.profiles
    FOR SELECT USING (id = auth.uid() OR public.is_fgs_admin());
CREATE POLICY "profiles_admin_all" ON public.profiles
    FOR ALL USING (public.is_fgs_admin()) WITH CHECK (public.is_fgs_admin());

-- Checklist: usuarios ativos leem; apenas ADM edita
CREATE POLICY "blocks_select_active" ON public.checklist_blocks
    FOR SELECT USING (public.is_fgs_active_user());
CREATE POLICY "blocks_admin_write" ON public.checklist_blocks
    FOR ALL USING (public.is_fgs_admin()) WITH CHECK (public.is_fgs_admin());

CREATE POLICY "items_select_active" ON public.checklist_items
    FOR SELECT USING (public.is_fgs_active_user());
CREATE POLICY "items_admin_write" ON public.checklist_items
    FOR ALL USING (public.is_fgs_admin()) WITH CHECK (public.is_fgs_admin());

-- Clientes: usuarios ativos leem; apenas ADM escreve
CREATE POLICY "clients_select_active" ON public.clients
    FOR SELECT USING (public.is_fgs_active_user());
CREATE POLICY "clients_admin_write" ON public.clients
    FOR ALL USING (public.is_fgs_admin()) WITH CHECK (public.is_fgs_admin());

-- Visitas: ADM gerencia tudo; vistoriador ve/atualiza status das suas visitas (ou sem atribuicao)
CREATE POLICY "visits_select_scope" ON public.scheduled_visits
    FOR SELECT USING (
        public.is_fgs_admin()
        OR (
            public.is_fgs_active_user()
            AND (inspector_sync_uuid IS NULL OR inspector_sync_uuid = public.current_fgs_sync_uuid())
        )
    );
CREATE POLICY "visits_admin_all" ON public.scheduled_visits
    FOR ALL USING (public.is_fgs_admin()) WITH CHECK (public.is_fgs_admin());
CREATE POLICY "visits_inspector_update_status" ON public.scheduled_visits
    FOR UPDATE USING (
        public.is_fgs_active_user()
        AND (inspector_sync_uuid IS NULL OR inspector_sync_uuid = public.current_fgs_sync_uuid())
    )
    WITH CHECK (
        public.is_fgs_active_user()
        AND (inspector_sync_uuid IS NULL OR inspector_sync_uuid = public.current_fgs_sync_uuid())
    );

-- Inspekcoes: ADM ve/edita tudo; vistoriador cria/edita as proprias
CREATE POLICY "inspections_select_scope" ON public.inspections
    FOR SELECT USING (
        public.is_fgs_admin()
        OR (public.is_fgs_active_user() AND inspector_sync_uuid = public.current_fgs_sync_uuid())
    );
CREATE POLICY "inspections_insert_scope" ON public.inspections
    FOR INSERT WITH CHECK (
        public.is_fgs_admin()
        OR (public.is_fgs_active_user() AND inspector_sync_uuid = public.current_fgs_sync_uuid())
    );
CREATE POLICY "inspections_update_scope" ON public.inspections
    FOR UPDATE USING (
        public.is_fgs_admin()
        OR (public.is_fgs_active_user() AND inspector_sync_uuid = public.current_fgs_sync_uuid())
    )
    WITH CHECK (
        public.is_fgs_admin()
        OR (public.is_fgs_active_user() AND inspector_sync_uuid = public.current_fgs_sync_uuid())
    );

-- Respostas e fotos seguem o dono da inspecao
CREATE POLICY "answers_scope" ON public.inspection_answers
    FOR ALL USING (
        public.is_fgs_admin()
        OR EXISTS (
            SELECT 1 FROM public.inspections i
            WHERE i.sync_uuid = inspection_answers.inspection_sync_uuid
              AND i.inspector_sync_uuid = public.current_fgs_sync_uuid()
        )
    )
    WITH CHECK (
        public.is_fgs_admin()
        OR EXISTS (
            SELECT 1 FROM public.inspections i
            WHERE i.sync_uuid = inspection_answers.inspection_sync_uuid
              AND i.inspector_sync_uuid = public.current_fgs_sync_uuid()
        )
    );

CREATE POLICY "photos_scope" ON public.inspection_photos
    FOR ALL USING (
        public.is_fgs_admin()
        OR EXISTS (
            SELECT 1 FROM public.inspections i
            WHERE i.sync_uuid = inspection_photos.inspection_sync_uuid
              AND i.inspector_sync_uuid = public.current_fgs_sync_uuid()
        )
    )
    WITH CHECK (
        public.is_fgs_admin()
        OR EXISTS (
            SELECT 1 FROM public.inspections i
            WHERE i.sync_uuid = inspection_photos.inspection_sync_uuid
              AND i.inspector_sync_uuid = public.current_fgs_sync_uuid()
        )
    );

-- Auditoria: usuario ativo insere proprio log; apenas ADM consulta
CREATE POLICY "sync_logs_insert" ON public.sync_audit_logs
    FOR INSERT WITH CHECK (public.is_fgs_active_user() AND user_id = auth.uid());
CREATE POLICY "sync_logs_select_admin" ON public.sync_audit_logs
    FOR SELECT USING (public.is_fgs_admin());

-- ============================================================================
-- STORAGE PRIVADO (Fotos de evidencia e Assinaturas — NUNCA publico!)
-- ============================================================================
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'fgs-evidencias',
    'fgs-evidencias',
    FALSE,
    5242880, -- limite 5 MB por arquivo (APK comprime fotos para ~200 KB)
    ARRAY['image/jpeg', 'image/png', 'image/webp']
)
ON CONFLICT (id) DO NOTHING;

CREATE POLICY "storage_fgs_select" ON storage.objects
    FOR SELECT USING (bucket_id = 'fgs-evidencias' AND public.is_fgs_active_user());

CREATE POLICY "storage_fgs_insert" ON storage.objects
    FOR INSERT WITH CHECK (bucket_id = 'fgs-evidencias' AND public.is_fgs_active_user());

CREATE POLICY "storage_fgs_update_admin" ON storage.objects
    FOR UPDATE USING (bucket_id = 'fgs-evidencias' AND public.is_fgs_admin());

CREATE POLICY "storage_fgs_delete_admin" ON storage.objects
    FOR DELETE USING (bucket_id = 'fgs-evidencias' AND public.is_fgs_admin());
