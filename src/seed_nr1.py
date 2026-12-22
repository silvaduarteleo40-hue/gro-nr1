"""
Checklist base da NR-1 (GRO / PGR — atualizado pela Portaria MTE nº 1.419/2024)
contemplando os 3 blocos selecionados pela FGS Engenharia no Escopo Inicial.
"""

DEFAULT_NR1_BLOCKS = [
    {
        "code": "B1",
        "title": "1. Governança do GRO/PGR e Trabalhadores",
        "description": "Formalização do GRO/PGR, acesso documental, consulta aos trabalhadores, capacitação básica e direito de recusa (NR-1 itens 1.4 e 1.5).",
        "items": [
            ("1.1", "A organização implementou formalmente o Gerenciamento de Riscos Ocupacionais (GRO) materializado no PGR?"),
            ("1.2", "O PGR (Inventário de Riscos e Plano de Ação) está datado, assinado por responsável e acessível aos trabalhadores e à fiscalização?"),
            ("1.3", "Os trabalhadores (e a CIPA, quando houver) são consultados no processo de identificação de perigos e avaliação de riscos?"),
            ("1.4", "Os trabalhadores receberam orientações e noções básicas sobre o GRO, os riscos de sua atividade e as medidas de prevenção adotadas?"),
            ("1.5", "O direito de recusa diante de risco grave e iminente está formalmente comunicado e garantido aos trabalhadores?"),
            ("1.6", "As ordens de serviço (OS) de segurança e saúde no trabalho estão atualizadas e com ciência registrada dos colaboradores?"),
        ],
    },
    {
        "code": "B2",
        "title": "2. Identificação de Perigos e Inventário de Riscos",
        "description": "Levantamento de agentes físicos, químicos, biológicos, de acidentes, ergonômicos, fatores de risco psicossociais (Portaria 1.419/2024), perigos externos e riscos evidentes.",
        "items": [
            ("2.1", "Os ambientes, processos e atividades de trabalho estão claramente caracterizados no Inventário de Riscos?"),
            ("2.2", "Foram identificados os agentes físicos (ruído, calor, vibração, radiações, etc.) presentes nos setores avaliados?"),
            ("2.3", "Foram identificados os agentes químicos (poeiras, fumos, névoas, gases, vapores, produtos químicos com FISPQ/FDS)?"),
            ("2.4", "Foram identificados os agentes biológicos aplicáveis às atividades executadas no local?"),
            ("2.5", "Foram identificados os riscos de acidentes/mecânicos (máquinas, eletricidade, queda, arranjo físico, incêndio, armazenamento)?"),
            ("2.6", "Foram avaliados os fatores de riscos ergonômicos (postura, esforço físico, repetitividade, mobiliário e condições ambientais)?"),
            ("2.7", "Foram identificados e avaliados os fatores de risco psicossociais relacionados ao trabalho (sobrecarga, ritmo excessivo, metas, falta de autonomia, suporte da liderança, conflitos e assédio)?"),
            ("2.8", "Foram mapeados eventuais perigos externos previsíveis (no entorno/limites da organização) que possam impactar os trabalhadores?"),
            ("2.9", "Riscos ocupacionais evidentes (óbvios e sem controle) observados em campo possuem medida imediata de correção ou interdição preventiva?"),
        ],
    },
    {
        "code": "B3",
        "title": "3. Plano de Ação e Controles (Bloco 4 NR-1)",
        "description": "Hierarquia de medidas de prevenção, definição de responsáveis, cronograma, acompanhamento e comprovação de ações finalizadas.",
        "items": [
            ("3.1", "O Plano de Ação contempla medidas de prevenção para todos os riscos identificados que requerem controle?"),
            ("3.2", "As medidas adotadas respeitam a hierarquia de controles (eliminação, proteção coletiva/engenharia, medidas administrativas e, por fim, EPI)?"),
            ("3.3", "Cada ação preventiva/corretiva possui responsável nominalmente definido e prazo/cronograma de execução?"),
            ("3.4", "Existem formas definidas de acompanhamento e aferição da eficácia das medidas implementadas?"),
            ("3.5", "As ações já concluídas possuem evidência de encerramento e atualização formal no histórico do Plano de Ação?"),
            ("3.6", "Os EPIs fornecidos possuem Certificado de Aprovação (CA) válido, ficha de entrega assinada e treinamento de uso/conservação?"),
        ],
    },
]

AUXILIARY_NR_TEMPLATES = [
    {
        "code": "NR10",
        "title": "NR-10 — Segurança em Instalações e Serviços em Eletricidade",
        "description": "Verificação de quadros elétricos, sinalização, aterramento, bloqueio/etiquetagem e prontuário elétrico.",
        "items": [
            ("NR10.1", "Os quadros elétricos possuem identificação de circuitos, sinalização de perigo de choque e acesso desobstruído?"),
            ("NR10.2", "As partes energizadas expostas estão protegidas contra contato acidental e os painéis permanecem fechados/trancados?"),
            ("NR10.3", "Os dispositivos de proteção (disjuntores, DR, aterramento) estão íntegros e compatíveis com as cargas instaladas?"),
            ("NR10.4", "Trabalhadores autorizados a intervir em eletricidade possuem treinamento NR-10 válido e EPIs dielétricos adequados?"),
        ],
    },
    {
        "code": "NR12",
        "title": "NR-12 — Segurança no Trabalho em Máquinas e Equipamentos",
        "description": "Proteções fixas/móveis, dispositivos de parada de emergência, intertravamento e capacitação de operadores.",
        "items": [
            ("NR12.1", "As zonas de perigo das máquinas (polias, correias, engrenagens, lâminas, prensas) possuem proteções fixas ou móveis intertravadas?"),
            ("NR12.2", "Os dispositivos de parada de emergência (botão cogumelo) estão instalados em locais acessíveis, sinalizados e funcionando?"),
            ("NR12.3", "As máquinas possuem procedimentos operacionais de segurança, sinalização de risco e manutenção preventiva registrada?"),
            ("NR12.4", "Os operadores de máquinas possuem capacitação documentada conforme NR-12?"),
        ],
    },
    {
        "code": "NR23",
        "title": "NR-23 — Proteção Contra Incêndios e Emergências",
        "description": "Extintores, hidrantes, saídas de emergência, iluminação, sinalização fotoluminescente e AVCB/CLCB.",
        "items": [
            ("NR23.1", "Os extintores de incêndio estão dentro da validade, pressurizados, desobstruídos e com sinalização de solo/parede?"),
            ("NR23.2", "As rotas de fuga e saídas de emergência estão livres, sinalizadas com placas fotoluminescentes e com portas abrindo no sentido da saída?"),
            ("NR23.3", "Os sistemas de iluminação de emergência, alarme e hidrantes (quando aplicáveis) estão operantes e testados?"),
            ("NR23.4", "O AVCB / CLCB está vigente e há brigada de incêndio treinada compatível com o grau de risco da edificação?"),
        ],
    },
    {
        "code": "NR35",
        "title": "NR-35 — Trabalho em Altura",
        "description": "Análise de Risco (AR), Permissão de Trabalho (PT), pontos de ancoragem, SPIQ e capacitação válida.",
        "items": [
            ("NR35.1", "Atividades acima de 2,0 m possuem Análise de Risco (AR) e Permissão de Trabalho (PT) emitidas antes do início?"),
            ("NR35.2", "Os sistemas de proteção contra quedas (cinto paraquedista, talabarte/trava-quedas, linha de vida) estão inspecionados e com CA válido?"),
            ("NR35.3", "Os pontos de ancoragem e guarda-corpos oferecem resistência adequada e proteção coletiva prioritária?"),
            ("NR35.4", "Os trabalhadores executantes possuem treinamento NR-35 válido e ASO com aptidão explícita para trabalho em altura?"),
        ],
    },
]
