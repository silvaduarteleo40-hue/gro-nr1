# Rascunho — Termo de Uso, Política de Privacidade e Fornecedores (LGPD / CDC)

> **Versão:** 2.0 (18/12/2026)  
> **Nota:** Preencha os campos marcados com `[PREENCHER]` antes da entrega definitiva e valide a versão final com o jurídico/contador da FGS Engenharia se houver comercialização como assinatura para terceiros.

---

## 1. Identificação da Controladora
- **Razão Social:** FGS ENGENHARIA DE SEGURANÇA E MEDICINA OCUPACIONAL
- **CNPJ:** 31.421.427/0001-97
- **Endereço:** RUA AMÉRICA, 144 — CENTRO — ARARAS-SP
- **Telefone:** (19) 3544-6122
- **E-mail Institucional:** `[PREENCHER E-MAIL INSTITUCIONAL]`
- **Encarregado de Dados / Privacidade (DPO):** `[PREENCHER NOME E E-MAIL DO DPO]`
- **Canal de Denúncia e Direito Autoral:** `[PREENCHER E-MAIL DE CONTATO / DENÚNCIA]`

---

## 2. Como o Sistema Funciona (Desktop `.exe` + Coletor Android APK/PWA)
O sistema **FGS GRO NR-1** apoia profissionais de Segurança do Trabalho na realização de vistorias NR-1 (GRO / PGR), registro de evidências fotográficas, plano de ação e emissão de relatórios.

- **Modo Offline:** funciona sem internet no computador e no celular.
- **Sincronização Wi-Fi Local (Opção A):** transfere dados diretamente entre o celular e o PC na rede interna do escritório mediante PIN temporário de 6 dígitos e conferência de integridade por hash `SHA-256`. Nenhum servidor externo recebe os dados nesse modo.
- **Sincronização em Nuvem / 4G (Opção C — opcional):** quando ativada na conta dedicada do cliente no **Supabase**, envia e recebe registros via conexão criptografada (`HTTPS/TLS`), com isolamento por usuário (**Row Level Security — RLS**) e armazenamento privado (`fgs-evidencias`).
- **Sem rastreadores e sem uso para IA:** o app não utiliza cookies de publicidade, analytics ocultos nem envia dados pessoais, fotos ou assinaturas para treinamento de Inteligência Artificial.

---

## 3. Empresas Terceiras que Recebem Dados e Bibliotecas Open-Source
| Categoria | Nome | Dados recebidos | Finalidade |
| :--- | :--- | :--- | :--- |
| **Nuvem (somente se Opção C estiver ativa)** | **Supabase Inc.** | Cadastros de clientes/visitas, inspeções NR-1, respostas, fotos comprimidas e assinaturas | Sincronização 4G entre APK e PC + backup em conta dedicada do cliente |
| **Analytics / Publicidade / Cookies** | Nenhum | Nenhum | Não utilizado |
| **Bibliotecas Open-Source (sem envio de dados)** | Python (PSF), CustomTkinter (MIT), Pillow (MIT-CMU/HPND), React (MIT), Vite (MIT), Capacitor (MIT) | Apenas processamento local | Interface, banco local e empacotamento |

---

## 4. Direitos do Titular (LGPD — Art. 18) e Plano de Incidente (ANPD)
- **Exportação e Exclusão:** disponíveis diretamente no PC (*Empresa e Privacidade*) e no APK (*Sincronizar > Privacidade*), respeitando a guarda legal mínima do PGR/NR-1 (20 anos) nos arquivos oficiais da empresa.
- **Plano para Vazamento / Incidente:** em caso de incidente de segurança com risco ou dano relevante aos titulares, a controladora deverá: (1) conter imediatamente o acesso e revogar credenciais/sessões afetadas; (2) avaliar os dados envolvidos via logs de auditoria (`audit_logs` e `sync_logs`); (3) comunicar a **ANPD** e os titulares afetados no prazo legal (**3 dias úteis**, Resolução CD/ANPD nº 15/2024).

---

## 5. Cláusula Comercial (Somente se o App for Vendido como Assinatura / SaaS no Futuro)
*(Para uso interno sob encomenda da FGS Engenharia, esta seção não se aplica. Caso no futuro haja cobrança recorrente para clientes finais, incluir antes do pagamento:)*
- **Preço e Renovação:** valor mensal/anual de `[PREENCHER VALOR]`, sem taxas escondidas, com aviso claro antes de qualquer renovação automática.
- **Direito de Arrependimento (CDC Art. 49):** reembolso integral garantido em até **7 dias corridos** a partir da contratação online, solicitado pelo canal `[PREENCHER E-MAIL/WHATSAPP]`.
- **Cancelamento:** cancelamento direto e simples pelo mesmo canal em que foi feita a contratação, sem burocracia adicional.

---

## 6. Itens que Dependem de Contrato ou Advogado (Não Resolvíveis Apenas em Código)
1. **DPA (Contrato de Tratamento de Dados) com o Supabase (Item 22):** ao criar a conta dedicada do cliente no Supabase, aceitar/assinar o *Data Processing Addendum (DPA)* oficial no painel do Supabase (Settings > Legal/DPA).
2. **Nomeação formal do Encarregado de Dados / DPO (Item 25):** a FGS Engenharia precisa definir oficialmente quem responderá pelo canal de privacidade e preencher o campo no sistema.
3. **Contrato de Prestação de Serviços / Licenciamento entre Desenvolvedor e Cliente (FGS):** recomenda-se contrato simples definindo claramente que a **FGS Engenharia** é a **Controladora** dos dados lançados no sistema (e titular da conta Supabase) e que o desenvolvedor atua apenas no fornecimento/manutenção técnica do software.
