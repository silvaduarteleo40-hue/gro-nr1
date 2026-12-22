/**
 * Motor de Sincronizacao Hibrida do APK FGS GRO NR-1:
 *  - Canal C (Padrao em campo): Auto-Sync 4G/Wi-Fi com Supabase (Auth + PostgREST + Storage Privado)
 *  - Canal A (Contingencia no escritorio): Wi-Fi Local direto com o .exe via PIN de 6 digitos
 *
 * Apos confirmacao de integridade (SHA-256 / ACK), limpa automaticamente os blobs locais
 * para manter o celular sempre leve.
 */

import { nowUtcIso } from "./media";
import {
  getAll,
  getOrCreateDeviceId,
  kvSet,
  purgeSyncedCompletedInspections,
  purgeVerifiedMedia,
  putRecord,
  replaceStore,
} from "./storage";

async function buildPendingPayload() {
  const [visits, inspections, answers, sggAnswers, medias] = await Promise.all([
    getAll("scheduled_visits"),
    getAll("inspections"),
    getAll("inspection_answers"),
    getAll("inspection_sgg_answers"),
    getAll("media_blobs"),
  ]);

  const pendingVisits = visits.filter((v) => v.sync_status === "PENDING");
  const pendingInspections = inspections.filter((i) => i.sync_status !== "SYNCED");
  const pendingAnswers = answers.filter((a) => a.sync_status !== "SYNCED");
  const pendingSggAnswers = sggAnswers.filter((a) => a.sync_status !== "SYNCED");
  const pendingPhotosMeta = medias
    .filter((m) => m.file_type === "photo" && m.meta_sync_status !== "SYNCED")
    .map((m) => ({
      sync_uuid: m.sync_uuid,
      inspection_sync_uuid: m.inspection_sync_uuid,
      item_sync_uuid: m.item_sync_uuid,
      caption: m.caption || "",
      sector: m.sector || "",
      captured_at: m.captured_at || "",
      file_hash: m.file_hash || "",
      file_size: m.file_size || 0,
      storage_path: m.storage_path || "",
      origin_device_id: m.origin_device_id || "",
      updated_at: m.updated_at || nowUtcIso(),
    }));

  const pendingMediaBlobs = medias.filter((m) => !m.media_verified && m.blob);

  return {
    pendingVisits,
    pendingInspections,
    pendingAnswers,
    pendingSggAnswers,
    pendingPhotosMeta,
    pendingMediaBlobs,
  };
}

// ==================== OPCAO A: WI-FI LOCAL DIRETO COM O .EXE ====================
export async function syncViaLocalWifi({ host, port, pin, inspectorUsername = "", autoPurge = true }) {
  const cleanHost = (host || "").trim();
  const cleanPort = String(port || "8765").trim();
  const cleanPin = (pin || "").trim();
  if (!cleanHost || !cleanPin) {
    throw new Error("Informe o IP do PC e o PIN de 6 digitos gerado pelo programa no escritorio.");
  }

  const baseUrl = `http://${cleanHost}:${cleanPort}`;
  const deviceId = await getOrCreateDeviceId();
  const authHeaders = {
    "X-FGS-PIN": cleanPin,
    "X-Device-Id": deviceId,
  };

  // 1. Ping para confirmar pareamento e PIN
  const pingRes = await fetch(`${baseUrl}/api/sync/ping`, { headers: authHeaders });
  if (!pingRes.ok) {
    throw new Error(pingRes.status === 401 ? "PIN incorreto ou expirado no PC." : `Erro HTTP ${pingRes.status} no PC.`);
  }

  // 2. Push de vistorias, respostas, auditoria SGG e metadados pendentes
  const { pendingVisits, pendingInspections, pendingAnswers, pendingSggAnswers, pendingPhotosMeta, pendingMediaBlobs } =
    await buildPendingPayload();

  let pushedRecords = 0;
  if (
    pendingVisits.length ||
    pendingInspections.length ||
    pendingAnswers.length ||
    pendingSggAnswers.length ||
    pendingPhotosMeta.length
  ) {
    const pushRes = await fetch(`${baseUrl}/api/sync/push`, {
      method: "POST",
      headers: { ...authHeaders, "Content-Type": "application/json" },
      body: JSON.stringify({
        scheduled_visits: pendingVisits,
        inspections: pendingInspections,
        inspection_answers: pendingAnswers,
        inspection_sgg_answers: pendingSggAnswers,
        inspection_photos: pendingPhotosMeta,
      }),
    });
    const pushBody = await pushRes.json();
    if (!pushRes.ok || !pushBody.ok) {
      throw new Error(pushBody.error || "Falha ao enviar vistorias ao PC.");
    }
    pushedRecords = pushBody.applied || 0;

    const now = nowUtcIso();
    const confirmed = pushBody.confirmed || {};
    for (const v of pendingVisits) {
      if ((confirmed.scheduled_visits || []).includes(v.sync_uuid)) {
        await putRecord("scheduled_visits", { ...v, sync_status: "SYNCED", synced_at: now });
      }
    }
    for (const i of pendingInspections) {
      if ((confirmed.inspections || []).includes(i.sync_uuid)) {
        await putRecord("inspections", { ...i, sync_status: "SYNCED", synced_at: now });
      }
    }
    for (const a of pendingAnswers) {
      if ((confirmed.inspection_answers || []).includes(a.sync_uuid)) {
        await putRecord("inspection_answers", { ...a, sync_status: "SYNCED", synced_at: now });
      }
    }
    for (const sa of pendingSggAnswers) {
      if ((confirmed.inspection_sgg_answers || []).includes(sa.sync_uuid)) {
        await putRecord("inspection_sgg_answers", { ...sa, sync_status: "SYNCED", synced_at: now });
      }
    }
    for (const m of pendingMediaBlobs) {
      if ((confirmed.inspection_photos || []).includes(m.sync_uuid)) {
        await putRecord("media_blobs", { ...m, meta_sync_status: "SYNCED" });
      }
    }
  }

  // 3. Upload binario de fotos e assinaturas com verificacao SHA-256
  let verifiedFiles = 0;
  for (const media of pendingMediaBlobs) {
    const uploadRes = await fetch(`${baseUrl}/api/sync/upload-media`, {
      method: "POST",
      headers: {
        ...authHeaders,
        "Content-Type": media.blob.type || "application/octet-stream",
        "X-File-Type": media.file_type || "photo",
        "X-Sync-Uuid": media.file_type === "photo" ? media.sync_uuid : media.inspection_sync_uuid,
        "X-Expected-Sha256": media.file_hash || "",
        "X-Filename": media.filename || `${media.sync_uuid}.jpg`,
      },
      body: media.blob,
    });
    const uploadBody = await uploadRes.json();
    if (!uploadRes.ok || !uploadBody.verified) {
      throw new Error(uploadBody.error || `Falha na validacao SHA-256 da midia ${media.filename}.`);
    }
    await putRecord("media_blobs", {
      ...media,
      media_verified: true,
      meta_sync_status: "SYNCED",
      synced_at: nowUtcIso(),
    });
    verifiedFiles += 1;
  }

  // 4. Pull do pacote enxuto de campo (apenas checklists ativos + visitas abertas)
  const q = inspectorUsername ? `?inspector=${encodeURIComponent(inspectorUsername)}` : "";
  const pullRes = await fetch(`${baseUrl}/api/sync/pull${q}`, { headers: authHeaders });
  const pullBody = await pullRes.json();
  if (!pullRes.ok || !pullBody.ok || !pullBody.package) {
    throw new Error(pullBody.error || "Falha ao baixar pacote de visitas do PC.");
  }

  const pkg = pullBody.package;
  await replaceStore("checklist_blocks", pkg.checklist_blocks || []);
  await replaceStore("checklist_items", pkg.checklist_items || []);
  await replaceStore("client_sgg_actions", pkg.client_sgg_actions || []);
  await replaceStore(
    "scheduled_visits",
    (pkg.scheduled_visits || []).map((v) => ({ ...v, sync_status: "SYNCED" }))
  );
  if (pkg.company) await kvSet("company", pkg.company);

  // 5. Limpeza segura no celular (somente o que foi confirmado!)
  let freedBytes = 0;
  let removedCompleted = 0;
  if (autoPurge) {
    const purgeRes = await purgeVerifiedMedia();
    freedBytes = purgeRes.freedBytes;
    removedCompleted = await purgeSyncedCompletedInspections();
  }

  await kvSet("last_sync_at", nowUtcIso());
  await kvSet("last_sync_channel", "WI-FI LOCAL");

  return {
    channel: "LOCAL_WIFI",
    pushedRecords,
    verifiedFiles,
    visitsLoaded: (pkg.scheduled_visits || []).length,
    checklistLoaded: (pkg.checklist_items || []).length,
    freedBytes,
    removedCompleted,
  };
}

// ==================== OPCAO C: NUVEM SUPABASE (AUTO-SYNC 4G) ====================
export async function signInSupabase({ cloudUrl, anonKey, email, password }) {
  const base = (cloudUrl || "").trim().replace(/\/+$/, "");
  const res = await fetch(`${base}/auth/v1/token?grant_type=password`, {
    method: "POST",
    headers: {
      apikey: anonKey.trim(),
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ email: email.trim(), password }),
  });
  const body = await res.json();
  if (!res.ok || !body.access_token) {
    throw new Error(body.error_description || body.msg || "Falha no login do Supabase.");
  }
  return {
    accessToken: body.access_token,
    userEmail: body.user?.email || email.trim(),
    userId: body.user?.id || "",
  };
}

async function supabaseJson(base, anonKey, accessToken, path, { method = "GET", body = null, extraHeaders = {} } = {}) {
  const res = await fetch(`${base}${path}`, {
    method,
    headers: {
      apikey: anonKey,
      Authorization: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
      ...extraHeaders,
    },
    body: body !== null ? JSON.stringify(body) : undefined,
  });
  const text = await res.text();
  if (!res.ok) {
    throw new Error(`Supabase HTTP ${res.status} (${path}): ${text.slice(0, 200)}`);
  }
  return text.trim() ? JSON.parse(text) : [];
}

export async function syncViaSupabaseCloud({ cloudUrl, anonKey, accessToken, autoPurge = true }) {
  if (!navigator.onLine) {
    throw new Error("Sem sinal de internet (4G/Wi-Fi). Os dados permanecem salvos offline.");
  }
  if (!cloudUrl || !anonKey || !accessToken) {
    throw new Error("Configure e entre na conta Supabase antes de sincronizar pela nuvem.");
  }

  const base = cloudUrl.trim().replace(/\/+$/, "");
  const key = anonKey.trim();

  // Descobre tenant_id e sync_uuid do usuario autenticado (Multi-Tenant)
  const profs = await supabaseJson(base, key, accessToken, "/rest/v1/profiles?select=tenant_id,sync_uuid&limit=1");
  const tenantId = Array.isArray(profs) && profs[0]?.tenant_id ? profs[0].tenant_id : "";
  const profileSyncUuid = Array.isArray(profs) && profs[0]?.sync_uuid ? profs[0].sync_uuid : null;
  if (!tenantId) {
    throw new Error("Usuario sem perfil/tenant ativo em public.profiles (ou consultoria suspensa).");
  }

  const { pendingVisits, pendingInspections, pendingAnswers, pendingMediaBlobs } = await buildPendingPayload();

  let pushedRecords = 0;
  let verifiedFiles = 0;
  const now = nowUtcIso();

  // 1. Upload de midias primeiro para Storage privado multi-tenant (gro-evidencias/{tenant_id}/...)
  const uploadedPhotoRows = [];
  for (const media of pendingMediaBlobs) {
    const folder = media.file_type === "photo" ? "fotos" : "assinaturas";
    const ext = media.file_type === "photo" ? "jpg" : "png";
    const storagePath = `${tenantId}/${folder}/${media.inspection_sync_uuid}/${media.sync_uuid}.${ext}`;

    const upRes = await fetch(`${base}/storage/v1/object/gro-evidencias/${storagePath}`, {
      method: "POST",
      headers: {
        apikey: key,
        Authorization: `Bearer ${accessToken}`,
        "Content-Type": media.blob.type || (ext === "png" ? "image/png" : "image/jpeg"),
        "x-upsert": "true",
      },
      body: media.blob,
    });
    if (!upRes.ok) {
      const errTxt = await upRes.text();
      throw new Error(`Falha ao subir evidencia no Storage: ${errTxt.slice(0, 180)}`);
    }

    await putRecord("media_blobs", {
      ...media,
      storage_path: storagePath,
      media_verified: true,
      synced_at: now,
    });
    verifiedFiles += 1;

    if (media.file_type === "photo") {
      uploadedPhotoRows.push({
        sync_uuid: media.sync_uuid,
        tenant_id: tenantId,
        inspection_sync_uuid: media.inspection_sync_uuid,
        item_sync_uuid: media.item_sync_uuid,
        storage_path: storagePath,
        file_hash: media.file_hash || "",
        file_size: media.file_size || 0,
        caption: media.caption || "",
        sector: media.sector || "",
        captured_at: media.captured_at || "",
        origin_device_id: media.origin_device_id || "",
        updated_at: media.updated_at || now,
      });
    }
  }

  // 2. Push de visitas, inspecoes, respostas e metadados de fotos via PostgREST upsert (com tenant_id)
  const upsertHeader = { Prefer: "resolution=merge-duplicates,return=minimal" };

  if (pendingVisits.length) {
    await supabaseJson(base, key, accessToken, "/rest/v1/scheduled_visits?on_conflict=sync_uuid", {
      method: "POST",
      extraHeaders: upsertHeader,
      body: pendingVisits.map((v) => ({
        sync_uuid: v.sync_uuid,
        tenant_id: tenantId,
        client_name: v.client_name,
        client_cnpj: v.client_cnpj || "",
        contact_name: v.contact_name || "",
        contact_info: v.contact_info || "",
        visit_date: v.visit_date,
        visit_type: v.visit_type || "PROGRAMADA",
        inspector_sync_uuid: v.inspector_sync_uuid || profileSyncUuid,
        status: v.status,
        notes: v.notes || "",
        updated_at: v.updated_at || now,
      })),
    });
    for (const v of pendingVisits) {
      await putRecord("scheduled_visits", { ...v, sync_status: "SYNCED", synced_at: now });
    }
    pushedRecords += pendingVisits.length;
  }

  if (pendingInspections.length) {
    await supabaseJson(base, key, accessToken, "/rest/v1/inspections?on_conflict=sync_uuid", {
      method: "POST",
      extraHeaders: upsertHeader,
      body: pendingInspections.map((i) => ({
        sync_uuid: i.sync_uuid,
        tenant_id: tenantId,
        visit_sync_uuid: i.visit_sync_uuid || null,
        client_name: i.client_name,
        client_cnpj: i.client_cnpj || "",
        unit_sector: i.unit_sector || "",
        companion_name: i.companion_name || "",
        visit_date: i.visit_date,
        date_locked: Boolean(i.date_locked),
        scope_notes: i.scope_notes || "",
        inspector_sync_uuid: i.inspector_sync_uuid || profileSyncUuid,
        inspector_username: i.inspector_username || "",
        status: i.status,
        inspector_sig_name: i.inspector_sig_name || "",
        inspector_sig_role: i.inspector_sig_role || "",
        inspector_sig_doc: i.inspector_sig_doc || "",
        inspector_signed_at: i.inspector_signed_at || "",
        inspector_sig_hash: i.inspector_sig_hash || "",
        client_sig_name: i.client_sig_name || "",
        client_sig_role: i.client_sig_role || "",
        client_sig_doc: i.client_sig_doc || "",
        client_signed_at: i.client_signed_at || "",
        client_sig_hash: i.client_sig_hash || "",
        return_visit_date: i.return_visit_date || "",
        origin_device_id: i.origin_device_id || "",
        updated_at: i.updated_at || now,
      })),
    });
    for (const i of pendingInspections) {
      await putRecord("inspections", { ...i, sync_status: "SYNCED", synced_at: now });
    }
    pushedRecords += pendingInspections.length;
  }

  if (pendingAnswers.length) {
    await supabaseJson(base, key, accessToken, "/rest/v1/inspection_answers?on_conflict=sync_uuid", {
      method: "POST",
      extraHeaders: upsertHeader,
      body: pendingAnswers.map((a) => ({
        sync_uuid: a.sync_uuid,
        tenant_id: tenantId,
        inspection_sync_uuid: a.inspection_sync_uuid,
        item_sync_uuid: a.item_sync_uuid,
        status: a.status,
        observation: a.observation || "",
        action_description: a.action_description || "",
        action_responsible: a.action_responsible || "",
        action_deadline: a.action_deadline || "",
        action_status: a.action_status || "PENDENTE",
        action_completed_at: a.action_completed_at || "",
        answered_at: a.answered_at || "",
        origin_device_id: a.origin_device_id || "",
        updated_at: a.updated_at || now,
      })),
    });
    for (const a of pendingAnswers) {
      await putRecord("inspection_answers", { ...a, sync_status: "SYNCED", synced_at: now });
    }
    pushedRecords += pendingAnswers.length;
  }

  if (uploadedPhotoRows.length) {
    await supabaseJson(base, key, accessToken, "/rest/v1/inspection_photos?on_conflict=sync_uuid", {
      method: "POST",
      extraHeaders: upsertHeader,
      body: uploadedPhotoRows,
    });
    pushedRecords += uploadedPhotoRows.length;
  }

  // 3. Pull enxuto (somente checklists ativos + visitas abertas)
  const [blocks, items, visits] = await Promise.all([
    supabaseJson(base, key, accessToken, "/rest/v1/checklist_blocks?active=eq.true&order=sort_order.asc"),
    supabaseJson(base, key, accessToken, "/rest/v1/checklist_items?active=eq.true&order=sort_order.asc"),
    supabaseJson(
      base,
      key,
      accessToken,
      "/rest/v1/scheduled_visits?status=in.(AGENDADA,EM_ANDAMENTO)&order=visit_date.asc"
    ),
  ]);

  await replaceStore("checklist_blocks", blocks);
  await replaceStore("checklist_items", items);
  await replaceStore(
    "scheduled_visits",
    visits.map((v) => ({ ...v, sync_status: "SYNCED" }))
  );

  // 4. Limpeza segura no celular
  let freedBytes = 0;
  let removedCompleted = 0;
  if (autoPurge) {
    const purgeRes = await purgeVerifiedMedia();
    freedBytes = purgeRes.freedBytes;
    removedCompleted = await purgeSyncedCompletedInspections();
  }

  await kvSet("last_sync_at", now);
  await kvSet("last_sync_channel", "NUVEM 4G (SUPABASE)");

  return {
    channel: "CLOUD",
    pushedRecords,
    verifiedFiles,
    visitsLoaded: visits.length,
    checklistLoaded: items.length,
    freedBytes,
    removedCompleted,
  };
}
