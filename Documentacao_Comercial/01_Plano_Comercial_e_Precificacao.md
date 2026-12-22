# 01 — Plano Comercial e Precificação (White-Label)

**Produto:** Copiloto de Campo GRO NR-1 (Desktop Windows `.exe` + Coletor Mobile Android `.apk`/PWA + Sincronização Híbrida Wi-Fi / Nuvem Multi-Tenant)  
**Posicionamento:** Camada de execução presencial offline-first para consultorias de SST — **complementa** ERPs de escritório (SGG, SOC, RSData), sem cobrar por "vidas ativas".

---

## 1. Qual dor real o produto resolve (sem exageros)
Consultorias pequenas e médias de Engenharia de Segurança e Medicina do Trabalho costumam ter um ERP de retaguarda para eSocial/ASOs/PGR, mas travam no momento da visita presencial:
- Dentro de fábricas, galpões, cozinhas industriais e zonas rurais sem sinal, o técnico volta para a **prancheta + fotos soltas no WhatsApp + horas de redigitação no escritório**.
- O cliente final recebe um documento genérico dias depois e enxerga SST como "papelada obrigatória".
- ERPs tradicionais cobram por **vidas gerenciadas**, comprimindo a margem de quem atende micro e pequenas empresas.

### O que o produto entrega em campo (fatos comprováveis na demonstração)
1. **Importação do Plano de Ação (`.xlsx`)** exportado de sistemas como o SGG — auditado **primeiro** na visita, seguido do checklist NR-1 e de **blocos auxiliares de outras NRs** (`NR-10`, `NR-12`, `NR-23 Incêndio`, `NR-35` ou customizados) selecionáveis apenas quando o risco existe naquela planta.
2. **Operação 100% offline-first** (Desktop + Android) com sincronização por **Wi-Fi Local (QR Code + PIN + SHA-256)** ou **Nuvem Multi-Tenant (Supabase com RLS por empresa)**.
3. **Governança para o dono da consultoria (ADM):** cadastro de clientes, calendário de visitas programadas e extraordinárias, **trava de data para o vistoriador no dia agendado**, log de auditoria e **Dashboard Gerencial** com filtro por cliente.
4. **Malha fechada na hora da visita:** fotos com carimbo automático de data/hora/setor, aviso **Checklist Humanizado (NR-1 / LGPD)** no bloco psicossocial, **Assinatura Dupla** na tela, **Agendamento Automático da Visita de Retorno** dentro do limite definido pelo ADM e **Relatório PDF White-Label** pronto para enviar no WhatsApp ainda na empresa.

---

## 2. Estrutura Sugerida de Precificação (sem taxa por vida)
*(Valores de referência para validação na sua região — ajuste conforme o perfil da consultoria.)*

| Plano | Perfil Indicado | Setup / Implantação (único) | Mensalidade Recorrente | O que inclui |
|---|---|---|---|---|
| **Essencial Local** | Consultor autônomo / 1 notebook | `[PREENCHER — ex.: R$ 490]` | `[PREENCHER — ex.: R$ 97/mês]` *(ou licença anual)* | `.exe` White-Label + App Mobile via Wi-Fi Local (sem nuvem) + atualizações |
| **Profissional Nuvem** | Consultoria com 2 a 5 vistoriadores | `[PREENCHER — ex.: R$ 890]` | `[PREENCHER — ex.: R$ 247/mês]` | Tudo do Essencial + Banco Nuvem Multi-Tenant isolado (`tenant_id`) + Auto-Sync 4G + Dashboard unificado |
| **Consultoria Plus** | Equipe acima de 5 vistoriadores | `[PREENCHER — ex.: R$ 1.490]` | `[PREENCHER — ex.: R$ 447/mês]` | Tudo do Profissional + até 15 usuários + apoio na montagem de blocos auxiliares sob medida |

### Atenção à margem (custo de infraestrutura)
- **Supabase Pro (~US\$ 25/mês):** com 1 a 2 clientes no plano *Profissional Nuvem* você já paga 100% da infraestrutura na nuvem; a partir do 3º cliente, a margem líquida escala alto.
- **Armazenamento de fotos (20 anos NR-1):** cada foto comprimida ocupa ~150–250 KB. Mesmo com 100 fotos/mês por consultoria (~25 MB/mês = ~300 MB/ano), o custo de Storage é baixo, mas vale estipular franquia clara no contrato (ex.: até 10 GB inclusos por consultoria, com adicional sob demanda).

---

## 3. Roteiro de Demonstração Real (10 minutos — sem slides)
Não venda com PowerPoint. Abra o programa na frente do dono da consultoria:
1. **Minutos 0–2 (Identidade):** mostre *Empresa e Privacidade* (logo, CNPJ, limite técnico de retorno em dias) e o **Dashboard Gerencial** com filtro por cliente.
2. **Minutos 2–4 (Ponte com o ERP atual):** importe uma planilha `.xlsx` real de Plano de Ação do SGG para uma empresa cadastrada — mostre as ações aparecendo **primeiro** na vistoria.
3. **Minutos 4–7 (Execução de Campo):** percorra 2 itens SGG + 1 item psicossocial NR-1 (mostrando o aviso LGPD) + clique em **`+ Outras NRs`** e ative `NR-12` ou `NR-23`. Anexe 1 foto (mostrando o carimbo automático).
4. **Minutos 7–10 (Fechamento & Valor):** abra **Resumo / Assinar / PDF**, mostre a sugestão automática de **Data de Retorno**, assine na tela (dupla), clique em **Gerar PDF** e abra o relatório pronto com gráfico empilhado, fotos e assinaturas.

**Fechamento sugerido (Piloto Pago ou Teste Assistido de 14 dias):**
> *"Coloca na mão de um técnico seu em 2 visitas reais esta semana. Se não economizar pelo menos metade do tempo de relatório e impressionar o seu cliente na entrega do PDF, não precisa contratar."*
