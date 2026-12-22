/**
 * Banco offline-first em IndexedDB para o coletor enxuto FGS GRO NR-1.
 *
 * Stores:
 *  - kv: configuracoes (device_id, perfil, pareamento Wi-Fi, URL Supabase, ultimo sync)
 *  - checklist_blocks: blocos ativos NR-1
 *  - checklist_items: itens ativos NR-1
 *  - scheduled_visits: apenas visitas pendentes/em andamento
 *  - inspections: vistorias criadas/em andamento em campo
 *  - inspection_answers: respostas do checklist (key: sync_uuid)
 *  - media_blobs: fotos comprimidas e assinaturas pendentes de envio (apagadas apos ACK SHA-256!)
 */

import { newUuid } from "./media";

const DB_NAME = "fgs_gro_nr1_mobile_db";
const DB_VERSION = 2;

const STORES = [
  "kv",
  "checklist_blocks",
  "checklist_items",
  "client_sgg_actions",
  "scheduled_visits",
  "inspections",
  "inspection_answers",
  "inspection_sgg_answers",
  "media_blobs",
];

let dbPromise = null;

function openDb() {
  if (dbPromise) return dbPromise;
  dbPromise = new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      for (const name of STORES) {
        if (!db.objectStoreNames.contains(name)) {
          const keyPath = name === "kv" ? "key" : "sync_uuid";
          db.createObjectStore(name, { keyPath });
        }
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  return dbPromise;
}

async function runTx(storeName, mode, fn) {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, mode);
    const store = tx.objectStore(storeName);
    const result = fn(store);
    tx.oncomplete = () => resolve(result?._resolvedValue ?? result?.result);
    tx.onerror = () => reject(tx.error);
  });
}

export async function kvGet(key, fallback = null) {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction("kv", "readonly");
    const req = tx.objectStore("kv").get(key);
    req.onsuccess = () => resolve(req.result ? req.result.value : fallback);
    req.onerror = () => reject(req.error);
  });
}

export async function kvSet(key, value) {
  await runTx("kv", "readwrite", (s) => s.put({ key, value }));
}

export async function getOrCreateDeviceId() {
  let id = await kvGet("device_id");
  if (!id) {
    id = `APK-${newUuid()}`;
    await kvSet("device_id", id);
  }
  return id;
}

export async function getAll(storeName) {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, "readonly");
    const req = tx.objectStore(storeName).getAll();
    req.onsuccess = () => resolve(req.result || []);
    req.onerror = () => reject(req.error);
  });
}

export async function putRecord(storeName, record) {
  await runTx(storeName, "readwrite", (s) => s.put(record));
}

export async function deleteRecord(storeName, syncUuid) {
  await runTx(storeName, "readwrite", (s) => s.delete(syncUuid));
}

export async function replaceStore(storeName, records) {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, "readwrite");
    const store = tx.objectStore(storeName);
    store.clear();
    for (const r of records) {
      if (r && r.sync_uuid) store.put(r);
    }
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

/**
 * Calcula quantos bytes de fotos/assinaturas ainda estao ocupando espaco no celular.
 */
export async function getLocalStorageStats() {
  const [visits, inspections, answers, sggAnswers, medias] = await Promise.all([
    getAll("scheduled_visits"),
    getAll("inspections"),
    getAll("inspection_answers"),
    getAll("inspection_sgg_answers"),
    getAll("media_blobs"),
  ]);

  const pendingInspections = inspections.filter((i) => i.sync_status !== "SYNCED").length;
  const pendingAnswers = answers.filter((a) => a.sync_status !== "SYNCED").length;
  const pendingSggAnswers = sggAnswers.filter((a) => a.sync_status !== "SYNCED").length;
  const pendingMedias = medias.filter((m) => !m.media_verified).length;
  const verifiedMedias = medias.filter((m) => m.media_verified).length;
  const totalMediaBytes = medias.reduce((acc, m) => acc + (m.file_size || m.blob?.size || 0), 0);

  return {
    visitsCount: visits.length,
    inspectionsCount: inspections.length,
    pendingTotal: pendingInspections + pendingAnswers + pendingSggAnswers + pendingMedias,
    pendingMedias,
    verifiedMedias,
    totalMediaBytes,
  };
}

/**
 * Limpeza segura: apaga do celular SOMENTE midias cuja integridade SHA-256
 * ja foi confirmada pelo PC (Wi-Fi Local) ou pelo Supabase (Nuvem).
 */
export async function purgeVerifiedMedia() {
  const medias = await getAll("media_blobs");
  let removed = 0;
  let freedBytes = 0;
  for (const m of medias) {
    if (m.media_verified) {
      freedBytes += m.file_size || m.blob?.size || 0;
      await deleteRecord("media_blobs", m.sync_uuid);
      removed += 1;
    }
  }
  return { removed, freedBytes };
}

/**
 * Limpeza de vistorias ja finalizadas e 100% sincronizadas (mantem o APK enxuto).
 */
export async function purgeSyncedCompletedInspections() {
  const [inspections, answers, medias] = await Promise.all([
    getAll("inspections"),
    getAll("inspection_answers"),
    getAll("media_blobs"),
  ]);

  let removedInsp = 0;
  for (const ins of inspections) {
    if (ins.status !== "FINALIZADA" || ins.sync_status !== "SYNCED") continue;
    const hasPendingAns = answers.some(
      (a) => a.inspection_sync_uuid === ins.sync_uuid && a.sync_status !== "SYNCED"
    );
    const hasPendingMedia = medias.some(
      (m) => m.inspection_sync_uuid === ins.sync_uuid && !m.media_verified
    );
    if (hasPendingAns || hasPendingMedia) continue;

    for (const a of answers) {
      if (a.inspection_sync_uuid === ins.sync_uuid) {
        await deleteRecord("inspection_answers", a.sync_uuid);
      }
    }
    for (const m of medias) {
      if (m.inspection_sync_uuid === ins.sync_uuid) {
        await deleteRecord("media_blobs", m.sync_uuid);
      }
    }
    await deleteRecord("inspections", ins.sync_uuid);
    removedInsp += 1;
  }
  return removedInsp;
}

/**
 * Exporta todos os dados locais do celular em JSON (sem expor tokens ou blobs binarios brutos)
 * para atender o direito de portabilidade/acesso (LGPD Art. 18).
 */
export async function exportLocalMobileDataJson() {
  const [company, consent, deviceId, visits, inspections, answers, medias] = await Promise.all([
    kvGet("company", {}),
    kvGet("lgpd_consent", null),
    getOrCreateDeviceId(),
    getAll("scheduled_visits"),
    getAll("inspections"),
    getAll("inspection_answers"),
    getAll("media_blobs"),
  ]);

  return {
    exported_at: new Date().toISOString(),
    device_id: deviceId,
    company,
    lgpd_consent: consent,
    scheduled_visits: visits,
    inspections,
    inspection_answers: answers,
    media_metadata: medias.map(({ blob, ...meta }) => meta),
  };
}

/**
 * Remove definitivamente todos os registros operacionais armazenados neste celular (LGPD Art. 18).
 */
export async function wipeAllOperationalMobileData() {
  await Promise.all([
    replaceStore("scheduled_visits", []),
    replaceStore("inspections", []),
    replaceStore("inspection_answers", []),
    replaceStore("inspection_sgg_answers", []),
    replaceStore("media_blobs", []),
  ]);
}
