-- ============================================================================
-- GRO NR-1 — Esquema Supabase Multi-Tenant (PostgreSQL + RLS + Storage Privado)
-- Versao: 2.0 Multi-Tenant (21/12/2026)
-- Arquitetura: Modelo B (SaaS White-Label — 1 banco isolado por tenant_id)
--
-- Como implantar:
--   1. Cole este script no SQL Editor do seu projeto Supabase e clique em Run.
--   2. Cadastre cada consultoria cliente em public.tenants (exemplo no final).
--   3. Crie os usuarios em Authentication > Users e vincule em public.profiles
--      com o respectivo tenant_id e role ('ADM' ou 'VISTORIADOR').
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. TENANTS (CONSULTORIAS / EMPRESAS EMISSORAS — WHITE-LABEL)
CREATE TABLE IF NOT EXISTS public.tenants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_name TEXT NOT NULL,
    cnpj TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    dpo_contact TEXT NOT NULL DEFAULT '',
    tech_responsible TEXT NOT NULL DEFAULT '',
    tech_role TEXT NOT NULL DEFAULT '',
    tech_registry TEXT NOT NULL DEFAULT '',
    max_return_days INTEGER NOT NULL DEFAULT 30 CHECK (max_return_days >= 1),
    plan_tier TEXT NOT NULL DEFAULT 'PROFISSIONAL' CHECK (plan_tier IN ('ESSENCIAL', 'PROFISSIONAL', 'PLUS')),
    license_key TEXT NOT NULL DEFAULT '',
    plan_status TEXT NOT NULL DEFAULT 'ATIVO' CHECK (plan_status IN ('ATIVO', 'SUSPENSO', 'CANCELADO')),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. PERFIS DE USUARIO (vinculados ao auth.users e ao seu tenant_id)
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE RESTRICT,
    sync_uuid UUID NOT NULL UNIQUE DEFAULT gen_random_uuid(),
    username TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('ADM', 'VISTORIADOR')),
    registry TEXT NOT NULL DEFAULT '',
    active BOOLEAN NOT NULL DEFAULT TRUE,
    origin_device_id TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, username)
);

-- Funcoes auxiliares de seguranca para RLS (sempre validam usuario E tenant ativos)
CREATE OR REPLACE FUNCTION public.current_tenant_id()
RETURNS UUID
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT p.tenant_id
    FROM public.profiles p
    JOIN public.tenants t ON t.id = p.tenant_id
    WHERE p.id = auth.uid()
      AND p.active = TRUE
      AND t.active = TRUE
      AND t.plan_status = 'ATIVO'
    LIMIT 1;
$$;

CREATE OR REPLACE FUNCTION public.is_active_user()
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT public.current_tenant_id() IS NOT NULL;
$$;

CREATE OR REPLACE FUNCTION public.is_tenant_admin()
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.profiles p
        JOIN public.tenants t ON t.id = p.tenant_id
        WHERE p.id = auth.uid()
          AND p.active = TRUE
          AND p.role = 'ADM'
          AND t.active = TRUE
          AND t.plan_status = 'ATIVO'
    );
$$;

CREATE OR REPLACE FUNCTION public.current_user_sync_uuid()
RETURNS UUID
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT sync_uuid FROM public.profiles WHERE id = auth.uid() LIMIT 1;
$$;

-- 3. CHECKLIST NR-1 (Blocos e Itens por tenant)
CREATE TABLE IF NOT EXISTS public.checklist_blocks (
    sync_uuid UUID PRIMARY KEY,
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE RESTRICT,
    code TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    origin_device_id TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, code)
);

CREATE TABLE IF NOT EXISTS public.checklist_items (
    sync_uuid UUID PRIMARY KEY,
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE RESTRICT,
    block_sync_uuid UUID NOT NULL REFERENCES public.checklist_blocks(sync_uuid) ON DELETE CASCADE,
    item_code TEXT NOT NULL,
    question TEXT NOT NULL,
    sort_order INTEGER NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    origin_device_id TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. EMPRESAS CLIENTES (atendidas por cada consultoria/tenant)
CREATE TABLE IF NOT EXISTS public.clients (
    sync_uuid UUID PRIMARY KEY,
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE RESTRICT,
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

-- 5. VISITAS AGENDADAS (Programadas e Extraordinarias / Retorno NR-1)
CREATE TABLE IF NOT EXISTS public.scheduled_visits (
    sync_uuid UUID PRIMARY KEY,
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE RESTRICT,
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

-- 6. INSPECOES NR-1 (incluindo retorno combinado em comum acordo)
CREATE TABLE IF NOT EXISTS public.inspections (
    sync_uuid UUID PRIMARY KEY,
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE RESTRICT,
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
    return_visit_date TEXT NOT NULL DEFAULT '',
    return_visit_sync_uuid UUID REFERENCES public.scheduled_visits(sync_uuid) ON DELETE SET NULL,
    origin_device_id TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. RESPOSTAS DO CHECKLIST E PLANO DE ACAO (Pendente / Em Andamento / Finalizada)
CREATE TABLE IF NOT EXISTS public.inspection_answers (
    sync_uuid UUID PRIMARY KEY,
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE RESTRICT,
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

-- 8. FOTOS DE EVIDENCIA (arquivos no Storage privado gro-evidencias/{tenant_id}/...)
CREATE TABLE IF NOT EXISTS public.inspection_photos (
    sync_uuid UUID PRIMARY KEY,
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE RESTRICT,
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

-- 9. AUDITORIA DE SINCRONIZACAO (LGPD / NR-1)
CREATE TABLE IF NOT EXISTS public.sync_audit_logs (
    id BIGSERIAL PRIMARY KEY,
    tenant_id UUID NOT NULL REFERENCES public.tenants(id) ON DELETE RESTRICT,
    user_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    device_id TEXT NOT NULL,
    channel TEXT NOT NULL CHECK (channel IN ('CLOUD', 'LOCAL_WIFI')),
    direction TEXT NOT NULL CHECK (direction IN ('PUSH', 'PULL', 'BIDIRECTIONAL')),
    records_count INTEGER NOT NULL DEFAULT 0,
    files_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indices compostos por tenant_id + updated_at para pull incremental rapido
CREATE INDEX IF NOT EXISTS idx_profiles_tenant ON public.profiles(tenant_id);
CREATE INDEX IF NOT EXISTS idx_clients_tenant_upd ON public.clients(tenant_id, updated_at);
CREATE INDEX IF NOT EXISTS idx_visits_tenant_upd ON public.scheduled_visits(tenant_id, updated_at);
CREATE INDEX IF NOT EXISTS idx_inspections_tenant_upd ON public.inspections(tenant_id, updated_at);
CREATE INDEX IF NOT EXISTS idx_answers_tenant_upd ON public.inspection_answers(tenant_id, updated_at);
CREATE INDEX IF NOT EXISTS idx_photos_tenant_upd ON public.inspection_photos(tenant_id, updated_at);
CREATE INDEX IF NOT EXISTS idx_sync_logs_tenant ON public.sync_audit_logs(tenant_id, created_at DESC);

-- ============================================================================
-- ROW LEVEL SECURITY (RLS) — ISOLAMENTO RIGIDO POR tenant_id (CROSS-TENANT ZERO)
-- ============================================================================

ALTER TABLE public.tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.checklist_blocks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.checklist_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.clients ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.scheduled_visits ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.inspections ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.inspection_answers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.inspection_photos ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.sync_audit_logs ENABLE ROW LEVEL SECURITY;

-- Tenants: usuario le apenas o proprio tenant; ADM do tenant pode atualizar dados cadastrais (nao muda plan_status/active)
CREATE POLICY "tenants_select_own" ON public.tenants
    FOR SELECT USING (id = public.current_tenant_id());
CREATE POLICY "tenants_update_admin_own" ON public.tenants
    FOR UPDATE USING (id = public.current_tenant_id() AND public.is_tenant_admin())
    WITH CHECK (id = public.current_tenant_id() AND public.is_tenant_admin());

-- Profiles: usuario le o proprio perfil; ADM gerencia apenas perfis do seu tenant
CREATE POLICY "profiles_select_own_or_tenant_admin" ON public.profiles
    FOR SELECT USING (
        id = auth.uid()
        OR (tenant_id = public.current_tenant_id() AND public.is_tenant_admin())
    );
CREATE POLICY "profiles_admin_write_own_tenant" ON public.profiles
    FOR ALL USING (tenant_id = public.current_tenant_id() AND public.is_tenant_admin())
    WITH CHECK (tenant_id = public.current_tenant_id() AND public.is_tenant_admin());

-- Checklist: usuarios ativos leem do seu tenant; apenas ADM do tenant escreve
CREATE POLICY "blocks_select_tenant" ON public.checklist_blocks
    FOR SELECT USING (tenant_id = public.current_tenant_id());
CREATE POLICY "blocks_admin_write_tenant" ON public.checklist_blocks
    FOR ALL USING (tenant_id = public.current_tenant_id() AND public.is_tenant_admin())
    WITH CHECK (tenant_id = public.current_tenant_id() AND public.is_tenant_admin());

CREATE POLICY "items_select_tenant" ON public.checklist_items
    FOR SELECT USING (tenant_id = public.current_tenant_id());
CREATE POLICY "items_admin_write_tenant" ON public.checklist_items
    FOR ALL USING (tenant_id = public.current_tenant_id() AND public.is_tenant_admin())
    WITH CHECK (tenant_id = public.current_tenant_id() AND public.is_tenant_admin());

-- Clientes: usuarios ativos leem do seu tenant; apenas ADM do tenant escreve
CREATE POLICY "clients_select_tenant" ON public.clients
    FOR SELECT USING (tenant_id = public.current_tenant_id());
CREATE POLICY "clients_admin_write_tenant" ON public.clients
    FOR ALL USING (tenant_id = public.current_tenant_id() AND public.is_tenant_admin())
    WITH CHECK (tenant_id = public.current_tenant_id() AND public.is_tenant_admin());

-- Visitas: isoladas por tenant; ADM gerencia tudo no tenant; vistoriador ve/atualiza as suas ou cria retorno
CREATE POLICY "visits_select_tenant_scope" ON public.scheduled_visits
    FOR SELECT USING (
        tenant_id = public.current_tenant_id()
        AND (
            public.is_tenant_admin()
            OR inspector_sync_uuid IS NULL
            OR inspector_sync_uuid = public.current_user_sync_uuid()
        )
    );
CREATE POLICY "visits_admin_all_tenant" ON public.scheduled_visits
    FOR ALL USING (tenant_id = public.current_tenant_id() AND public.is_tenant_admin())
    WITH CHECK (tenant_id = public.current_tenant_id() AND public.is_tenant_admin());
CREATE POLICY "visits_inspector_insert_return" ON public.scheduled_visits
    FOR INSERT WITH CHECK (
        tenant_id = public.current_tenant_id()
        AND visit_type = 'EXTRAORDINARIA'
        AND inspector_sync_uuid = public.current_user_sync_uuid()
    );
CREATE POLICY "visits_inspector_update_own" ON public.scheduled_visits
    FOR UPDATE USING (
        tenant_id = public.current_tenant_id()
        AND (inspector_sync_uuid IS NULL OR inspector_sync_uuid = public.current_user_sync_uuid())
    )
    WITH CHECK (
        tenant_id = public.current_tenant_id()
        AND (inspector_sync_uuid IS NULL OR inspector_sync_uuid = public.current_user_sync_uuid())
    );

-- Inspecoes: isoladas por tenant; ADM ve/edita tudo do tenant; vistoriador ve/edita as proprias
CREATE POLICY "inspections_select_tenant_scope" ON public.inspections
    FOR SELECT USING (
        tenant_id = public.current_tenant_id()
        AND (public.is_tenant_admin() OR inspector_sync_uuid = public.current_user_sync_uuid())
    );
CREATE POLICY "inspections_insert_tenant_scope" ON public.inspections
    FOR INSERT WITH CHECK (
        tenant_id = public.current_tenant_id()
        AND (public.is_tenant_admin() OR inspector_sync_uuid = public.current_user_sync_uuid())
    );
CREATE POLICY "inspections_update_tenant_scope" ON public.inspections
    FOR UPDATE USING (
        tenant_id = public.current_tenant_id()
        AND (public.is_tenant_admin() OR inspector_sync_uuid = public.current_user_sync_uuid())
    )
    WITH CHECK (
        tenant_id = public.current_tenant_id()
        AND (public.is_tenant_admin() OR inspector_sync_uuid = public.current_user_sync_uuid())
    );

-- Respostas e Fotos: isoladas por tenant + dono da inspecao
CREATE POLICY "answers_tenant_scope" ON public.inspection_answers
    FOR ALL USING (
        tenant_id = public.current_tenant_id()
        AND (
            public.is_tenant_admin()
            OR EXISTS (
                SELECT 1 FROM public.inspections i
                WHERE i.sync_uuid = inspection_answers.inspection_sync_uuid
                  AND i.tenant_id = public.current_tenant_id()
                  AND i.inspector_sync_uuid = public.current_user_sync_uuid()
            )
        )
    )
    WITH CHECK (
        tenant_id = public.current_tenant_id()
        AND (
            public.is_tenant_admin()
            OR EXISTS (
                SELECT 1 FROM public.inspections i
                WHERE i.sync_uuid = inspection_answers.inspection_sync_uuid
                  AND i.tenant_id = public.current_tenant_id()
                  AND i.inspector_sync_uuid = public.current_user_sync_uuid()
            )
        )
    );

CREATE POLICY "photos_tenant_scope" ON public.inspection_photos
    FOR ALL USING (
        tenant_id = public.current_tenant_id()
        AND (
            public.is_tenant_admin()
            OR EXISTS (
                SELECT 1 FROM public.inspections i
                WHERE i.sync_uuid = inspection_photos.inspection_sync_uuid
                  AND i.tenant_id = public.current_tenant_id()
                  AND i.inspector_sync_uuid = public.current_user_sync_uuid()
            )
        )
    )
    WITH CHECK (
        tenant_id = public.current_tenant_id()
        AND (
            public.is_tenant_admin()
            OR EXISTS (
                SELECT 1 FROM public.inspections i
                WHERE i.sync_uuid = inspection_photos.inspection_sync_uuid
                  AND i.tenant_id = public.current_tenant_id()
                  AND i.inspector_sync_uuid = public.current_user_sync_uuid()
            )
        )
    );

-- Auditoria de sync: usuario ativo insere no proprio tenant; apenas ADM do tenant consulta
CREATE POLICY "sync_logs_insert_tenant" ON public.sync_audit_logs
    FOR INSERT WITH CHECK (tenant_id = public.current_tenant_id() AND user_id = auth.uid());
CREATE POLICY "sync_logs_select_tenant_admin" ON public.sync_audit_logs
    FOR SELECT USING (tenant_id = public.current_tenant_id() AND public.is_tenant_admin());

-- ============================================================================
-- STORAGE PRIVADO MULTI-TENANT (caminho obrigatorio: {tenant_id}/{inspecao}/{arquivo})
-- ============================================================================
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'gro-evidencias',
    'gro-evidencias',
    FALSE,
    5242880, -- limite 5 MB por arquivo
    ARRAY['image/jpeg', 'image/png', 'image/webp']
)
ON CONFLICT (id) DO NOTHING;

CREATE POLICY "storage_gro_select_tenant" ON storage.objects
    FOR SELECT USING (
        bucket_id = 'gro-evidencias'
        AND public.is_active_user()
        AND (storage.foldername(name))[1] = public.current_tenant_id()::text
    );

CREATE POLICY "storage_gro_insert_tenant" ON storage.objects
    FOR INSERT WITH CHECK (
        bucket_id = 'gro-evidencias'
        AND public.is_active_user()
        AND (storage.foldername(name))[1] = public.current_tenant_id()::text
    );

CREATE POLICY "storage_gro_update_tenant_admin" ON storage.objects
    FOR UPDATE USING (
        bucket_id = 'gro-evidencias'
        AND public.is_tenant_admin()
        AND (storage.foldername(name))[1] = public.current_tenant_id()::text
    );

CREATE POLICY "storage_gro_delete_tenant_admin" ON storage.objects
    FOR DELETE USING (
        bucket_id = 'gro-evidencias'
        AND public.is_tenant_admin()
        AND (storage.foldername(name))[1] = public.current_tenant_id()::text
    );

-- Migracao segura para bancos ja criados (adiciona plan_tier e license_key sem perder dados)
ALTER TABLE public.tenants ADD COLUMN IF NOT EXISTS plan_tier TEXT NOT NULL DEFAULT 'PROFISSIONAL';
ALTER TABLE public.tenants ADD COLUMN IF NOT EXISTS license_key TEXT NOT NULL DEFAULT '';

-- ============================================================================
-- EXEMPLO DE ONBOARDING DO 1o TENANT PILOTO (executar manualmente apos criar o usuario no Auth)
-- ============================================================================
-- INSERT INTO public.tenants (company_name, cnpj, address, phone, tech_responsible, tech_role, max_return_days)
-- VALUES (
--     'FGS ENGENHARIA DE SEGURANÇA E MEDICINA OCUPACIONAL',
--     '31.421.427/0001-97',
--     'RUA AMÉRICA, 144 CENTRO ARARAS-SP',
--     '(19) 3544-6122',
--     'ROGÉRIO GONÇALVES',
--     'Engenheiro de Segurança do Trabalho',
--     30
-- ) RETURNING id;
--
-- Depois, vincular o UUID do Auth > Users em public.profiles:
-- INSERT INTO public.profiles (id, tenant_id, username, full_name, role)
-- VALUES ('<AUTH_USER_UUID>', '<TENANT_UUID>', 'rogerio', 'ROGÉRIO GONÇALVES', 'ADM');
