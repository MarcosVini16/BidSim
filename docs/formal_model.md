# Modelo formal — BidSim (CP3)

Modelo de especificação do protótipo (livro, seção 5.3): estados, perceptos, ações,
protocolos, invariantes e métricas, cada um com a contraparte executável e o teste que o
verifica. Métricas em `metrics.yaml`; protocolos em `protocols.yaml`.

## 1. Sistema

`BidSim = ⟨Ag, E, I⟩`

- **Ag** (agentes): `N` licitantes (reativo, BDI, LLM), 1 Pregoeiro, 1 Controle.
- **E** (ambiente): `Tender` (máquina de estados do certame, regra de preço, prazos, placar,
  adjudicação), `EventBus` (barramento com permissões e a ata) e a **natureza** no `Runner`
  (custos reais e estimados, capacidade, documentação). O ambiente faz aritmética; não julga.
- **I** (interações): catálogo de atos (`src/models/acts.py`) + protocolos (`protocols.yaml`).

Não há tools externas nem base de conhecimento (CP7 e CP8 fora do escopo, ver
`docs/CHECKPOINTS.md`). O provedor LLM é componente opcional: sem chave, o `MockLLMClient`
imita respostas (sem rede).

## 2. Papéis

| Papel | Objetivo | Percebe | Ações | Atua em |
| --- | --- | --- | --- | --- |
| Licitante | lucro (preço − custo real) | edital, fase, placar, rejeições próprias, resultado, atos do Pregoeiro endereçados a ele, custo **estimado** próprio, custo real só se vencer | propor, cobrir, abster-se, desistir, aceitar/contrapropor/recusar, justificar custo, entregar documentos | propostas, disputa, julgamento |
| Pregoeiro | certame íntegro e concluído na legalidade | classificação, valor de referência (mesmo sigiloso), limiar, respostas | negociar, pedir diligência, aceitar/desclassificar, convocar, habilitar/inabilitar, declarar fracasso | julgamento |
| Controle | detectar irregularidade | só a ata de auditoria (com `rationale`); **não** vê custos privados nem gabarito | emitir alerta (gravidade, regra, evidência, recomendação), concluir auditoria | controle (ou depois, por `replay`) |
| Ambiente | executar as regras do edital | tudo que chega ao barramento | publicar edital/fase/placar/resultado, validar, adjudicar | todas as fases |

A Área demandante foi removida como agente: o edital é configuração de entrada
(`TenderConfig`).

## 3. Estado

| Elemento | Onde | Observação |
| --- | --- | --- |
| Fase, prazos, relógio | `Tender.current_phase`, `phase_start_tick`, `SimulationClock` | só o ambiente muda |
| Placar e classificação | `Tender.leaderboard`, `ranking`, `prices` | `prices` = preço vigente após negociação |
| Conversas | `ConversationTracker` (ambiente e Pregoeiro, cada um com o seu) | estados de `protocols.yaml` |
| Eliminações | `disqualified`, `inhabilitated` | com motivo |
| Crenças do licitante | `beliefs`, `CompetitorModel`, `cost_bias`, `benchmark_belief` | BDI; LLM usa histórico e lições |
| Natureza | `Runner.logs` (`TenderLog`) | custos reais/estimados, documentos; **fora da ata** |
| Ata | `EventBus.history` + JSONL (`TenderRecord`) | append-only; base da auditoria |

## 4. Subconjunto da Lei 14.133/2021 modelado

| Modelado | Simplificação |
| --- | --- |
| Pregão, critério menor preço, modos aberto e fechado (art. 56) | disputa por ticks; identidade visível no placar |
| Orçamento sigiloso (art. 24) | só o Pregoeiro conhece; revelado no resultado |
| Negociação com o primeiro colocado (art. 61) | política do Pregoeiro: sempre negocia (2% ou o valor de referência), até 2 rodadas |
| Inexequibilidade (art. 59) com diligência (entendimento do TCU: presunção relativa) | limiar = 75% do valor de referência, parametrizável; custo declarado = custo estimado |
| Habilitação após julgamento, convocação do próximo | documentação = sorteio da natureza |
| Certame deserto e fracassado | — |
| **Fora**: impugnação, recurso, homologação, ME/EPP (empate ficto), Área demandante | ver `README.md`, limitações |

## 5. Invariantes (verificados em `tests/invariants.py`)

| Invariante | Teste |
| --- | --- |
| Nenhum licitante assina tópico de propostas seladas ou incidentes | `check_season`, `test_bidder_cannot_read_sealed_proposals_ranking_or_incidents` |
| Todo ato da ata está no catálogo e foi enviado por papel autorizado; ato privado tem destinatário | `check_season` |
| A sequência de fases de cada certame é um caminho do protocolo `certame` e termina em `closed` | `check_season`, `test_phase_path_checker` |
| Toda conversa de julgamento da ata é aceita pelo `ProtocolSpec` | `replay_conversations` |
| Adjudicado ≤ valor de referência (senão fracassado) | `check_season` |
| Adjudicação sem vício ⇒ existe `habilitate` do vencedor | `check_season` |
| Todo alerta do Controle cita IDs de evento que existem na ata | `check_season`, `test_alert_requires_evidence` |
| Mesma semente ⇒ mesma temporada (inclusive alertas) | `test_same_seed_same_season_including_alerts`, `test_same_seed_is_reproducible` |

## 6. Caminho nominal e caminhos de falha

O caminho nominal e cada caminho de falha estão em `docs/protocolo.md` (seções 4–6), cada um
ligado ao teste correspondente.
