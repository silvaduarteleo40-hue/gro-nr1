export const LGPD_TERMS_VERSION = "2.0 (18/12/2026)";

export function buildMobilePrivacyText(company) {
  const c = company || {};
  const name = c.company_name || "FGS ENGENHARIA DE SEGURANÇA E MEDICINA OCUPACIONAL";
  const cnpj = c.cnpj || "31.421.427/0001-97";
  const address = c.address || "RUA AMÉRICA, 144 — CENTRO — ARARAS-SP";
  const phone = c.phone || "(19) 3544-6122";
  const email = c.email || "[PREENCHER E-MAIL INSTITUCIONAL]";
  const dpo = c.dpo_contact || "[PREENCHER CONTATO DPO]";

  return `TERMO DE USO E POLÍTICA DE PRIVACIDADE — FGS GRO NR-1 (APP CAMPO)
Versão: ${LGPD_TERMS_VERSION}

1. CONTROLADORA: ${name} | CNPJ: ${cnpj} | Endereço: ${address} | Tel: ${phone}
E-mail / Canal de Denúncia e Direito Autoral: ${email}
Encarregado de Dados (DPO): ${dpo}

2. COMO SEUS DADOS SÃO TRATADOS NO CELULAR:
- O aplicativo funciona offline em campo usando armazenamento local (IndexedDB).
- Fotos de evidência são comprimidas automaticamente (1280px) e validadas via SHA-256.
- Modo Wi-Fi Local (Opção A): envia dados apenas para o PC da empresa na rede interna via PIN. Nenhum terceiro recebe dados.
- Modo Nuvem 4G (Opção C — opcional): envia dados via HTTPS/TLS para a conta dedicada da empresa no Supabase Inc. (banco PostgreSQL com RLS + Storage privado 'fgs-evidencias').
- Zero cookies de marketing, zero rastreadores/analytics e zero uso de dados para treinamento de IA.

3. PÚBLICO-ALVO: exclusivo para profissionais maiores de 18 anos. Não coleta intencionalmente dados de crianças ou adolescentes.

4. SEUS DIREITOS (LGPD ART. 18): na aba Sincronizar > Privacidade você pode consultar fornecedores/licenças, baixar cópia JSON dos dados locais ou apagar todos os dados armazenados neste celular.

5. INCIDENTES DE SEGURANÇA: incidentes relevantes serão comunicados pela controladora à ANPD e aos titulares afetados nos prazos da Lei nº 13.709/2018 e Resolução CD/ANPD nº 15/2024.`;
}

export const MOBILE_THIRD_PARTIES_TEXT = `EMPRESAS TERCEIRAS QUE PODEM RECEBER DADOS:
• Supabase Inc. (somente se a Sincronização Nuvem 4G estiver ativa): hospedagem de banco PostgreSQL, autenticação e Storage privado na conta dedicada do cliente.
• Rastreadores / Analytics / Publicidade: NENHUM.
• Treinamento de IA: NENHUM dado é enviado para treino de IA.

BIBLIOTECAS OPEN-SOURCE (LICENÇA MIT):
• React, React DOM, Vite, Capacitor Core e Capacitor Android.`;
