# Auditoria de Conformidade LGPD e CDC (26 Itens) — GRO NR-1 v1.0

**Data da auditoria:** 21/12/2026  
**Escopo analisado:** Aplicativo Desktop Windows (`main.py`, `src/`), Coletor Mobile/PWA (`mobile_apk/src/`), Esquema Supabase (`supabase/schema.sql`) e documentação.  
**Modelo do software:** Ferramenta técnica profissional White-Label (piloto FGS Engenharia), operação offline-first com sincronização opcional via Wi-Fi Local (PIN + SHA-256) ou Nuvem Supabase (RLS + Storage privado).

---

## Tabela Completa de Conferência (Itens 1 a 26)

| # | Item | Situação | Onde está no código | O que fazer / Observação |
|---|---|---|---|---|
| 1 | Caixinha para aceitar termos de uso e política de privacidade (desmarcada por padrão) | **OK** | `src/ui/lgpd_dialog.py` (`BooleanVar(value=False)`) e `mobile_apk/src/App.jsx` (`useState(false)`) | Implementado no Desktop e no Mobile. |
| 2 | Registro de data, hora e versão dos termos aceitos | **OK** | `src/database.py` (`lgpd_consents`) e `mobile_apk/src/App.jsx` (`kvSet("lgpd_consent", ...)`) | Grava data, hora e `LGPD_TERMS_VERSION`. |
| 3 | Conferência da idade de quem usa o app | **OK** | `src/ui/lgpd_dialog.py` e `src/lgpd_texts.py` (item 5 e 9) | Declaração expressa de maioridade (+18 anos) exigida no aceite inicial (uso exclusivamente profissional). |
| 4 | Consentimento de um dos pais antes de coletar dado de criança | **NÃO SE APLICA** | `src/lgpd_texts.py` (item 5) | Software B2B estritamente profissional para TST/Engenheiros (+18); não coleta dados de crianças/adolescentes. |
| 5 | Consentimento separado para marketing | **NÃO SE APLICA** | Todo o projeto | O aplicativo não realiza envio de marketing, newsletters nem coleta opt-in promocional. |
| 6 | Só coletar o dado que o app realmente usa (minimização) | **OK** | `src/database.py`, `src/ui/inspection_view.py` | Coleta somente dados necessários à NR-1. Inclui aviso explícito no bloco psicossocial para nunca registrar nomes/diagnósticos individuais de saúde mental. |
| 7 | Rastreadores e cookies bloqueados até aceitar | **NÃO SE APLICA** | `src/lgpd_texts.py`, `mobile_apk/` | Zero cookies de rastreamento, zero Google Analytics, zero Meta Pixel e zero telemetria oculta. |
| 8 | Lista de bibliotecas, SDKs e terceiros que recebem dados | **OK** | `src/lgpd_texts.py` (`THIRD_PARTIES_AND_LICENSES_TEXT`) e `mobile_apk/src/lib/lgpd.js` | Listado dentro do próprio app (Configurações > Privacidade). Modo offline/Wi-Fi não envia dados a terceiros; modo nuvem opcional usa Supabase. |
| 9 | Dado de usuário não é usado para treinar IA sem autorização | **OK** | `src/lgpd_texts.py` (itens 2 e fornecedores) | Declarado expressamente e garantido na arquitetura (nenhuma API de IA recebe dados do app). |
| 10 | Pessoa consegue baixar e apagar os próprios dados | **OK** | `src/ui/settings_view.py`, `src/database.py` (`export_all_data_json`, `purge_operational_data`) e `mobile_apk/src/lib/storage.js` | Botões funcionais para exportar JSON completo e apagar registros operacionais locais. |
| 11 | Senhas guardadas com hash e chaves de API fora do código/navegador | **OK** | `src/security.py` (`PBKDF2-HMAC-SHA256` 200k iterações + salt), `src/ui/sync_view.py`, `mobile_apk/src/App.jsx` | Senhas e palavra de recuperação sempre em hash; zero `service_role` ou senhas no código; token Supabase mantido apenas em memória da sessão. |
| 12 | Plano para vazamento: avisar ANPD e usuários afetados | **OK** | `src/lgpd_texts.py` (item 7) e `Documentacao_Inicial/Politica_Privacidade_Termos_Rascunho_v2.md` | Documentado com prazo de 3 dias úteis (Resolução CD/ANPD nº 15/2024). |
| 13 | Aviso claro de renovação automática antes de cobrar | **NÃO SE APLICA** | — | Não há cobrança recorrente dentro do software. *(Caso passe a comercializar como SaaS/assinatura no futuro, incluir antes da venda.)* |
| 14 | Cancelar assinatura tão fácil quanto assinar | **NÃO SE APLICA** | — | Sem fluxo de assinatura embutido no app. |
| 15 | Política de reembolso com 7 dias de arrependimento (CDC Art. 49) | **NÃO SE APLICA** | — | Aplicável apenas ao contrato/site de venda online quando comercializar para terceiros (ver seção final). |
| 16 | Nenhuma taxa escondida no preço | **NÃO SE APLICA** | — | Sem checkout/preços dentro do executável. |
| 17 | Nenhuma avaliação ou depoimento falso | **OK** | Todo o projeto | Nenhum depoimento ou avaliação fictícia no app ou PDF. |
| 18 | Nenhuma promessa que o app não consegue provar | **OK** | `src/lgpd_texts.py`, `src/pdf_generator.py`, telas UI | Textos estritamente técnicos e fiéis às funcionalidades reais. |
| 19 | Nenhum selo de segurança inexistente (ex.: SOC 2, ISO) | **OK** | Todo o projeto | Nenhum selo falso exibido na UI ou no PDF. |
| 20 | Nenhuma promessa de uptime que não dá para cumprir | **OK** | Todo o projeto | Nenhuma promessa de disponibilidade 99,9% no código ou textos. |
| 21 | Licenças open-source compatíveis com uso comercial | **OK** | `src/lgpd_texts.py` | Python (PSF), CustomTkinter (MIT), Pillow (MIT-CMU), ReportLab (BSD), qrcode (BSD), React/Vite/Capacitor (MIT), PyInstaller (GPL com exceção para executáveis). Todas compatíveis com uso comercial. |
| 22 | Contrato de tratamento de dados (DPA) com fornecedores | **CONTRATO / ADVOGADO** | — | No modo **100% offline / Wi-Fi Local** não há fornecedor terceiro. Se o cliente ativar a **Opção C (Supabase)**, precisa aceitar o DPA oficial do Supabase na conta própria da empresa. |
| 23 | Página/tela com lista das empresas que recebem dados | **OK** | `src/lgpd_texts.py` (`THIRD_PARTIES_AND_LICENSES_TEXT`) e `mobile_apk/src/lib/lgpd.js` | Disponível dentro do app em Configurações > Privacidade. |
| 24 | Canal para denúncia de conteúdo e direito autoral | **OK (com `[PREENCHER]`)** | `src/lgpd_texts.py` (item 8) e `src/ui/settings_view.py` | Puxa o e-mail institucional cadastrado em Configurações (`[PREENCHER]` pelo cliente). |
| 25 | Contato de privacidade (encarregado de dados / DPO) publicado | **OK (com `[PREENCHER]`)** | `src/ui/settings_view.py` (`dpo_contact`) e `src/lgpd_texts.py` (item 1) | Campo dedicado nas Configurações da Empresa para o cliente preencher o e-mail do DPO. |
| 26 | CNPJ, endereço e contato da empresa exibidos | **OK** | `src/database.py` (`company_config`), `src/lgpd_texts.py`, `src/pdf_generator.py` | Exibidos no Termo LGPD, painel e rodapé de todas as páginas do PDF (White-Label dinâmico). |

---

## Itens que dependem do Cliente (`[PREENCHER]`) antes do uso oficial
Na aba **Empresa e Privacidade** do próprio aplicativo, o ADM da FGS Engenharia (ou de qualquer consultoria White-Label) deve preencher:
1. `[PREENCHER]` **E-mail Institucional** (também usado como canal de denúncia e direito autoral).
2. `[PREENCHER]` **Contato do Encarregado de Dados / Privacidade (DPO)**.
3. `[PREENCHER]` **Registro Profissional (CREA / MTE)** do Responsável Técnico padrão.
4. `[PREENCHER]` **Arquivo PNG do Logotipo Oficial** (fundo transparente).

## Itens que dependem de Contrato ou Advogado (para quando escalar a venda)
1. **DPA (Acordo de Processamento de Dados) com a Supabase Inc.:** necessário apenas para clientes que ativarem a Opção C (Sincronização Nuvem/4G); deve ser aceito na própria conta Supabase dedicada do cliente.
2. **Contrato de Licenciamento / Termo de Reembolso de 7 dias (CDC Art. 49):** quando você passar a vender licenças White-Label online para outras consultorias de SST, incluir o direito de arrependimento de 7 dias, política de suporte/atualizações e cláusula clara de que a consultoria é a Controladora dos dados dos clientes finais perante a LGPD.
