from typing import Any, Dict, Optional

from src.config import LGPD_TERMS_VERSION

THIRD_PARTIES_AND_LICENSES_TEXT = f"""FORNECEDORES QUE RECEBEM DADOS, BIBLIOTECAS E LICENÇAS — GRO NR-1
Versão: {LGPD_TERMS_VERSION}

1. EMPRESAS / SERVIÇOS DE TERCEIROS QUE PODEM RECEBER DADOS
- Modo Offline e Wi-Fi Local (Opção A): NENHUMA empresa terceira recebe dados. Todo o tráfego ocorre exclusivamente no computador da consultoria e na rede Wi-Fi interna do escritório com PIN temporário.
- Modo Nuvem / Auto-Sync 4G (Opção C — opcional, ativado somente quando configurado):
  • Supabase Inc. (PostgreSQL, Autenticação e Storage privado)
    - Dados enviados: cadastros de clientes/visitas, inspeções NR-1, respostas, fotos de evidência (comprimidas + hash SHA-256) e assinaturas de aceite.
    - Finalidade: sincronização segura entre PC e APK Android e backup operacional em conta dedicada da empresa cliente, protegido por Row Level Security (RLS) e HTTPS/TLS.
    - Política de IA: os dados NÃO são usados para treinar modelos de Inteligência Artificial.
- Cookies, Analytics e Rastreadores de Publicidade: NENHUM. O aplicativo não usa Google Analytics, Meta Pixel, anúncios ou telemetria oculta.

2. BIBLIOTECAS OPEN-SOURCE E LICENÇAS (COMPATÍVEIS COM USO COMERCIAL)
- Desktop (.exe): Python Standard Library (PSF License), CustomTkinter (MIT), Pillow (MIT-CMU/HPND), ReportLab (BSD), qrcode (BSD), PyInstaller (GPL com exceção para executáveis gerados).
- Mobile (PWA / APK): React (MIT), React DOM (MIT), Vite (MIT), Capacitor Core/Android (MIT).
"""


def build_terms_and_privacy_text(company_cfg: Optional[Dict[str, Any]] = None) -> str:
    cfg = company_cfg or {}
    company_name = (cfg.get("company_name") or "").strip() or "[PREENCHER RAZÃO SOCIAL NAS CONFIGURAÇÕES]"
    cnpj = (cfg.get("cnpj") or "").strip() or "[PREENCHER CNPJ NAS CONFIGURAÇÕES]"
    address = (cfg.get("address") or "").strip() or "[PREENCHER ENDEREÇO NAS CONFIGURAÇÕES]"
    phone = (cfg.get("phone") or "").strip() or "[PREENCHER TELEFONE NAS CONFIGURAÇÕES]"
    email = (cfg.get("email") or "").strip() or "[PREENCHER E-MAIL INSTITUCIONAL NAS CONFIGURAÇÕES]"
    dpo = (cfg.get("dpo_contact") or "").strip() or "[PREENCHER CONTATO DO ENCARREGADO DE DADOS (DPO) NAS CONFIGURAÇÕES]"

    return f"""TERMO DE USO E POLÍTICA DE PRIVACIDADE — GRO NR-1 ({company_name})
Versão: {LGPD_TERMS_VERSION}

1. IDENTIFICAÇÃO DA EMPRESA CONTROLADORA
Razão Social: {company_name}
CNPJ: {cnpj}
Endereço: {address}
Telefone: {phone}
E-mail Institucional / Canal de Denúncia e Direito Autoral: {email}
Encarregado de Dados / Privacidade (DPO): {dpo}

2. FINALIDADE E MODO DE OPERAÇÃO HÍBRIDO (OFFLINE + SYNC)
Este software (versão Desktop Windows e coletor móvel Android/PWA) é uma ferramenta técnica profissional destinada exclusivamente a Técnicos e Engenheiros de Segurança do Trabalho para registro de inspeções baseadas na NR-1 (GRO / PGR), controle de ações corretivas e geração de relatórios.
- Operação Offline: funciona sem internet no PC e no celular (armazenamento local).
- Sincronização Wi-Fi Local (Opção A): transfere dados diretamente entre celular e PC na rede interna do escritório mediante PIN temporário de 6 dígitos e verificação de integridade SHA-256.
- Sincronização em Nuvem / 4G (Opção C — opcional): quando configurada pela empresa em sua conta dedicada no Supabase, sincroniza registros e evidências via HTTPS/TLS com controle de acesso por usuário (RLS) e Storage privado.
- Zero rastreadores: o aplicativo não utiliza cookies de marketing, analytics de terceiros, publicidade nem envio de dados para treinamento de Inteligência Artificial.

3. DADOS COLETADOS (MINIMIZAÇÃO — LGPD)
São coletados apenas os dados estritamente necessários à obrigação técnica e normativa da NR-1:
- Usuários do sistema: nome completo, login, perfil (ADM/Vistoriador), registro profissional e senha protegida por hash PBKDF2-HMAC-SHA256 (nunca em texto puro).
- Visitas e inspeções: identificação da empresa avaliada, contato da visita, respostas do checklist NR-1, ações corretivas, fotografias de evidência técnica e assinaturas de aceite (nome, cargo, documento e data/hora).
- Auditoria e sincronização: registros internos de acesso, alterações e transferências para rastreabilidade e segurança.

4. FORNECEDORES E TERCEIROS QUE RECEBEM DADOS
- No modo offline ou Wi-Fi Local: nenhum terceiro recebe dados.
- No modo Nuvem (quando ativado): Supabase Inc. (banco PostgreSQL, autenticação e armazenamento privado de evidências na conta dedicada da empresa). A lista completa de fornecedores e licenças de software está disponível em Configurações > Privacidade > Fornecedores e Licenças.

5. PÚBLICO-ALVO (MAIORES DE 18 ANOS)
Este aplicativo destina-se exclusivamente a profissionais maiores de 18 anos. Não se destina ao uso por crianças ou adolescentes e não coleta intencionalmente dados de menores de idade.

6. DIREITOS DO TITULAR (LGPD — ART. 18)
O usuário ou administrador pode, a qualquer momento (no PC em "Empresa e Privacidade" e no APK em "Sincronizar > Privacidade"):
- Exportar uma cópia dos dados locais em formato JSON.
- Excluir definitivamente registros operacionais locais (respeitando, quanto ao arquivo oficial da empresa, o prazo legal mínimo de guarda do histórico PGR/NR-1 quando aplicável).
- Solicitar informações ou correções diretamente ao Encarregado de Dados (DPO) indicado no item 1.

7. SEGURANÇA E PLANO DE RESPOSTA A INCIDENTES (ANPD)
As senhas locais são protegidas por PBKDF2-HMAC-SHA256 e as chaves administrativas nunca ficam expostas no código ou no celular. Em caso de incidente de segurança com risco ou dano relevante aos titulares, a empresa controladora deverá conter o incidente, registrar a ocorrência e comunicar a Autoridade Nacional de Proteção de Dados (ANPD) e os titulares afetados no prazo legal (3 dias úteis, conforme Resolução CD/ANPD nº 15/2024 e Lei nº 13.709/2018).

8. CANAL DE DENÚNCIA E DIREITO AUTORAL
Para relatar uso indevido, incidente de privacidade ou questão de direito autoral, utilize o canal de contato institucional/DPO listado no item 1.

9. DECLARAÇÃO DE ACEITE
Ao marcar a caixa de seleção abaixo (desmarcada por padrão) e clicar em "Aceitar e Continuar", você declara ser maior de 18 anos e concordar com este Termo de Uso e Política de Privacidade. Data, hora e versão do aceite ficarão registrados.
"""


TERMS_AND_PRIVACY_TEXT = build_terms_and_privacy_text()
