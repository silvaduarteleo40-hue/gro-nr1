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
