# Modelo formal — BidSim (CP3)

Modelo de especificação do protótipo (livro, seção 5.3): estados, perceptos, ações,
protocolos, invariantes e métricas, cada um com a contraparte executável e o teste que o
verifica. Métricas em `metrics.yaml`; protocolos em `protocols.yaml`.

## 1. Sistema

`BidSim = ⟨Ag, E, I⟩`

- **Ag** (agentes): `N` licitantes (reativo, BDI, LLM), 1 Pregoeiro (BDI), 1 Controle (BDI).
- **E** (ambiente): `Tender` (máquina de estados do certame, regra de preço, prazos, placar,
  adjudicação), `EventBus` (barramento com permissões e a ata) e a **natureza** no `Runner`
  (custos reais e estimados, capacidade, documentação). O ambiente faz aritmética; não julga.
- **I** (interações): catálogo de atos (`src/models/acts.py`) + protocolos (`protocols.yaml`).

Não há tools externas nem base de conhecimento (CP7 e CP8 fora do escopo, ver
`docs/CHECKPOINTS.md`). Requisitos em `docs/requirements.md`; papéis em `roles.yaml`. O provedor LLM é componente opcional: sem chave, o `MockLLMClient`
imita respostas (sem rede).

## 2. Papéis

| Papel | Objetivo | Percebe | Ações | Atua em |
| --- | --- | --- | --- | --- |
| Licitante | lucro (preço − custo real) | edital, fase, placar (identificado ou anônimo), rejeições próprias, resultado, atos do Pregoeiro endereçados a ele, canal, custo **estimado** próprio, custo real só se vencer | propor, cobrir, lance final, abster-se, desistir, aceitar/contrapropor/recusar, justificar custo, entregar documentos, recorrer, contrarrazoar, escrever no canal | propostas, disputa, etapa fechada, julgamento, recurso |
| Pregoeiro (BDI) | certame íntegro e concluído na legalidade | classificação, valor de referência (mesmo sigiloso), limiar, respostas, documentos, recursos | negociar, pedir diligência, aceitar/desclassificar, convocar, habilitar/inabilitar, sanear (se a política permitir), declarar fracasso, decidir recursos | julgamento, recurso |
| Controle (BDI) | detectar irregularidade | só a ata de auditoria (com `rationale`); **não** vê custos privados nem gabarito | emitir alerta (gravidade, regra, evidência, recomendação), abrir investigação (crença de suspeita), concluir auditoria | controle (ou depois, por `replay`) |
| Ambiente | executar as regras do edital | tudo que chega ao barramento | publicar edital/fase/placar/resultado, validar, adjudicar | todas as fases |

A Área demandante foi removida como agente: o edital é configuração de entrada
(`TenderConfig`).

### 2.1 Arquiteturas cognitivas

| Agente | Crenças | Desejos | Intenções e reconsideração | Planos |
| --- | --- | --- | --- | --- |
| Licitante BDI | piso e lance típico de cada rival (com dispersão), teto acreditado, viés do próprio custo, chance de provimento por fundamento | `!participar`, `!liderar`, `!lance_final`, `!negociar`, `!recorrer` | compromisso *single-minded*; reconsidera quando o líder muda ou um plano falha | 11 planos de lance, 4 de negociação, 3 fundamentos de recurso avaliados por valor esperado |
| Pregoeiro | classificação, preços, referência, limiar, documentos, decisões tomadas, recursos | `!julgar`, `!decidir_recurso` | intenção = candidato em análise ou recurso; reconsidera com resposta, prazo ou reabertura | 17 planos normativos |
| Controle | resumos da temporada, suspeita por agente (com decaimento), investigações abertas | `!auditar`, `!investigar(agente)` | investigação persiste entre certames até a suspeita baixar; com investigação aberta, a gravidade sobe | 9 regras por certame e 2 de temporada, como planos com contexto |
| Licitante LLM | histórico de resultados, lições, mensagens do canal | (no prompt) lucro acumulado | uma decisão por mudança de estado | saída estruturada + guardrails |
| Licitante reativo | — | — | — | regras condição-ação |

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
| Pregão, critério menor preço, modos aberto e aberto-fechado (art. 56; IN SEGES 73/2022: encerramento aleatório e lance final para quem está até 10% do melhor, no mínimo 3) | disputa por ticks; placar identificado ou anônimo (opção); fechado puro só como contrafactual (vedado pelo art. 56, §1º) |
| Orçamento sigiloso (art. 24) | só o Pregoeiro conhece; revelado no resultado |
| Negociação com o primeiro colocado (art. 61) | política do Pregoeiro: sempre negocia (2% ou o valor de referência), até 2 rodadas |
| Inexequibilidade (art. 59) com diligência (entendimento do TCU: presunção relativa) | limiar = 75% do valor de referência, parametrizável; custo declarado = custo estimado |
| Habilitação após julgamento, convocação do próximo | documentação = sorteio da natureza (ok, pendência sanável, pendência insanável) |
| Saneamento de pendência formal (art. 64) | política do Pregoeiro (`sanear`); sem saneamento, cabe recurso |
| Recurso (art. 165): intenção, razões, contrarrazões, decisão | prazos em ticks; decisão pelo próprio Pregoeiro (sem autoridade superior); um ciclo de recurso por certame |
| Certame deserto e fracassado | — |
| **Fora**: impugnação, homologação por autoridade superior, ME/EPP (empate ficto), Área demandante | ver `README.md`, limitações |

## 5. Invariantes (verificados em `tests/invariants.py`)

| Invariante | Teste |
| --- | --- |
| Nenhum licitante assina tópico de propostas seladas ou incidentes | `check_season`, `test_bidder_cannot_read_sealed_proposals_ranking_or_incidents` |
| Todo ato da ata está no catálogo e foi enviado por papel autorizado; ato privado tem destinatário | `check_season` |
| A sequência de fases de cada certame é um caminho do protocolo `certame` e termina em `closed` | `check_season`, `test_phase_path_checker` |
| Toda conversa de julgamento e de recurso da ata é aceita pelo `ProtocolSpec` | `replay_conversations` |
| Licitante com pendência insanável nunca vence; com pendência sanável, só via saneamento ou recurso provido | `test_inhabilitation_cascade_season`, `test_sanear_policy_avoids_appeals` |
| Adjudicado ≤ valor de referência (senão fracassado) | `check_season` |
| Adjudicação sem vício ⇒ existe `habilitate` do vencedor | `check_season` |
| Todo alerta do Controle cita IDs de evento que existem na ata | `check_season`, `test_alert_requires_evidence` |
| Mesma semente ⇒ mesma temporada (inclusive alertas) | `test_same_seed_same_season_including_alerts`, `test_same_seed_is_reproducible` |

## 6. Caminho nominal e caminhos de falha

O caminho nominal e cada caminho de falha estão em `docs/protocolo.md` (seções 4–6), cada um
ligado ao teste correspondente.
