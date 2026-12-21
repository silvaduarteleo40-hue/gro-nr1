import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import SignaturePad from "./components/SignaturePad";
import { buildMobilePrivacyText, LGPD_TERMS_VERSION, MOBILE_THIRD_PARTIES_TEXT } from "./lib/lgpd";
import { compressCameraPhoto, formatBytes, newUuid, nowLocalBr, nowUtcIso } from "./lib/media";
import {
  exportLocalMobileDataJson,
  getAll,
  getLocalStorageStats,
  getOrCreateDeviceId,
  kvGet,
  kvSet,
  purgeSyncedCompletedInspections,
  purgeVerifiedMedia,
  putRecord,
  wipeAllOperationalMobileData,
} from "./lib/storage";
import { signInSupabase, syncViaLocalWifi, syncViaSupabaseCloud } from "./lib/syncEngine";

const STATUS_LIST = [
  { key: "CONFORME", label: "Conforme" },
  { key: "NAO_CONFORME", label: "Não Conforme" },
  { key: "PARCIAL", label: "Parcial" },
  { key: "NA", label: "Não Aplicável" },
];

export default function App() {
  const [tab, setTab] = useState("visits"); // visits | inspect | sync
  const [online, setOnline] = useState(typeof navigator !== "undefined" ? navigator.onLine : false);
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState({ type: "info", text: "" });

  // Dados locais (IndexedDB)
  const [visits, setVisits] = useState([]);
  const [blocks, setBlocks] = useState([]);
  const [items, setItems] = useState([]);
  const [inspections, setInspections] = useState([]);
  const [answers, setAnswers] = useState([]);
  const [medias, setMedias] = useState([]);
  const [stats, setStats] = useState({
    visitsCount: 0,
    inspectionsCount: 0,
    pendingTotal: 0,
    pendingMedias: 0,
    verifiedMedias: 0,
    totalMediaBytes: 0,
  });
  const [lastSyncInfo, setLastSyncInfo] = useState({ at: "", channel: "" });
  const [companyCfg, setCompanyCfg] = useState({});
  const [lgpdConsent, setLgpdConsent] = useState(null);
  const [lgpdReady, setLgpdReady] = useState(false);
  const [lgpdChecked, setLgpdChecked] = useState(false); // DESMARCADA por padrao (LGPD item 1)
  const [showPrivacyInfo, setShowPrivacyInfo] = useState(false);

  // Estado da inspecao ativa em campo
  const [activeInspUuid, setActiveInspUuid] = useState("");
  const [stepIdx, setStepIdx] = useState(0);
  const [inspectorSigName, setInspectorSigName] = useState("");
  const [clientSigName, setClientSigName] = useState("");
  const [clientSigDoc, setClientSigDoc] = useState("");

  // Configuracao Opcao A (Wi-Fi Local)
  const [wifiHost, setWifiHost] = useState("");
  const [wifiPort, setWifiPort] = useState("8765");
  const [wifiPin, setWifiPin] = useState("");
  const [inspectorUsername, setInspectorUsername] = useState("");

  // Configuracao Opcao C (Supabase Auto-Sync 4G) — token mantido apenas em memoria!
  const [cloudUrl, setCloudUrl] = useState("");
  const [anonKey, setAnonKey] = useState("");
  const [cloudEmail, setCloudEmail] = useState("");
  const [cloudPass, setCloudPass] = useState("");
  const [cloudToken, setCloudToken] = useState("");
  const [autoSync4g, setAutoSync4g] = useState(true);
  const autoSyncLock = useRef(false);

  const refreshLocalData = useCallback(async () => {
    const [v, b, it, ins, ans, med, st, lastAt, lastCh] = await Promise.all([
      getAll("scheduled_visits"),
      getAll("checklist_blocks"),
      getAll("checklist_items"),
      getAll("inspections"),
      getAll("inspection_answers"),
      getAll("media_blobs"),
      getLocalStorageStats(),
      kvGet("last_sync_at", ""),
      kvGet("last_sync_channel", ""),
    ]);
    setVisits(v.sort((a, z) => (a.visit_date || "").localeCompare(z.visit_date || "")));
    setBlocks(b.sort((a, z) => (a.sort_order || 0) - (z.sort_order || 0)));
    setItems(it);
    setInspections(ins.sort((a, z) => (z.updated_at || "").localeCompare(a.updated_at || "")));
    setAnswers(ans);
    setMedias(med);
    setStats(st);
    setLastSyncInfo({ at: lastAt, channel: lastCh });
  }, []);

  useEffect(() => {
    (async () => {
      await getOrCreateDeviceId();
      const savedHost = await kvGet("wifi_host", "");
      const savedPort = await kvGet("wifi_port", "8765");

      // Leitura automatica do QR Code aberto pelo celular: http://<IP>:<PORTA>/?host=...&port=...&pin=...
      const params = new URLSearchParams(window.location.search);
      const qHost = (params.get("host") || "").trim();
      const qPort = (params.get("port") || "").trim();
      const qPin = (params.get("pin") || "").trim();

      if (qHost || qPin) {
        const finalHost = qHost || window.location.hostname || savedHost;
        const finalPort = qPort || window.location.port || savedPort || "8765";
        setWifiHost(finalHost);
        setWifiPort(finalPort);
        if (qPin) setWifiPin(qPin);
        await kvSet("wifi_host", finalHost);
        await kvSet("wifi_port", finalPort);
        setTab("sync");
        setBanner({
          type: "info",
          text: "Pareamento via QR Code carregado! IP, Porta e PIN preenchidos — toque em 'Sincronizar Direto com o PC'.",
        });
        // Limpa o PIN da barra de endereco por seguranca
        window.history.replaceState({}, "", window.location.pathname);
      } else {
        setWifiHost(savedHost || (window.location.hostname !== "localhost" ? window.location.hostname : ""));
        setWifiPort(savedPort || window.location.port || "8765");
      }

      setInspectorUsername(await kvGet("inspector_username", ""));
      setCloudUrl(await kvGet("cloud_url", ""));
      setCompanyCfg(await kvGet("company", {}));
      setLgpdConsent(await kvGet("lgpd_consent", null));
      setLgpdReady(true);
      await refreshLocalData();
    })();
  }, [refreshLocalData]);

  // Monitoramento de conectividade 4G/Wi-Fi + Auto-Sync
  const triggerCloudAutoSync = useCallback(async () => {
    if (!autoSync4g || !navigator.onLine || !cloudToken || !cloudUrl || !anonKey) return;
    if (autoSyncLock.current) return;
    autoSyncLock.current = true;
    try {
      const res = await syncViaSupabaseCloud({ cloudUrl, anonKey, accessToken: cloudToken, autoPurge: true });
      await refreshLocalData();
      setBanner({
        type: "info",
        text: `Auto-Sync 4G concluído: ${res.pushedRecords} enviados, ${res.verifiedFiles} mídias confirmadas, ${formatBytes(res.freedBytes)} liberados.`,
      });
    } catch (err) {
      setBanner({ type: "err", text: `Auto-Sync 4G pausado: ${err.message}` });
    } finally {
      autoSyncLock.current = false;
    }
  }, [autoSync4g, cloudToken, cloudUrl, anonKey, refreshLocalData]);

  useEffect(() => {
    const onOnline = () => {
      setOnline(true);
      triggerCloudAutoSync();
    };
    const onOffline = () => setOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, [triggerCloudAutoSync]);

  useEffect(() => {
    if (!autoSync4g || !cloudToken) return;
    const timer = setInterval(() => {
      if (navigator.onLine && stats.pendingTotal > 0) {
        triggerCloudAutoSync();
      }
    }, 45000);
    return () => clearInterval(timer);
  }, [autoSync4g, cloudToken, stats.pendingTotal, triggerCloudAutoSync]);

  // Sequencia ordenada de perguntas do checklist
  const sequenceItems = useMemo(() => {
    const blockMap = Object.fromEntries(blocks.map((b) => [b.sync_uuid, b]));
    return [...items]
      .sort((a, b) => {
        const ba = blockMap[a.block_sync_uuid]?.sort_order ?? 999;
        const bb = blockMap[b.block_sync_uuid]?.sort_order ?? 999;
        if (ba !== bb) return ba - bb;
        return (a.sort_order || 0) - (b.sort_order || 0);
      })
      .map((it) => ({
        ...it,
        block_code: blockMap[it.block_sync_uuid]?.code || "",
        block_title: blockMap[it.block_sync_uuid]?.title || "",
      }));
  }, [blocks, items]);

  const activeInspection = useMemo(
    () => inspections.find((i) => i.sync_uuid === activeInspUuid) || null,
    [inspections, activeInspUuid]
  );

  const answersByItem = useMemo(() => {
    if (!activeInspUuid) return {};
    const map = {};
    for (const a of answers) {
      if (a.inspection_sync_uuid === activeInspUuid) map[a.item_sync_uuid] = a;
    }
    return map;
  }, [answers, activeInspUuid]);

  async function openVisitForInspection(visit) {
    const existing = inspections.find((i) => i.visit_sync_uuid === visit.sync_uuid);
    if (existing) {
      setActiveInspUuid(existing.sync_uuid);
      setStepIdx(0);
      setTab("inspect");
      return;
    }

    const deviceId = await getOrCreateDeviceId();
    const now = nowUtcIso();
    const newInsp = {
      sync_uuid: newUuid(),
      visit_sync_uuid: visit.sync_uuid,
      client_name: visit.client_name,
      client_cnpj: visit.client_cnpj || "",
      unit_sector: "",
      companion_name: visit.contact_name || "",
      visit_date: visit.visit_date,
      date_locked: true, // Regra NR-1: data da visita agendada travada em campo
      scope_notes: visit.notes || "",
      inspector_username: inspectorUsername || visit.inspector_username || "",
      status: "EM_ANDAMENTO",
      created_at: nowLocalBr(),
      updated_at: now,
      sync_status: "PENDING",
      origin_device_id: deviceId,
    };

    await putRecord("inspections", newInsp);
    await putRecord("scheduled_visits", {
      ...visit,
      status: "EM_ANDAMENTO",
      updated_at: now,
      sync_status: "PENDING",
    });
    await refreshLocalData();
    setActiveInspUuid(newInsp.sync_uuid);
    setStepIdx(0);
    setTab("inspect");
  }

  async function saveCurrentAnswer(patch) {
    if (!activeInspection || !sequenceItems[stepIdx]) return;
    const currentItem = sequenceItems[stepIdx];
    const existing = answersByItem[currentItem.sync_uuid];
    const deviceId = await getOrCreateDeviceId();
    const now = nowUtcIso();

    const next = {
      sync_uuid: existing?.sync_uuid || newUuid(),
      inspection_sync_uuid: activeInspection.sync_uuid,
      item_sync_uuid: currentItem.sync_uuid,
      status: existing?.status || "",
      observation: existing?.observation || "",
      action_description: existing?.action_description || "",
      action_responsible: existing?.action_responsible || "",
      action_deadline: existing?.action_deadline || "",
      action_status: existing?.action_status || "PENDENTE",
      answered_at: nowLocalBr(),
      updated_at: now,
      sync_status: "PENDING",
      origin_device_id: deviceId,
      ...patch,
    };

    await putRecord("inspection_answers", next);
    await putRecord("inspections", {
      ...activeInspection,
      updated_at: now,
      sync_status: "PENDING",
    });
    await refreshLocalData();
  }

  async function handlePhotoSelected(e) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file || !activeInspection || !sequenceItems[stepIdx]) return;

    setBusy(true);
    try {
      const compressed = await compressCameraPhoto(file, 1280, 0.8);
      const deviceId = await getOrCreateDeviceId();
      const currentItem = sequenceItems[stepIdx];
      const photoUuid = newUuid();

      await putRecord("media_blobs", {
        sync_uuid: photoUuid,
        file_type: "photo",
        inspection_sync_uuid: activeInspection.sync_uuid,
        item_sync_uuid: currentItem.sync_uuid,
        filename: `${currentItem.item_code || "item"}_${photoUuid.slice(0, 6)}.jpg`,
        blob: compressed.blob,
        file_hash: compressed.sha256,
        file_size: compressed.size,
        caption: `Evidência ${currentItem.item_code}`,
        sector: activeInspection.unit_sector || "",
        captured_at: nowLocalBr(),
        updated_at: nowUtcIso(),
        meta_sync_status: "PENDING",
        media_verified: false,
        origin_device_id: deviceId,
      });

      await refreshLocalData();
      setBanner({
        type: "info",
        text: `Foto comprimida salva offline (${formatBytes(compressed.size)}, SHA-256 verificado).`,
      });
    } catch (err) {
      setBanner({ type: "err", text: `Erro ao capturar foto: ${err.message}` });
    } finally {
      setBusy(false);
    }
  }

  async function saveSignature(kind, { blob, sha256, size }) {
    if (!activeInspection) return;
    const deviceId = await getOrCreateDeviceId();
    const now = nowUtcIso();
    const sigUuid = newUuid();

    await putRecord("media_blobs", {
      sync_uuid: sigUuid,
      file_type: kind, // inspector_sig | client_sig
      inspection_sync_uuid: activeInspection.sync_uuid,
      filename: `${kind}_${activeInspection.sync_uuid.slice(0, 8)}.png`,
      blob,
      file_hash: sha256,
      file_size: size,
      updated_at: now,
      meta_sync_status: "SYNCED",
      media_verified: false,
      origin_device_id: deviceId,
    });

    const patch =
      kind === "inspector_sig"
        ? {
            inspector_sig_name: inspectorSigName.trim() || activeInspection.inspector_username || "Vistoriador",
            inspector_sig_hash: sha256,
            inspector_signed_at: nowLocalBr(),
          }
        : {
            client_sig_name: clientSigName.trim() || activeInspection.companion_name || "Cliente",
            client_sig_doc: clientSigDoc.trim(),
            client_sig_hash: sha256,
            client_signed_at: nowLocalBr(),
          };

    await putRecord("inspections", {
      ...activeInspection,
      ...patch,
      updated_at: now,
      sync_status: "PENDING",
    });
    await refreshLocalData();
    setBanner({
      type: "info",
      text: `Assinatura salva offline (${formatBytes(size)}).`,
    });
  }

  async function finishInspection() {
    if (!activeInspection) return;
    const now = nowUtcIso();
    await putRecord("inspections", {
      ...activeInspection,
      status: "FINALIZADA",
      updated_at: now,
      sync_status: "PENDING",
    });
    const linkedVisit = visits.find((v) => v.sync_uuid === activeInspection.visit_sync_uuid);
    if (linkedVisit) {
      await putRecord("scheduled_visits", {
        ...linkedVisit,
        status: "CONCLUIDA",
        updated_at: now,
        sync_status: "PENDING",
      });
    }
    await refreshLocalData();
    setBanner({
      type: "info",
      text: "Vistoria finalizada localmente! Será enviada automaticamente no próximo sync.",
    });
    if (online && cloudToken && autoSync4g) {
      triggerCloudAutoSync();
    }
  }

  async function handleWifiSync() {
    setBusy(true);
    setBanner({ type: "info", text: "Sincronizando via Wi-Fi Local com o PC..." });
    try {
      await kvSet("wifi_host", wifiHost.trim());
      await kvSet("wifi_port", wifiPort.trim());
      await kvSet("inspector_username", inspectorUsername.trim().toLowerCase());

      const res = await syncViaLocalWifi({
        host: wifiHost,
        port: wifiPort,
        pin: wifiPin,
        inspectorUsername,
        autoPurge: true,
      });
      await refreshLocalData();
      setBanner({
        type: "info",
        text: `Wi-Fi Local OK! ${res.pushedRecords} registros enviados, ${res.verifiedFiles} mídias verificadas por SHA-256, ${res.visitsLoaded} visitas carregadas e ${formatBytes(res.freedBytes)} liberados do celular.`,
      });
    } catch (err) {
      setBanner({ type: "err", text: err.message });
    } finally {
      setBusy(false);
    }
  }

  async function handleCloudLoginAndSync() {
    setBusy(true);
    setBanner({ type: "info", text: "Conectando à conta Supabase da FGS..." });
    try {
      await kvSet("cloud_url", cloudUrl.trim());
      let token = cloudToken;
      if (!token) {
        const auth = await signInSupabase({ cloudUrl, anonKey, email: cloudEmail, password: cloudPass });
        token = auth.accessToken;
        setCloudToken(token);
        setCloudPass("");
      }
      const res = await syncViaSupabaseCloud({ cloudUrl, anonKey, accessToken: token, autoPurge: true });
      await refreshLocalData();
      setBanner({
        type: "info",
        text: `Nuvem 4G OK! ${res.pushedRecords} enviados, ${res.verifiedFiles} mídias salvas, ${res.visitsLoaded} visitas carregadas e ${formatBytes(res.freedBytes)} liberados.`,
      });
    } catch (err) {
      setBanner({ type: "err", text: err.message });
    } finally {
      setBusy(false);
    }
  }

  async function handleAcceptLgpd() {
    if (!lgpdChecked) return;
    const record = {
      terms_version: LGPD_TERMS_VERSION,
      is_adult_confirmed: true,
      accepted_at: nowUtcIso(),
    };
    await kvSet("lgpd_consent", record);
    setLgpdConsent(record);
  }

  async function handleExportMobileData() {
    const payload = await exportLocalMobileDataJson();
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "fgs_gro_nr1_mobile_lgpd.json";
    a.click();
    URL.revokeObjectURL(url);
    setBanner({ type: "info", text: "Cópia dos seus dados locais exportada em JSON." });
  }

  async function handleWipeAllMobileData() {
    const ok = window.confirm(
      "Apagar definitivamente todas as visitas, inspeções, respostas e fotos armazenadas neste celular?"
    );
    if (!ok) return;
    await wipeAllOperationalMobileData();
    setActiveInspUuid("");
    await refreshLocalData();
    setBanner({ type: "info", text: "Todos os dados operacionais locais foram apagados deste celular." });
  }

  async function handleManualPurge() {
    const m = await purgeVerifiedMedia();
    const i = await purgeSyncedCompletedInspections();
    await refreshLocalData();
    setBanner({
      type: "info",
      text: `Limpeza segura concluída: ${m.removed} mídias (${formatBytes(m.freedBytes)}) e ${i} vistorias sincronizadas removidas do celular.`,
    });
  }

  const currentItem = sequenceItems[stepIdx] || null;
  const currentAnswer = currentItem ? answersByItem[currentItem.sync_uuid] : null;
  const currentItemPhotos = useMemo(
    () =>
      medias.filter(
        (m) =>
          m.file_type === "photo" &&
          m.inspection_sync_uuid === activeInspUuid &&
          m.item_sync_uuid === currentItem?.sync_uuid
      ),
    [medias, activeInspUuid, currentItem]
  );

  const answeredCount = useMemo(
    () => Object.values(answersByItem).filter((a) => Boolean(a.status)).length,
    [answersByItem]
  );

  // Gate obrigatorio LGPD v2.0 (caixinha DESMARCADA por padrao + maioridade 18+)
  if (lgpdReady && (!lgpdConsent || lgpdConsent.terms_version !== LGPD_TERMS_VERSION)) {
    return (
      <div className="app-shell">
        <header className="topbar">
          <div>
            <h1>FGS GRO NR-1 • Privacidade (LGPD)</h1>
            <small>Versão {LGPD_TERMS_VERSION}</small>
          </div>
        </header>
        <main className="main-content">
          <div className="card">
            <h2>Termo de Uso e Política de Privacidade</h2>
            <pre
              style={{
                whiteSpace: "pre-wrap",
                fontFamily: "inherit",
                fontSize: "0.84rem",
                background: "#F8FAFC",
                padding: 12,
                borderRadius: 8,
                maxHeight: "48vh",
                overflowY: "auto",
                border: "1px solid #CBD5E0",
              }}
            >
              {buildMobilePrivacyText(companyCfg)}
            </pre>
            <label
              className="muted"
              style={{ display: "flex", gap: 10, alignItems: "flex-start", margin: "12px 0", color: "#1A202C" }}
            >
              <input
                type="checkbox"
                style={{ width: "auto", marginTop: 3 }}
                checked={lgpdChecked}
                onChange={(e) => setLgpdChecked(e.target.checked)}
              />
              <span>
                Declaro ser maior de 18 anos, li e aceito o Termo de Uso e a Política de Privacidade (v{LGPD_TERMS_VERSION}).
              </span>
            </label>
            <button
              type="button"
              className="btn-accent"
              style={{ width: "100%" }}
              disabled={!lgpdChecked}
              onClick={handleAcceptLgpd}
            >
              Aceitar e Continuar
            </button>
          </div>
        </main>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <h1>FGS GRO NR-1 • Campo</h1>
          <small>
            Pendentes: {stats.pendingTotal} | Mídia local: {formatBytes(stats.totalMediaBytes)}
          </small>
        </div>
        <span className={`badge ${online ? "badge-online" : "badge-offline"}`}>
          {online ? "ONLINE (4G/Wi-Fi)" : "OFFLINE"}
        </span>
      </header>

      <main className="main-content">
        {banner.text && (
          <div className={`alert ${banner.type === "err" ? "alert-err" : ""}`}>{banner.text}</div>
        )}

        {/* ==================== ABA 1: VISITAS ==================== */}
        {tab === "visits" && (
          <>
            <div className="card">
              <h2>Visitas Programadas em Campo</h2>
              <p className="muted">
                Este coletor guarda somente as visitas abertas e o checklist ativo para manter o celular leve.
              </p>
              {visits.length === 0 ? (
                <p className="muted">
                  Nenhuma visita carregada. Vá na aba <strong>Sincronizar</strong> para puxar do PC (Wi-Fi) ou do Supabase (4G).
                </p>
              ) : (
                visits.map((v) => (
                  <div key={v.sync_uuid} className="card" style={{ marginTop: 10 }}>
                    <h3>{v.client_name}</h3>
                    <p className="muted">
                      Data: <strong>{v.visit_date}</strong> 🔒 | Tipo: {v.visit_type} | Status: {v.status}
                    </p>
                    <p className="muted">Contato: {v.contact_name} ({v.contact_info})</p>
                    <button
                      type="button"
                      className="btn-accent"
                      onClick={() => openVisitForInspection(v)}
                    >
                      Abrir / Continuar Vistoria NR-1
                    </button>
                  </div>
                ))
              )}
            </div>
          </>
        )}

        {/* ==================== ABA 2: VISTORIA / CHECKLIST ==================== */}
        {tab === "inspect" && (
          <>
            {!activeInspection ? (
              <div className="card">
                <h2>Nenhuma vistoria aberta</h2>
                <p className="muted">Selecione uma visita na aba Visitas para iniciar o checklist NR-1.</p>
                <button type="button" className="btn-primary" onClick={() => setTab("visits")}>
                  Ir para Visitas
                </button>
              </div>
            ) : (
              <>
                <div className="card">
                  <h3>{activeInspection.client_name}</h3>
                  <p className="muted">
                    Data travada: <strong>{activeInspection.visit_date}</strong> 🔒 | Status: {activeInspection.status}
                  </p>
                  <div className="field">
                    <label>Setor / Unidade avaliada</label>
                    <input
                      value={activeInspection.unit_sector || ""}
                      placeholder="Ex.: Produção / Almoxarifado"
                      onChange={async (e) => {
                        await putRecord("inspections", {
                          ...activeInspection,
                          unit_sector: e.target.value,
                          updated_at: nowUtcIso(),
                          sync_status: "PENDING",
                        });
                        refreshLocalData();
                      }}
                    />
                  </div>
                  <div className="progress-bar">
                    <div
                      className="progress-fill"
                      style={{
                        width: `${sequenceItems.length ? Math.round((answeredCount / sequenceItems.length) * 100) : 0}%`,
                      }}
                    />
                  </div>
                  <small className="muted">
                    Progresso: {answeredCount}/{sequenceItems.length} itens respondidos
                  </small>
                </div>

                {currentItem && (
                  <div className="card">
                    <small className="muted">
                      Item {stepIdx + 1} de {sequenceItems.length} • {currentItem.block_code} — {currentItem.block_title}
                    </small>
                    <h3 style={{ marginTop: 6 }}>
                      {currentItem.item_code} — {currentItem.question}
                    </h3>

                    <div className="status-grid">
                      {STATUS_LIST.map((st) => (
                        <button
                          key={st.key}
                          type="button"
                          className={`status-btn ${currentAnswer?.status === st.key ? `active-${st.key}` : ""}`}
                          onClick={() => saveCurrentAnswer({ status: st.key })}
                        >
                          {st.label}
                        </button>
                      ))}
                    </div>

                    <div className="field">
                      <label>Observação técnica</label>
                      <textarea
                        value={currentAnswer?.observation || ""}
                        placeholder="Descreva a evidência ou condição encontrada..."
                        onChange={(e) => saveCurrentAnswer({ observation: e.target.value })}
                      />
                    </div>

                    {(currentAnswer?.status === "NAO_CONFORME" || currentAnswer?.status === "PARCIAL") && (
                      <>
                        <div className="field">
                          <label>Ação corretiva (Plano de Ação NR-1)</label>
                          <input
                            value={currentAnswer?.action_description || ""}
                            placeholder="Medida corretiva recomendada"
                            onChange={(e) => saveCurrentAnswer({ action_description: e.target.value })}
                          />
                        </div>
                        <div className="row">
                          <div className="field">
                            <label>Responsável</label>
                            <input
                              value={currentAnswer?.action_responsible || ""}
                              onChange={(e) => saveCurrentAnswer({ action_responsible: e.target.value })}
                            />
                          </div>
                          <div className="field">
                            <label>Prazo</label>
                            <input
                              value={currentAnswer?.action_deadline || ""}
                              placeholder="DD/MM/AAAA"
                              onChange={(e) => saveCurrentAnswer({ action_deadline: e.target.value })}
                            />
                          </div>
                        </div>
                      </>
                    )}

                    <div className="field">
                      <label>Foto de evidência (comprimida automaticamente ~200 KB)</label>
                      <input type="file" accept="image/*" capture="environment" onChange={handlePhotoSelected} disabled={busy} />
                      <small className="muted">
                        Fotos neste item: {currentItemPhotos.length}
                      </small>
                    </div>

                    <div className="row">
                      <button
                        type="button"
                        className="btn-ghost"
                        disabled={stepIdx === 0}
                        onClick={() => setStepIdx((i) => Math.max(0, i - 1))}
                      >
                        ← Anterior
                      </button>
                      <button
                        type="button"
                        className="btn-primary"
                        disabled={stepIdx >= sequenceItems.length - 1}
                        onClick={() => setStepIdx((i) => Math.min(sequenceItems.length - 1, i + 1))}
                      >
                        Próximo →
                      </button>
                    </div>
                  </div>
                )}

                <div className="card">
                  <h3>Assinatura Dupla & Finalização</h3>
                  <div className="field">
                    <label>Nome do Vistoriador</label>
                    <input
                      value={inspectorSigName}
                      placeholder={activeInspection.inspector_username || "Nome completo"}
                      onChange={(e) => setInspectorSigName(e.target.value)}
                    />
                  </div>
                  <SignaturePad
                    label="Assinatura do Vistoriador"
                    onSave={(sig) => saveSignature("inspector_sig", sig)}
                  />

                  <div className="row">
                    <div className="field">
                      <label>Nome do Representante do Cliente</label>
                      <input
                        value={clientSigName}
                        placeholder={activeInspection.companion_name || "Nome completo"}
                        onChange={(e) => setClientSigName(e.target.value)}
                      />
                    </div>
                    <div className="field">
                      <label>CPF / Documento</label>
                      <input
                        value={clientSigDoc}
                        placeholder="Documento"
                        onChange={(e) => setClientSigDoc(e.target.value)}
                      />
                    </div>
                  </div>
                  <SignaturePad
                    label="Assinatura de Aceite do Cliente"
                    onSave={(sig) => saveSignature("client_sig", sig)}
                  />

                  <button type="button" className="btn-accent" style={{ width: "100%" }} onClick={finishInspection}>
                    Finalizar Vistoria (Pronta para Sincronizar)
                  </button>
                </div>
              </>
            )}
          </>
        )}

        {/* ==================== ABA 3: SINCRONIZACAO A + C ==================== */}
        {tab === "sync" && (
          <>
            <div className="card">
              <h3>Armazenamento Local & Auto-Limpeza</h3>
              <p className="muted">
                Último sync: <strong>{lastSyncInfo.at || "Nunca"}</strong> ({lastSyncInfo.channel || "—"})<br />
                Pendências de envio: <strong>{stats.pendingTotal}</strong> | Mídias ocupando espaço:{" "}
                <strong>{formatBytes(stats.totalMediaBytes)}</strong>
              </p>
              <button type="button" className="btn-ghost" onClick={handleManualPurge}>
                Limpar Mídias e Vistorias Já Confirmadas ({stats.verifiedMedias} confirmadas)
              </button>
            </div>

            <div className="card">
              <h3>Opção C — Nuvem Supabase (Auto-Sync 4G)</h3>
              <p className="muted">
                Quando conectado, envia automaticamente assim que detectar sinal 4G/Wi-Fi e limpa as fotos confirmadas.
              </p>
              <div className="field">
                <label>URL do Projeto Supabase</label>
                <input
                  value={cloudUrl}
                  placeholder="https://SEU-PROJETO.supabase.co"
                  onChange={(e) => setCloudUrl(e.target.value)}
                />
              </div>
              <div className="field">
                <label>Chave Pública (anon key)</label>
                <input
                  type="password"
                  value={anonKey}
                  placeholder="Chave anon pública do projeto"
                  onChange={(e) => setAnonKey(e.target.value)}
                />
              </div>
              {!cloudToken && (
                <div className="row">
                  <div className="field">
                    <label>E-mail (Supabase Auth)</label>
                    <input value={cloudEmail} onChange={(e) => setCloudEmail(e.target.value)} />
                  </div>
                  <div className="field">
                    <label>Senha</label>
                    <input type="password" value={cloudPass} onChange={(e) => setCloudPass(e.target.value)} />
                  </div>
                </div>
              )}
              <label className="muted" style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 10 }}>
                <input
                  type="checkbox"
                  style={{ width: "auto" }}
                  checked={autoSync4g}
                  onChange={(e) => setAutoSync4g(e.target.checked)}
                />
                Ativar Auto-Sync automático assim que houver sinal 4G/Wi-Fi
              </label>
              <button
                type="button"
                className="btn-accent"
                style={{ width: "100%" }}
                disabled={busy || !online}
                onClick={handleCloudLoginAndSync}
              >
                {cloudToken ? "Sincronizar com Nuvem Agora" : "Entrar e Sincronizar (Nuvem 4G)"}
              </button>
            </div>

            <div className="card">
              <h3>Opção A — Wi-Fi Local Direto com o PC (.exe)</h3>
              <p className="muted">
                No escritório, abra "Sincronização" no programa do PC, clique em Iniciar Servidor e informe abaixo:
              </p>
              <div className="row">
                <div className="field">
                  <label>IP do PC</label>
                  <input value={wifiHost} placeholder="192.168.0.105" onChange={(e) => setWifiHost(e.target.value)} />
                </div>
                <div className="field">
                  <label>Porta</label>
                  <input value={wifiPort} onChange={(e) => setWifiPort(e.target.value)} />
                </div>
              </div>
              <div className="row">
                <div className="field">
                  <label>PIN (6 dígitos do PC)</label>
                  <input value={wifiPin} placeholder="000000" onChange={(e) => setWifiPin(e.target.value)} />
                </div>
                <div className="field">
                  <label>Usuário Vistoriador (opcional)</label>
                  <input
                    value={inspectorUsername}
                    placeholder="ex.: rogerio"
                    onChange={(e) => setInspectorUsername(e.target.value)}
                  />
                </div>
              </div>
              <button
                type="button"
                className="btn-primary"
                style={{ width: "100%" }}
                disabled={busy}
                onClick={handleWifiSync}
              >
                Sincronizar Direto com o PC (Wi-Fi Local)
              </button>
            </div>

            <div className="card">
              <h3>Privacidade, Terceiros e Direitos (LGPD)</h3>
              <p className="muted">
                Termo aceito: <strong>{lgpdConsent?.terms_version || "—"}</strong> em{" "}
                {lgpdConsent?.accepted_at || "—"}
              </p>
              <div className="row" style={{ marginBottom: 8 }}>
                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => setShowPrivacyInfo((v) => !v)}
                >
                  {showPrivacyInfo ? "Ocultar Termos e Terceiros" : "Ver Termos e Terceiros"}
                </button>
                <button type="button" className="btn-primary" onClick={handleExportMobileData}>
                  Exportar Dados (JSON)
                </button>
              </div>
              <button
                type="button"
                className="btn-danger"
                style={{ width: "100%" }}
                onClick={handleWipeAllMobileData}
              >
                Apagar Todos os Dados Locais deste Celular
              </button>
              {showPrivacyInfo && (
                <pre
                  style={{
                    whiteSpace: "pre-wrap",
                    fontFamily: "inherit",
                    fontSize: "0.82rem",
                    background: "#F8FAFC",
                    padding: 10,
                    borderRadius: 8,
                    marginTop: 10,
                    border: "1px solid #CBD5E0",
                  }}
                >
                  {`${buildMobilePrivacyText(companyCfg)}\n\n${MOBILE_THIRD_PARTIES_TEXT}`}
                </pre>
              )}
            </div>
          </>
        )}
      </main>

      <nav className="bottom-nav">
        <button type="button" className={tab === "visits" ? "active" : ""} onClick={() => setTab("visits")}>
          Visitas ({visits.length})
        </button>
        <button type="button" className={tab === "inspect" ? "active" : ""} onClick={() => setTab("inspect")}>
          Vistoria
        </button>
        <button type="button" className={tab === "sync" ? "active" : ""} onClick={() => setTab("sync")}>
          Sincronizar ({stats.pendingTotal})
        </button>
      </nav>
    </div>
  );
}
