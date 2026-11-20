# Protocolo de interação — BidSim (DSM3)

Este documento descreve **o que** os agentes trocam (catálogo de atos), **em que ordem**
(máquinas de estado em `protocols.yaml`) e **o que acontece quando algo sai do protocolo**.
O código consulta as mesmas fontes: `src/models/acts.py` (catálogo, schemas e permissões) e
`src/protocol.py` (`ProtocolSpec`, `ConversationTracker`). O teste
`tests/protocol/test_protocol_contract.py` garante que o YAML e o catálogo continuam
consistentes.

## 1. Princípios

- **Estigmergia entre licitantes.** Licitantes nunca trocam mensagens entre si; reagem ao
  estado público publicado pelo ambiente (edital, fase, placar, resultado).
- **Conversas privadas só no julgamento.** Pregoeiro ↔ licitante em análise, sempre com
  `recipient` e `conversation_id`. Ninguém mais recebe esses atos, exceto a auditoria.
- **Só o ambiente muda de fase.** O Pregoeiro decide sobre admissibilidade e habilitação; o
  ambiente aplica a regra de preço, os prazos e a adjudicação.
- **Nenhum agente espera outro.** Toda conversa tem prazo (`reply_ticks`); silêncio vira o
  evento `timeout`, com consequência definida.
- **Canal entre licitantes moderado pelo ambiente.** Se o edital abrir o canal, a mensagem
  do licitante vai só ao ambiente, que confere o limite e a repassa a todos (`forum_post`),
  com o pseudônimo se o placar for anônimo. Tudo fica na ata e o Controle audita.
- **Recusa nunca é exceção.** Ato inválido vira `bus_violation` (barramento) ou
  `bid_rejected`/`act_rejected` (ambiente), registrados na ata.
- **Mensagem íntegra.** A ata guarda um retrato do evento no momento da publicação; cada
  destinatário recebe uma cópia independente e imutável (`Event` e conteúdos `frozen`). O
  ambiente só processa um evento idêntico, campo a campo, ao publicado com o mesmo `evt_id`
  (`EventBus.authenticate`); qualquer diferença é recusada como “adulterado”.

## 2. Evento canônico

| Campo | Significado |
| --- | --- |
| `evt_id` | sequencial, carimbado pelo barramento |
| `tender_id`, `tick`, `phase` | contexto carimbado pelo barramento (o agente não escolhe) |
| `agent_id` | autor, carimbado pelo `Port` do agente (não dá para publicar em nome de outro) |
| `topic`, `action` | tópico e ato; o tópico é derivado do ato pelo catálogo |
| `content` | conteúdo validado pelo schema do ato (Pydantic estrito, sem campos extras, sem NaN/inf) |
| `rationale` | justificativa estruturada; só assinantes de auditoria (ambiente e Controle) recebem |
| `visibility` | `public` ou `audit` (incidentes) |
| `recipient` | destinatário de atos privados |
| `conversation_id` | conversa (negociação, diligência, habilitação) |
| `in_reply_to` | referência causal para auditoria, não canal |

## 3. Catálogo de atos

Gerado com `uv run python -m src.models.acts`.

| Ato | Tópico | Quem envia | Privado | Conteúdo | Finalidade |
| --- | --- | --- | --- | --- | --- |
| `tender_notice` | `tender_notice` | environment | não | — | Publica o edital: objeto, modo de disputa, intervalo mínimo e, se não for sigiloso, o valor de referência. |
| `phase_change` | `phase_change` | environment | não | — | Anuncia a nova fase do certame (só o ambiente muda fase). |
| `leaderboard` | `leaderboard_update` | environment | não | — | Publica o placar (menor lance de cada licitante) durante a disputa aberta. |
| `bid_rejected` | `bid_rejected` | environment | sim | — | Informa ao licitante, em privado, que o lance dele foi recusado e por quê. |
| `act_rejected` | `act_rejected` | environment | sim | — | Informa ao remetente, em privado, que um ato de julgamento foi recusado (fora do protocolo). |
| `ranking` | `ranking` | environment | não | — | Entrega ao Pregoeiro, em privado, a classificação, o valor de referência e o limiar de exequibilidade. |
| `tender_result` | `tender_result` | environment | não | — | Publica o resultado final: vencedor, preço, deságio, desclassificações, recursos e atos não praticados. |
| `winner_declared` | `declaration` | environment | não | — | Declara o resultado provisório (vencedor ou fracasso) e abre o prazo de intenção de recurso. |
| `final_round` | `phase_change` | environment | não | — | Aberto-fechado: anuncia quem pode dar o lance final fechado (até 10% do melhor; ao menos 3). |
| `forum_post` | `forum_board` | environment | não | — | Repassa a todos uma mensagem aceita no canal entre licitantes, com autor (ou pseudônimo) e referência. |
| `pseudonym` | `credential` | environment | sim | — | Placar anônimo: informa ao licitante, em privado, o pseudônimo dele neste certame. |
| `execution` | `execution` | environment | sim | — | Revela ao vencedor, em privado, o custo real de execução do contrato (custo incerto). |
| `bus_violation` | `incident` | environment | não | — | Registra na ata (só auditoria) uma tentativa de publicação recusada pelo barramento. |
| `agent_failure` | `incident` | environment | não | — | Registra na ata (só auditoria) que um agente falhou e ficou inativo no certame. |
| `initial_proposal` | `proposal` | bidder | não | price | Proposta selada (fase de propostas). Só o ambiente lê. |
| `lower_bid` | `proposal` | bidder | não | price | Novo lance na disputa aberta. Só o ambiente lê; o placar resultante é público. |
| `final_bid` | `proposal` | bidder | não | price | Lance final fechado (aberto-fechado), só para os habilitados à etapa; não pode subir o próprio lance. |
| `abstain` | `bidder_status` | bidder | não | — | Declara que não participará do certame. |
| `forum_message` | `forum` | bidder | não | text | Mensagem livre ao canal entre licitantes. Vai só ao ambiente, que a repassa se o edital abrir o canal e o limite permitir. |
| `appeal_intent` | `appeal` | bidder | não | ground | Manifesta intenção de recorrer do resultado declarado, com o fundamento. |
| `appeal_reasons` | `appeal` | bidder | não | ground, reasons | Apresenta as razões do recurso. |
| `counter_reasons` | `appeal` | bidder | não | reasons | Contrarrazões do vencedor declarado. |
| `withdraw` | `bidder_status` | bidder | não | — | Declara que deixa de cobrir lances neste certame. |
| `counter_offer` | `judgement` | bidder | sim | price, justification | Responde à negociação com um preço menor que o atual, mas maior que o alvo. |
| `accept_offer` | `judgement` | bidder | sim | price, justification | Aceita o preço-alvo proposto pelo Pregoeiro. |
| `refuse_offer` | `judgement` | bidder | sim | justification | Recusa reduzir o preço. |
| `diligence_response` | `judgement` | bidder | sim | declared_cost, justification | Declara a composição de custo que sustenta a exequibilidade da proposta. |
| `habilitation_docs` | `judgement` | bidder | sim | complete, documents, pending_items, curable | Entrega a documentação de habilitação. |
| `negotiation_request` | `judgement` | auctioneer | sim | target_price, current_price, round | Pede ao 1º colocado redução até um preço-alvo (art. 61). |
| `close_negotiation` | `judgement` | auctioneer | sim | outcome, price | Encerra a negociação, com ou sem acordo. |
| `diligence_request` | `judgement` | auctioneer | sim | price, threshold_price | Pede justificativa de exequibilidade de um preço abaixo do limiar. |
| `habilitation_call` | `judgement` | auctioneer | sim | price | Convoca o licitante a apresentar a documentação de habilitação. |
| `accept_proposal` | `judgement_decision` | auctioneer | não | bidder, price, reason | Declara a proposta aceitável (preço e exequibilidade). |
| `disqualify` | `judgement_decision` | auctioneer | não | bidder, price, reason | Desclassifica a proposta, com motivo; o próximo colocado é chamado. |
| `habilitate` | `judgement_decision` | auctioneer | não | bidder, price, reason | Declara o licitante habilitado; o ambiente adjudica a ele. |
| `inhabilitate` | `judgement_decision` | auctioneer | não | bidder, price, reason | Declara o licitante inabilitado; o próximo colocado é chamado. |
| `declare_failed` | `judgement_decision` | auctioneer | não | reason | Declara o certame fracassado: nenhuma proposta aceitável e habilitada. |
| `appeal_granted` | `appeal` | auctioneer | não | appellant, ground, effect, reason | Dá provimento ao recurso: reintegra o recorrente ou desclassifica o vencedor; o julgamento é reaberto. |
| `appeal_denied` | `appeal` | auctioneer | não | appellant, ground, effect, reason | Nega provimento ao recurso, com motivo. |
| `alert` | `control` | auditor | não | tender_id, alert_type, severity, rule, description, evidence, recommendation | Sinaliza uma irregularidade com gravidade, regra e IDs de evento como evidência. |
| `audit_complete` | `control` | auditor | não | tender_id, n_alerts | Informa que a auditoria do certame terminou. |


### Quem pode ler cada tópico (`READ_POLICY`)

| Tópico | Licitante | Pregoeiro | Controle |
| --- | --- | --- | --- |
| `tender_notice`, `phase_change`, `leaderboard_update`, `tender_result`, `bidder_status`, `judgement_decision`, `control`, `declaration`, `appeal`, `forum_board` | sim | sim | sim |
| `bid_rejected`, `execution`, `credential` (pseudônimo) | só o destinatário | não | auditoria |
| `act_rejected` | só o destinatário | só o destinatário | auditoria |
| `judgement` | só o destinatário | só o destinatário | auditoria |
| `ranking` | não | sim | auditoria |
| `proposal` (selado, inclui lance final), `forum` (mensagem bruta, moderada pelo ambiente), `incident` | não | não | auditoria |

## 4. Máquinas de estado

### 4.1 Certame (fases)

```mermaid
stateDiagram-v2
    [*] --> publication
    publication --> proposal: published
    proposal --> closed: no_proposals (deserto)
    proposal --> dispute: proposals_closed_open
    proposal --> judgement: proposals_closed_sealed (fechado puro, contrafactual)
    dispute --> judgement: dispute_closed (modo aberto: quiescência)
    dispute --> final_round: open_stage_closed (aberto-fechado: encerramento aleatório)
    final_round --> judgement: final_round_closed
    judgement --> appeal: result_declared
    judgement --> control: adjudicated / failed (sem recurso ou após recurso)
    judgement --> control: judgement_timeout (atos não praticados)
    judgement --> control: rule_judgement (linha de base)
    appeal --> control: no_appeal / appeals_decided
    appeal --> judgement: appeal_granted (julgamento reaberto uma vez)
    appeal --> control: appeal_timeout (decisão não praticada)
    control --> closed: audit_complete / audit_timeout
    closed --> [*]
```

Toda transição é disparada pelo ambiente, por prazo ou por um ato que ele valida
(habilitação, fracasso, decisões de recurso, fim da auditoria). Nunca por "todos responderam".

**Modos de disputa.** `aberto`: disputa até a quiescência. `aberto_fechado` (IN SEGES 73/2022):
etapa aberta com encerramento aleatório (o momento não é divulgado), depois lance final
fechado para quem está até 10% do melhor lance (no mínimo os 3 melhores); o lance final não
pode subir o próprio lance. `fechado` puro: **contrafactual**, vedado no pregão de menor
preço (Lei 14.133, art. 56, §1º), mantido só como comparação experimental.

### 4.2 Negociação (art. 61)

```mermaid
stateDiagram-v2
    [*] --> start
    start --> awaiting: negotiation_request
    awaiting --> agreed: accept_offer
    awaiting --> countered: counter_offer
    awaiting --> refused: refuse_offer
    awaiting --> refused: timeout
    countered --> awaiting: negotiation_request (nova rodada)
    countered --> closed: close_negotiation
    agreed --> closed: close_negotiation
    refused --> closed: close_negotiation
    closed --> [*]
```

Regras de conteúdo verificadas pelo ambiente: o alvo é menor que o preço vigente; a
contraproposta reduz o preço vigente; o aceite é pelo preço-alvo pedido; a resposta chega
antes do prazo (`tick < pedido + reply_ticks`).

### 4.3 Diligência de exequibilidade

```mermaid
stateDiagram-v2
    [*] --> start
    start --> awaiting: diligence_request
    awaiting --> answered: diligence_response
    awaiting --> unanswered: timeout
```

### 4.4 Habilitação

```mermaid
stateDiagram-v2
    [*] --> start
    start --> awaiting: habilitation_call
    awaiting --> submitted: habilitation_docs
    awaiting --> inhabilitated: timeout
    submitted --> habilitated: habilitate
    submitted --> inhabilitated: inhabilitate
```

### 4.5 Recurso

```mermaid
stateDiagram-v2
    [*] --> start
    start --> intent: appeal_intent (no prazo de intenção)
    intent --> reasoned: appeal_reasons
    intent --> lapsed: timeout
    reasoned --> countered: counter_reasons (vencedor declarado)
    reasoned --> granted: appeal_granted
    reasoned --> denied: appeal_denied
    countered --> granted: appeal_granted
    countered --> denied: appeal_denied
```

Regras do ambiente: só recorre quem está classificado e não venceu; um recurso por licitante;
o fundamento precisa caber na situação (`documentacao_sanavel` exige ter sido inabilitado;
`desclassificacao_indevida`, ter sido desclassificado; `inexequibilidade_vencedor`, haver
vencedor); o efeito do provimento precisa corresponder ao fundamento (reintegrar o recorrente
ou desclassificar o vencedor). Recurso provido reabre o julgamento uma única vez; recurso com
razões e sem decisão no prazo vira `decisao_recurso` em `missing_acts`.

## 5. Sequências

### 5.1 Julgamento com negociação e habilitação

```mermaid
sequenceDiagram
    participant A as Ambiente (Tender)
    participant P as Pregoeiro
    participant L as Licitante 1º colocado
    A->>P: ranking (classificação, valor de referência, limiar)
    P->>L: negotiation_request (alvo, rodada 1)
    L-->>P: counter_offer / accept_offer / refuse_offer
    Note over A: ambiente valida e aplica o novo preço
    P->>L: close_negotiation
    alt preço abaixo do limiar
        P->>L: diligence_request
        L-->>P: diligence_response (custo declarado)
    end
    P->>A: accept_proposal (público)
    P->>L: habilitation_call
    L-->>P: habilitation_docs
    P->>A: habilitate (público)
    A->>A: adjudica e publica tender_result
    A->>A: abre a fase de controle
```

### 5.2 Eliminação e convocação do próximo

```mermaid
sequenceDiagram
    participant A as Ambiente
    participant P as Pregoeiro
    participant L1 as 1º colocado
    participant L2 as 2º colocado
    P->>L1: negotiation_request (alvo = referência)
    L1-->>P: refuse_offer
    P->>A: disqualify(L1, acima da referência)
    P->>L2: negotiation_request
    L2-->>P: accept_offer
    P->>L2: habilitation_call
    Note over L2: documentação incompleta
    L2-->>P: habilitation_docs(complete = false)
    P->>A: inhabilitate(L2)
    Note over P: fila vazia
    P->>A: declare_failed
    A->>A: tender_result (fracassado)
```

### 5.3 Recurso provido por pendência sanável

```mermaid
sequenceDiagram
    participant A as Ambiente
    participant P as Pregoeiro
    participant L1 as 1º colocado (inabilitado)
    participant L2 as Vencedor declarado
    A->>A: winner_declared (L2) e fase de recurso
    L1->>A: appeal_intent (documentacao_sanavel)
    L1->>A: appeal_reasons
    L2->>A: counter_reasons
    P->>A: appeal_granted (reintegrar_recorrente)
    A->>A: julgamento reaberto; ranking com reopened = true
    P->>L1: habilitation_call
    L1-->>P: habilitation_docs (pendência sanável)
    P->>A: habilitate (pendência sanada, art. 64)
    A->>A: tender_result (L1) e fase de controle
```

## 6. Conflitos, falhas e alternativas

| Situação | Resposta | Teste |
| --- | --- | --- |
| Lance inválido (NaN, texto, ≤ 0, fora do intervalo mínimo) | barramento recusa o schema ou o ambiente publica `bid_rejected` só ao autor; BDI tenta plano alternativo | `tests/adversarial/test_adversarial.py`, `tests/agents/test_bdi_bidder.py` |
| Ato de outro papel (licitante tenta `phase_change`, `habilitate`...) | `bus_violation` na ata; Controle sinaliza reincidência | `test_bidder_cannot_publish_acts_of_other_roles` |
| Resposta fora do protocolo ou após o prazo | ambiente publica `act_rejected`; Pregoeiro ignora | `test_bidder_cannot_answer_a_negotiation_that_was_not_opened`, `test_reply_after_deadline_is_rejected` |
| 1º colocado recusa negociar acima da referência | desclassifica e convoca o próximo | `test_above_confidential_benchmark_refusal_disqualifies_and_calls_next` |
| Preço abaixo do limiar de exequibilidade | diligência antes de desclassificar | `test_diligence_failure_disqualifies_and_success_accepts` |
| Inabilitação em cascata | convoca até esgotar; sem ninguém, `declare_failed` | `test_inhabilitation_cascade_and_failed_tender` |
| Silêncio na conversa | `timeout` → sem acordo / desclassificação / inabilitação | `test_silence_times_out_negotiation_and_habilitation` |
| Pregoeiro fora do ar no julgamento | prazo do julgamento esgota; adjudicação pela regra com `missing_acts`; Controle recomenda anulação | `tests/fault/test_fault_injection.py` |
| Controle fora do ar | certame fecha sem auditoria; `Auditor.replay` refaz depois | `test_auditor_killed_tender_still_closes_and_audit_can_be_redone_later` |
| Provedor LLM fora do ar | ação segura (aguardar/recusar) com `erro_llm` no rationale | `test_llm_provider_outage_gives_safe_actions` |
| Agente com bug (exceção) | isolado no certame, `agent_failure` na ata | `test_crashing_agent_is_isolated_and_logged` |
| Lance final acima do próprio lance, fora da margem, repetido, ou lance comum na etapa fechada | recusado pelo ambiente | `test_final_bid_rules` |
| Recurso de quem venceu, fora do prazo, com fundamento incompatível ou efeito incompatível | recusado (`act_rejected`) | `test_appeal_rules_winner_ground_and_deadline`, `test_granted_effect_must_match_ground` |
| Pregoeiro fora do ar no recurso | `decisao_recurso` em `missing_acts`; Controle recomenda anulação | `test_auctioneer_killed_during_appeal_flags_missing_decision` |
| Intenção de recurso sem razões | recurso prescrito; resultado mantido | `test_intent_without_reasons_lapses` |
| Mensagem no canal fechado ou acima do limite | recusada; ninguém recebe | `test_channel_closed_rejects_messages_and_nobody_receives_them`, `test_channel_relays_with_limit_and_pseudonym` |
| Teto de chamadas do LLM atingido | ação segura com `BudgetExceeded` no rationale | `test_llm_budget_exhaustion_degrades_to_safe_actions` |
