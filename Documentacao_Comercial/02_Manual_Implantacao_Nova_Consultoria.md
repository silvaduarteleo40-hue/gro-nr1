# 02 — Manual de Implantação (Onboarding de Nova Consultoria em 15 Minutos)

Este roteiro padroniza a ativação de cada nova consultoria cliente no modelo **White-Label + Nuvem Multi-Tenant (Modelo B)**.

---

## Pré-requisitos recebidos do novo cliente
- [ ] Razão Social / Nome Fantasia e CNPJ
- [ ] Endereço completo, telefone/WhatsApp e e-mail institucional
- [ ] Contato de Privacidade / Encarregado de Dados (DPO)
- [ ] Nome, cargo e registro (CREA/MTE) do Responsável Técnico padrão
- [ ] Logotipo oficial em **PNG com fundo transparente**
- [ ] Limite técnico de dias para retorno de não conformidade (padrão: `30` dias)
- [ ] Lista inicial de usuários (nome, e-mail para login na nuvem e perfil `ADM` ou `VISTORIADOR`)

---

## Etapa 1 — Provisionar o Tenant no Supabase (apenas para planos com Nuvem)
*(Presume que o script [schema.sql](file:///c:/Users/leona/OneDrive/Documentos/Meus_docs/projetos/GER.%20RISCO%20OCUP/supabase/schema.sql) v2.0 já foi executado uma única vez no seu projeto Supabase.)*

1. No **SQL Editor** do Supabase, cadastre a nova consultoria e anote o `id` (UUID) retornado:
   ```sql
   INSERT INTO public.tenants (
       company_name, cnpj, address, phone, email, dpo_contact,
       tech_responsible, tech_role, tech_registry, max_return_days
   ) VALUES (
       'NOME DA CONSULTORIA LTDA',
       '00.000.000/0001-00',
       'ENDEREÇO COMPLETO',
       '(00) 0000-0000',
       'contato@consultoria.com.br',
       'privacidade@consultoria.com.br',
       'NOME DO RESPONSÁVEL TÉCNICO',
       'Engenheiro de Segurança do Trabalho',
       'CREA-XX 000000',
       30
   ) RETURNING id;
   ```
2. Em **Authentication → Users**, crie o usuário do **ADM** da consultoria (e-mail e senha temporária) e copie o `User UID`.
3. No **SQL Editor**, vincule o usuário ao tenant recém-criado em `public.profiles`:
   ```sql
   INSERT INTO public.profiles (id, tenant_id, username, full_name, role, registry)
   VALUES (
       '<USER_UID_DO_AUTH>',
       '<TENANT_UUID_RETORNADO>',
       'admin',
       'NOME DO ADM',
       'ADM',
       'CREA-XX 000000'
   );
   ```
4. Repita os passos 2 e 3 para cada `VISTORIADOR` da consultoria (usando `role = 'VISTORIADOR'`).

---

## Etapa 2 — Instalação no PC da Consultoria (Windows)
1. Crie uma pasta limpa (ex.: `C:\GRO_NR1\`) e copie o executável `FGS_GRO_NR1.exe` *(ou renomeado para o nome da consultoria, ex.: `ConsultoriaX_GRO_NR1.exe`)*.
2. Na primeira abertura:
   - Se o Windows SmartScreen avisar, clique em **Mais informações → Executar assim mesmo**.
   - Leia e marque a caixa do **Termo de Uso e Política de Privacidade (LGPD)**.
   - Crie o **Administrador Inicial (ADM)** definindo senha e **Palavra de Recuperação**.
3. Acesse **Empresa e Privacidade**:
   - Preencha todos os dados cadastrais, e-mail institucional, DPO e limite de dias de retorno.
   - Clique em **Selecionar PNG**, escolha a logo oficial da consultoria e clique em **Salvar Configurações da Empresa**.
4. Acesse **Editor do Checklist NR-1**:
   - Clique em **`📥 Carregar Modelos (NR-10 / NR-12 / NR-23 / NR-35)`** se a consultoria quiser os blocos auxiliares prontos.
   - Ajuste ou crie blocos extras conforme o segmento do cliente.

---

## Etapa 3 — Configuração da Sincronização e do APK Android
1. **No PC (aba Sincronização):**
   - **Modo Wi-Fi Local:** basta clicar em *Iniciar Servidor Wi-Fi Local* e ler o QR Code no celular na mesma rede.
   - **Modo Nuvem (Supabase):** informar a URL pública do seu projeto Supabase, a chave pública (`anon key`) e o e-mail/senha criados na Etapa 1, depois clicar em **Sincronizar com Supabase Agora**.
2. **No Celular Android do Vistoriador:**
   - Instale o `.apk` (`GRO_NR1_Campo_APK` baixado da aba *Actions* do GitHub) ou abra direto pelo QR Code no navegador do celular (PWA).
   - Aceite o Termo LGPD, faça o primeiro sync para baixar visitas, blocos e ações SGG, e teste 1 vistoria de homologação.

---

## Etapa 4 — Teste de Aceite Final com o Cliente (Checklist de Entrega)
- [ ] Cadastrar 1 empresa cliente de teste e importar 1 planilha `.xlsx` (SGG ou similar)
- [ ] Agendar 1 visita no Calendário e abrir como Vistoriador confirmando a **trava de data**
- [ ] Conferir ordem: **SGG → NR-1 → Bloco Auxiliar (`+ Outras NRs`)**
- [ ] Anexar 1 foto confirmando carimbo de data/hora/setor
- [ ] Assinar (dupla) com Data de Retorno e gerar o **PDF** conferindo logo, gráfico empilhado, rodapé e visita de retorno criada no Calendário
- [ ] Confirmar funcionamento do **Dashboard Gerencial** com filtro por empresa
- [ ] Se plano com Nuvem: sincronizar e confirmar no Storage do Supabase que os arquivos ficaram isolados em `gro-evidencias/{tenant_id}/...`

---

## Suspensão ou Cancelamento de Tenant (Gestão SaaS)
Para suspender imediatamente o acesso à nuvem de uma consultoria sem apagar os dados (dando prazo contratual de exportação):
```sql
UPDATE public.tenants
SET plan_status = 'SUSPENSO', active = FALSE, updated_at = NOW()
WHERE id = '<TENANT_UUID>';
```
*(A função `current_tenant_id()` do RLS bloqueia automaticamente todos os usuários daquela consultoria no instante da atualização.)*
