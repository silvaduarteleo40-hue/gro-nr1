# 01 — Plano Comercial e Precificação (White-Label)

**Produto:** Copiloto de Campo GRO NR-1 (Desktop Windows `.exe` único com Chave de Ativação + PWA Offline Instalável para Android e iPhone + Sincronização Automática em Nuvem Multi-Tenant)  
**Posicionamento:** Camada de execução presencial offline-first para consultorias de SST — **complementa** ERPs de escritório (SGG, SOC, RSData), sem cobrar por "vidas ativas".

---

## 1. Qual dor real o produto resolve (sem exageros)
Consultorias pequenas e médias de Engenharia de Segurança e Medicina do Trabalho costumam ter um ERP de retaguarda para eSocial/ASOs/PGR, mas travam no momento da visita presencial:
- Dentro de fábricas, galpões, cozinhas industriais e zonas rurais sem sinal, o técnico volta para a **prancheta + fotos soltas no WhatsApp + horas de redigitação no escritório**.
- O cliente final recebe um documento genérico dias depois e enxerga SST como "papelada obrigatória".
- ERPs tradicionais cobram por **vidas gerenciadas**, comprimindo a margem de quem atende micro e pequenas empresas.

### O que o produto entrega em campo (fatos comprováveis na demonstração)
1. **Importação do Plano de Ação (`.xlsx`)** exportado de sistemas como o SGG — auditado **primeiro** na visita, seguido do checklist NR-1 e de **blocos auxiliares de outras NRs** (`NR-10`, `NR-12`, `NR-23 Incêndio`, `NR-35` ou customizados) selecionáveis apenas quando o risco existe naquela planta.
2. **Operação 100% offline-first (Desktop + PWA Android/iPhone):** o técnico aponta a câmera para o QR Code gerado pelo PC, toca em *"Adicionar à tela inicial"* (sem Play Store, sem APK, atualiza sozinho) e trabalha em modo avião dentro da fábrica; assim que pega sinal 4G/Wi-Fi, sincroniza automaticamente com a **Nuvem Multi-Tenant (Supabase com RLS isolado por consultoria)** e com o PC do escritório (Auto-Sync 60s).
3. **Governança para o dono da consultoria (ADM):** cadastro de clientes, criação de novos vistoriadores (PC + Nuvem em 1 clique), calendário de visitas programadas e extraordinárias, **trava de data para o vistoriador no dia agendado**, log de auditoria e **Dashboard Gerencial** com filtro por cliente.
4. **Malha fechada na hora da visita:** fotos com carimbo automático de data/hora/setor, aviso **Checklist Humanizado (NR-1 / LGPD)** no bloco psicossocial, **Assinatura Dupla** na tela, **Agendamento Automático da Visita de Retorno** dentro do limite definido pelo ADM e **Relatório PDF White-Label** pronto para enviar no WhatsApp ainda na empresa.

---

## 2. Estrutura de Planos e Diferenciais Reais (sem taxa por vida)
*(Valores de referência para validação na sua região — ajuste conforme o perfil da consultoria.)*

| Plano | Perfil Indicado | Setup / Implantação (único) | Mensalidade Recorrente | Capacidade & Armazenamento |
|---|---|---|---|---|
| **Essencial** | Consultor autônomo | `[PREENCHER — ex.: R$ 490]` | `[PREENCHER — ex.: R$ 127/mês]` *(ou anual)* | 1 usuário • 2 GB de evidências na nuvem |
| **Profissional** *(Carro-chefe)* | Consultoria em operação | `[PREENCHER — ex.: R$ 890]` | `[PREENCHER — ex.: R$ 247/mês]` | Até 5 usuários • 10 GB de evidências |
| **Consultoria Plus** | Operação em escala | `[PREENCHER — ex.: R$ 1.490]` | `[PREENCHER — ex.: R$ 447/mês]` | Até 15 usuários • 30 GB de evidências |

### Matriz de Funcionalidades por Plano (Chave de Ativação)

| Recurso / Diferencial | Essencial | Profissional | Consultoria Plus |
|---|:---:|:---:|:---:|
| Checklist NR-1 + Olhar Humanizado (LGPD) + Fotos carimbadas | Sim | Sim | Sim |
| Assinatura Dupla + Agendamento de Retorno + PDF White-Label | Sim | Sim | Sim |
| PWA Offline (Android e iPhone) + Banco Nuvem isolado (RLS) | Sim (1 usuário) | Sim (até 5) | Sim (até 15) |
| Atualizações automáticas (PWA + aviso 1-clique no `.exe`) | Sim | Sim | Prioritária |
| **Importação de Plano de Ação (`.xlsx` SGG / ERPs)** | — | **Sim** | **Sim** |
| **Blocos Auxiliares de Outras NRs** (`NR-10/12/23/35` + customizados) | — | **Sim** | **Sim** |
| **Dashboard Gerencial por Cliente + Auditoria de Equipe (ADM)** | — | **Sim** | **Sim** |
| **Cadastro de vistoriadores (PC + Nuvem) + Trava de data em campo** | — | **Sim** | **Sim** |
| **Montagem de checklists sob medida + Exportação em lote (auditoria)** | — | — | **Sim** |
| **Suporte técnico prioritário via WhatsApp com SLA dedicado** | — | Horário comercial | **Prioritário (SLA)** |

---

## 3. Licenciamento (Chave de Ativação) e Atualizações
- **Executável único + Chave de Ativação:** o cliente recebe sempre o mesmo instalador/executável (`FGS_GRO_NR1.exe`) junto com uma **Chave de Ativação exclusiva do seu plano** (`ESSENCIAL`, `PROFISSIONAL` ou `PLUS`), vinculada à consultoria (`tenant_id`) na nuvem com cache local para uso offline.
- **Upgrade sem reinstalar:** se um cliente do plano *Essencial* crescer e migrar para o *Profissional*, basta atualizar a chave/plano — os módulos extras (SGG, Outras NRs, Dashboard Multi-técnico) são liberados imediatamente sem perder nenhum histórico.
- **Atualizações sem fricção:**
  - **PWA (celular):** atualiza automaticamente ao abrir com internet.
  - **Desktop (`.exe`):** aviso automático dentro do programa sempre que houver nova versão disponível, com atualização em 1 clique e verificação de integridade (`SHA-256`), preservando 100% dos dados locais e PDFs.

### Atenção à margem (custo de infraestrutura — Modelo B SaaS)
- **Supabase Pro (~US\$ 25/mês):** com 1 a 2 clientes no plano *Profissional* você já paga 100% da infraestrutura na nuvem; a partir do 3º cliente, a margem líquida escala alto.
- **Armazenamento de fotos (20 anos NR-1):** cada foto comprimida ocupa ~150–250 KB (~25 MB/mês para 100 fotos/mês = ~300 MB/ano). As franquias de 2 GB / 10 GB / 30 GB atendem com folga e protegem contra uso abusivo (com pacote adicional sob demanda).

---

## 4. Roteiro de Demonstração Real (10 minutos — sem slides)
Não venda com PowerPoint. Abra o programa na frente do dono da consultoria:
1. **Minutos 0–2 (Identidade e Gestão):** mostre *Empresa e Privacidade* (logo, CNPJ, limite técnico de retorno em dias) e o **Dashboard Gerencial** com filtro por cliente.
2. **Minutos 2–4 (Ponte com o ERP atual):** importe uma planilha `.xlsx` real de Plano de Ação do SGG para uma empresa cadastrada — mostre as ações aparecendo **primeiro** na vistoria.
3. **Minutos 4–7 (Execução de Campo + Celular):** percorra 2 itens SGG + 1 item psicossocial NR-1 (mostrando o aviso LGPD) + clique em **`+ Outras NRs`** e ative `NR-12` ou `NR-23`; mostre o PWA no celular abrindo offline pelo QR Code do PC e sincronizando em segundos.
4. **Minutos 7–10 (Fechamento & Valor):** abra **Resumo / Assinar / PDF**, mostre a sugestão automática de **Data de Retorno**, assine na tela (dupla), clique em **Gerar PDF** e abra o relatório pronto com gráfico empilhado, fotos e assinaturas.

**Fechamento sugerido (Piloto Pago ou Teste Assistido de 14 dias):**
> *"Coloca na mão de um técnico seu em 2 visitas reais esta semana. Se não economizar pelo menos metade do tempo de relatório e impressionar o seu cliente na entrega do PDF, não precisa contratar."*
