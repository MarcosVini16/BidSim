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
- **Recusa nunca é exceção.** Ato inválido vira `bus_violation` (barramento) ou
  `bid_rejected`/`act_rejected` (ambiente), registrados na ata.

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
| `tender_result` | `tender_result` | environment | não | — | Publica o resultado: vencedor, preço, deságio, desclassificações e atos não praticados. |
| `execution` | `execution` | environment | sim | — | Revela ao vencedor, em privado, o custo real de execução do contrato (custo incerto). |
| `bus_violation` | `incident` | environment | não | — | Registra na ata (só auditoria) uma tentativa de publicação recusada pelo barramento. |
| `agent_failure` | `incident` | environment | não | — | Registra na ata (só auditoria) que um agente falhou e ficou inativo no certame. |
| `initial_proposal` | `proposal` | bidder | não | price | Proposta selada (fase de propostas). Só o ambiente lê. |
| `lower_bid` | `proposal` | bidder | não | price | Novo lance na disputa aberta. Só o ambiente lê; o placar resultante é público. |
| `abstain` | `bidder_status` | bidder | não | — | Declara que não participará do certame. |
| `withdraw` | `bidder_status` | bidder | não | — | Declara que deixa de cobrir lances neste certame. |
| `counter_offer` | `judgement` | bidder | sim | price, justificativa | Responde à negociação com um preço menor que o atual, mas maior que o alvo. |
| `accept_offer` | `judgement` | bidder | sim | price, justificativa | Aceita o preço-alvo proposto pelo Pregoeiro. |
| `refuse_offer` | `judgement` | bidder | sim | justificativa | Recusa reduzir o preço. |
| `diligence_response` | `judgement` | bidder | sim | declared_cost, justificativa | Declara a composição de custo que sustenta a exequibilidade da proposta. |
| `habilitation_docs` | `judgement` | bidder | sim | complete, documentos | Entrega a documentação de habilitação. |
| `negotiation_request` | `judgement` | pregoeiro | sim | target_price, current_price, round | Pede ao 1º colocado redução até um preço-alvo (art. 61). |
| `close_negotiation` | `judgement` | pregoeiro | sim | outcome, price | Encerra a negociação, com ou sem acordo. |
| `diligence_request` | `judgement` | pregoeiro | sim | price, threshold_price | Pede justificativa de exequibilidade de um preço abaixo do limiar. |
| `habilitation_call` | `judgement` | pregoeiro | sim | price | Convoca o licitante a apresentar a documentação de habilitação. |
| `accept_proposal` | `judgement_decision` | pregoeiro | não | bidder, price, reason | Declara a proposta aceitável (preço e exequibilidade). |
| `disqualify` | `judgement_decision` | pregoeiro | não | bidder, price, reason | Desclassifica a proposta, com motivo; o próximo colocado é chamado. |
| `habilitate` | `judgement_decision` | pregoeiro | não | bidder, price, reason | Declara o licitante habilitado; o ambiente adjudica a ele. |
| `inhabilitate` | `judgement_decision` | pregoeiro | não | bidder, price, reason | Declara o licitante inabilitado; o próximo colocado é chamado. |
| `declare_failed` | `judgement_decision` | pregoeiro | não | reason | Declara o certame fracassado: nenhuma proposta aceitável e habilitada. |
| `alert` | `control` | controle | não | tender_id, tipo, gravidade, regra, descricao, evidencia, recomendacao | Sinaliza uma irregularidade com gravidade, regra e IDs de evento como evidência. |
| `audit_complete` | `control` | controle | não | tender_id, n_alerts | Informa que a auditoria do certame terminou. |


### Quem pode ler cada tópico (`READ_POLICY`)

| Tópico | Licitante | Pregoeiro | Controle |
| --- | --- | --- | --- |
| `tender_notice`, `phase_change`, `leaderboard_update`, `tender_result`, `bidder_status`, `judgement_decision`, `control` | sim | sim | sim |
| `bid_rejected`, `execution` | só o destinatário | não | auditoria |
| `act_rejected` | só o destinatário | só o destinatário | auditoria |
| `judgement` | só o destinatário | só o destinatário | auditoria |
| `ranking` | não | sim | auditoria |
| `proposal` (selado), `incident` | não | não | auditoria |

## 4. Máquinas de estado

### 4.1 Certame (fases)

```mermaid
stateDiagram-v2
    [*] --> publication
    publication --> proposal: published
    proposal --> closed: no_proposals (deserto)
    proposal --> dispute: proposals_closed_open (modo aberto)
    proposal --> judgement: proposals_closed_sealed (modo fechado)
    dispute --> judgement: dispute_closed (quiescência ou tempo máximo)
    judgement --> control: adjudicated
    judgement --> control: failed (fracassado)
    judgement --> control: judgement_timeout (atos não praticados)
    judgement --> control: rule_judgement (linha de base)
    control --> closed: audit_complete
    control --> closed: audit_timeout
    closed --> [*]
```

Toda transição é disparada pelo ambiente, por prazo ou por um ato que ele valida
(habilitação, fracasso, fim da auditoria). Nunca por "todos responderam".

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
| Pregoeiro fora do ar no julgamento | prazo do julgamento esgota; adjudicação pela regra com `atos_nao_praticados`; Controle recomenda anulação | `tests/fault/test_fault_injection.py` |
| Controle fora do ar | certame fecha sem auditoria; `Controle.replay` refaz depois | `test_controle_killed_tender_still_closes_and_audit_can_be_redone_later` |
| Provedor LLM fora do ar | ação segura (aguardar/recusar) com `erro_llm` no rationale | `test_llm_provider_outage_gives_safe_actions` |
| Agente com bug (exceção) | isolado no certame, `agent_failure` na ata | `test_crashing_agent_is_isolated_and_logged` |
