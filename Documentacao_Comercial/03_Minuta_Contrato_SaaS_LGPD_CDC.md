# 03 — Minuta Base de Contrato de Licenciamento SaaS + Adendo LGPD + CDC

> **AVISO IMPORTANTE:** Este documento é um **rascunho técnico-comercial em português simples** elaborado para organizar as regras reais do software. Antes de utilizar comercialmente com terceiros, submeta esta minuta à revisão de um(a) advogado(a) para adequação jurídica final.

---

## IDENTIFICAÇÃO DAS PARTES
- **FORNECEDORA / LICENCIANTE (OPERADORA DE DADOS):** `[PREENCHER RAZÃO SOCIAL OU NOME EMPRESARIAL]`, inscrita no CNPJ sob nº `[PREENCHER CNPJ]`, com sede em `[PREENCHER ENDEREÇO COMPLETO]`, e-mail oficial `[PREENCHER E-MAIL]`, telefone `[PREENCHER TELEFONE]`.
- **CONTRATANTE / LICENCIADA (CONTROLADORA DE DADOS):** `[PREENCHER RAZÃO SOCIAL DA CONSULTORIA CLIENTE]`, inscrita no CNPJ sob nº `[PREENCHER CNPJ]`, com sede em `[PREENCHER ENDEREÇO]`, representada por `[PREENCHER NOME E CARGO]`.

---

## CLÁUSULA 1 — OBJETO
1.1. O presente contrato tem por objeto a licença de uso não exclusiva, temporária e intransferível do software **GRO NR-1 Campo** (versão Desktop Windows e coletor móvel Android/PWA), em formato White-Label, destinado exclusivamente ao apoio operacional de profissionais habilitados de Segurança e Saúde no Trabalho (SST) na execução de vistorias de campo, auditoria de planos de ação importados via `.xlsx`, coleta de evidências fotográficas, assinatura de aceite e geração de relatórios em PDF.

1.2. **Sem promessa de resultado normativo ou substituição técnica:** O software é uma ferramenta de registro e organização operacional. A responsabilidade técnica, legal e normativa pelo conteúdo das vistorias, enquadramentos nas NRs, prazos do Plano de Ação, avaliação de riscos evidentes ou graves e iminentes e guarda oficial do histórico do PGR (20 anos) pertence exclusivamente à **CONTRATANTE** e aos seus responsáveis técnicos legalmente habilitados.

---

## CLÁUSULA 2 — PLANO, PREÇO, RENOVAÇÃO E TRANSPARÊNCIA (CDC)
2.1. Pelos serviços contratados no plano `[PREENCHER: Essencial Local / Profissional Nuvem / Consultoria Plus]`, a CONTRATANTE pagará:
- Taxa única de implantação/configuração inicial: **R\$ `[PREENCHER]`**;
- Mensalidade recorrente: **R\$ `[PREENCHER]`**, com vencimento todo dia `[PREENCHER]` de cada mês.

2.2. **Zero taxas escondidas:** Não há cobrança por "vidas ativas" gerenciadas pela CONTRATANTE. Eventual contratação de armazenamento adicional além da franquia de `[PREENCHER — ex.: 10 GB]` ou customizações exclusivas sob demanda será sempre orçada e aprovada previamente por escrito.

2.3. **Renovação e Cancelamento Simplificado:** A licença renova-se automaticamente a cada mês pelo mesmo valor (reajustado anualmente pelo IPCA, mediante aviso prévio de 30 dias). A CONTRATANTE pode solicitar o cancelamento a qualquer momento pelo e-mail `[PREENCHER E-MAIL]` ou WhatsApp oficial `[PREENCHER TELEFONE]`, sem multa rescisória após o período mínimo `[PREENCHER: sem fidelidade / ou indicar prazo se houver]`, de forma tão simples quanto a contratação.

2.4. **Direito de Arrependimento (CDC — Art. 49):** Nas contratações realizadas à distância (online/WhatsApp), a CONTRATANTE tem direito ao cancelamento e reembolso integral dos valores pagos em até **7 (sete) dias corridos** a contar da contratação/ativação.

---

## CLÁUSULA 3 — DISPONIBILIDADE E OPERAÇÃO OFFLINE
3.1. O aplicativo opera em modo **offline-first**, permitindo a continuidade das vistorias mesmo sem conexão à internet. No plano com sincronização em nuvem, a infraestrutura utiliza serviços de terceiros (Supabase Inc.), não sendo garantido tempo de disponibilidade (uptime) absoluto ou ininterrupto em caso de falhas externas de telecomunicações ou manutenção programada.

---

## CLÁUSULA 4 — PROTEÇÃO DE DADOS PESSOAIS (LGPD — LEI Nº 13.709/2018)
4.1. **Papéis das Partes:**
- A **CONTRATANTE** atua como **CONTROLADORA** dos dados pessoais de seus colaboradores, vistoriadores e representantes das empresas por ela atendidas, sendo responsável por definir a base legal do tratamento e prestar informações aos titulares.
- A **FORNECEDORA** atua estritamente como **OPERADORA** (exclusivamente nos planos com nuvem), tratando os dados apenas para viabilizar o armazenamento isolado (`tenant_id` / Row Level Security) e a sincronização solicitada pela CONTRATANTE. No modo **100% offline / Wi-Fi Local**, a FORNECEDORA não tem acesso aos dados.

4.2. **Proibição de uso para Inteligência Artificial e Marketing:** Os dados inseridos no sistema pela CONTRATANTE **nunca** serão vendidos, compartilhados para fins publicitários ou utilizados para treinar modelos de Inteligência Artificial.

4.3. **Restrição a Dados Sensíveis de Saúde (Bloco Psicossocial):** A CONTRATANTE compromete-se a orientar sua equipe a registrar no módulo NR-1 / Psicossocial apenas condições organizacionais e ambientais de trabalho, **vedado o registro de nomes ou diagnósticos clínicos individuais de saúde mental** nos campos livres do aplicativo.

4.4. **Suboperador de Nuvem (quando contratado plano com Nuvem):** A infraestrutura em nuvem utiliza a **Supabase Inc.** (PostgreSQL, Autenticação e Storage privado isolado por pasta do tenant), protegida por criptografia em trânsito (HTTPS/TLS) e controle de acesso por usuário.

4.5. **Incidentes de Segurança (ANPD):** Caso a FORNECEDORA identifique incidente de segurança na infraestrutura em nuvem que possa acarretar risco ou dano relevante aos titulares, comunicará a CONTRATANTE em até **24 (vinte e quatro) horas úteis**, fornecendo as informações técnicas necessárias para que a Controladora cumpra a comunicação à ANPD e aos titulares no prazo legal (Resolução CD/ANPD nº 15/2024).

4.6. **Portabilidade e Exclusão no Encerramento:** Em caso de cancelamento, a CONTRATANTE terá **30 (trinta) dias corridos** para exportar integralmente seus dados locais e relatórios PDF. Após esse prazo, os registros da consultoria armazenados na nuvem da FORNECEDORA serão excluídos definitivamente, salvo obrigação legal de retenção.

4.7. **Encarregado de Dados / Canal de Privacidade:**
- Fornecedora: `[PREENCHER E-MAIL DPO FORNECEDORA]`
- Contratante: `[PREENCHER E-MAIL DPO CONTRATANTE]`

---

## CLÁUSULA 5 — PROPRIEDADE INTELECTUAL
5.1. O código-fonte, a arquitetura e a marca do software pertencem à FORNECEDORA. Os relatórios PDF gerados, fotos de evidência, cadastros de clientes e logotipos pertencem integralmente à CONTRATANTE.

---

## ASSINATURAS
Local e data: `[PREENCHER CIDADE/UF]`, ____ de _______________ de 20____.

__________________________________________________  
**FORNECEDORA:** `[PREENCHER]` — CNPJ `[PREENCHER]`

__________________________________________________  
**CONTRATANTE:** `[PREENCHER]` — CNPJ `[PREENCHER]`
