// Edge Function: admin-create-user
// Cria um novo usuario (auth.users + public.profiles) travado no mesmo tenant_id do ADM autenticado.
// Seguranca: valida JWT do chamador e exige role = 'ADM' + tenant ativo; nunca expoe service_role ao cliente.

import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};

function jsonResponse(status: number, payload: Record<string, unknown>) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { ...corsHeaders, "Content-Type": "application/json; charset=utf-8" },
  });
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") {
    return new Response("ok", { headers: corsHeaders });
  }
  if (req.method !== "POST") {
    return jsonResponse(405, { ok: false, error: "Metodo nao permitido. Use POST." });
  }

  try {
    const supabaseUrl = Deno.env.get("SUPABASE_URL") ?? "";
    const serviceRoleKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? "";
    if (!supabaseUrl || !serviceRoleKey) {
      return jsonResponse(500, { ok: false, error: "Variaveis de ambiente do Supabase ausentes." });
    }

    const authHeader = req.headers.get("Authorization") ?? "";
    const jwt = authHeader.replace(/^Bearer\s+/i, "").trim();
    if (!jwt) {
      return jsonResponse(401, { ok: false, error: "Token de autenticacao do ADM ausente." });
    }

    const adminClient = createClient(supabaseUrl, serviceRoleKey, {
      auth: { autoRefreshToken: false, persistSession: false },
    });

    // 1. Valida quem chamou a funcao usando o JWT enviado
    const { data: callerAuth, error: callerErr } = await adminClient.auth.getUser(jwt);
    if (callerErr || !callerAuth?.user) {
      return jsonResponse(401, { ok: false, error: "Sessao do ADM invalida ou expirada." });
    }

    // 2. Confirma que o chamador e ADM ativo de um tenant ATIVO
    const { data: callerProfile, error: profErr } = await adminClient
      .from("profiles")
      .select("id, tenant_id, role, active, tenants!inner(id, active, plan_status)")
      .eq("id", callerAuth.user.id)
      .single();

    const tenantInfo = Array.isArray(callerProfile?.tenants)
      ? callerProfile.tenants[0]
      : callerProfile?.tenants;

    if (
      profErr ||
      !callerProfile ||
      !callerProfile.active ||
      callerProfile.role !== "ADM" ||
      !tenantInfo?.active ||
      tenantInfo?.plan_status !== "ATIVO"
    ) {
      return jsonResponse(403, {
        ok: false,
        error: "Acesso negado: apenas um ADM ativo pode cadastrar novos usuarios na consultoria.",
      });
    }

    // 3. Valida os dados do novo usuario
    const body = await req.json();
    const email = String(body?.email ?? "").trim().toLowerCase();
    const password = String(body?.password ?? "");
    const username = String(body?.username ?? "").trim().toLowerCase();
    const fullName = String(body?.full_name ?? "").trim();
    const role = String(body?.role ?? "VISTORIADOR").trim().toUpperCase();
    const registry = String(body?.registry ?? "").trim();

    if (!email || !email.includes("@")) {
      return jsonResponse(400, { ok: false, error: "Informe um e-mail valido." });
    }
    if (password.length < 6) {
      return jsonResponse(400, { ok: false, error: "A senha deve ter no minimo 6 caracteres." });
    }
    if (!username || !fullName) {
      return jsonResponse(400, { ok: false, error: "Informe nome completo e usuario (login)." });
    }
    if (role !== "ADM" && role !== "VISTORIADOR") {
      return jsonResponse(400, { ok: false, error: "Perfil invalido. Use ADM ou VISTORIADOR." });
    }

    // 4. Cria o usuario em auth.users ja confirmado (sem precisar de e-mail de confirmacao)
    const { data: createdAuth, error: createErr } = await adminClient.auth.admin.createUser({
      email,
      password,
      email_confirm: true,
      user_metadata: {
        full_name: fullName,
        username,
        role,
        tenant_id: callerProfile.tenant_id,
      },
    });

    if (createErr || !createdAuth?.user) {
      const msg = createErr?.message || "Nao foi possivel criar o usuario no Auth.";
      const status = /already|exists|registered/i.test(msg) ? 409 : 400;
      return jsonResponse(status, { ok: false, error: msg });
    }

    const newUserId = createdAuth.user.id;

    // 5. Insere em public.profiles travado no MESMO tenant_id do ADM chamador
    const { data: profileRow, error: insertProfErr } = await adminClient
      .from("profiles")
      .insert({
        id: newUserId,
        tenant_id: callerProfile.tenant_id,
        username,
        full_name: fullName,
        role,
        registry,
        active: true,
      })
      .select("id, tenant_id, sync_uuid, username, full_name, role")
      .single();

    if (insertProfErr) {
      // Rollback: remove o usuario recem-criado do auth.users para nao deixar registro orfao
      await adminClient.auth.admin.deleteUser(newUserId);
      return jsonResponse(400, {
        ok: false,
        error: `Falha ao criar perfil (usuario '${username}' ja existe nesta consultoria?): ${insertProfErr.message}`,
      });
    }

    return jsonResponse(200, {
      ok: true,
      user_id: newUserId,
      tenant_id: profileRow.tenant_id,
      sync_uuid: profileRow.sync_uuid,
      email,
      username: profileRow.username,
      full_name: profileRow.full_name,
      role: profileRow.role,
    });
  } catch (err) {
    return jsonResponse(500, {
      ok: false,
      error: err instanceof Error ? err.message : "Erro interno inesperado.",
    });
  }
});
