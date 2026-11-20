# Threat model — BidSim (CP10)

O simulador só é confiável se as regras do edital valerem para todos os agentes, inclusive
um LLM que responda algo inesperado ou um agente com bug. As defesas ficam **fora do
prompt**: no barramento (autoria e permissões) e no ambiente (triagem e protocolo).

## Fronteiras de autoridade

| Fronteira | Quem decide | Código |
| --- | --- | --- |
| Quem é quem | registro único por ID; papel fixo; ID 0 reservado ao ambiente | `EventBus.register`, `Port` |
| O que cada papel pode dizer | catálogo de atos (`senders`) | `ACTS`, `publish_allowed` |
| O que cada papel pode ler | `READ_POLICY`; nível `audit` só para ambiente e Controle | `EventBus._subscribe` |
| Forma do conteúdo | schema Pydantic estrito por ato | `src/models/acts.py` |
| Ordem das conversas | `protocols.yaml` | `ConversationTracker` |
| Integridade da mensagem | ata guarda retrato do publicado; entrega por cópias independentes; `Event` e conteúdos imutáveis | `EventBus._emit`, `_copy_event`, `Port.audit_log` |
| Validade no certame | triagem do ambiente (integridade integral do evento, certame, fase, tick, credenciamento, regras de preço) | `EventBus.authenticate`, `Tender._screen`, `validate_bid`, `_on_judgement_act`, `_on_decision` |
| Mudança de fase e adjudicação | só o ambiente | `Tender._change_phase` |

## Ameaças, defesas e testes

| Ameaça | Defesa | Teste |
| --- | --- | --- |
| Licitante lê propostas seladas, a classificação ou o valor sigiloso | `proposal` e `ranking` fora da `READ_POLICY` do licitante; edital publicado sem o valor | `test_bidder_cannot_read_sealed_proposals_ranking_or_incidents`, `test_no_bidder_ever_receives_a_sealed_proposal`, `test_confidential_benchmark_is_hidden...` |
| Publicar em nome de outro | autor carimbado pelo `Port`; ID único | `test_author_is_stamped_by_the_port`, `test_registration_rules` |
| Licitante muda fase, publica placar, habilita a si mesmo, negocia | catálogo por papel → `bus_violation` | `test_bidder_cannot_publish_acts_of_other_roles`, `test_bidder_cannot_force_phase_change` |
| Pregoeiro vira orquestrador (muda fase, dá lance) | catálogo por papel | `test_auctioneer_cannot_change_phase_or_bid`, `test_auctioneer_never_publishes_phase_changes` |
| Pregoeiro pula a ordem de classificação, habilita sem documentos, declara fracasso cedo | ambiente recusa (`act_rejected`) e o Controle sinaliza | `test_auctioneer_cannot_skip_classification_order`, `test_auctioneer_cannot_habilitate_without_documents...`, `test_rejected_pregoeiro_acts_are_flagged_by_controle` |
| Lance NaN, ±inf, texto, booleano, ≤ 0, campos extras | schema estrito → `bus_violation`; `validate_bid` também recusa | `test_invalid_bid_values_are_rejected_without_exception` (12 casos), `test_extra_fields...` |
| Evento forjado fora do barramento, de outro certame, de tick futuro, atrasado de outra fase | `Tender._screen` | `test_forged_event_outside_the_bus_is_rejected`, `test_message_from_another_tender...`, `test_future_tick...`, `test_late_proposal...` |
| Cópia de evento legítimo com campo alterado (ex.: preço 900 → 1, outro `tick`, outro destinatário) | `EventBus.authenticate`: comparação campo a campo com a ata → “adulterado” | `test_bid_copy_with_price_changed_from_900_to_1...`, `test_copy_with_any_field_changed_is_rejected_as_tampered` (6 casos), `test_forged_copies_of_own_bids_are_always_rejected` |
| Agente altera uma percepção recebida (placar, resultado) e o efeito vaza para outros agentes ou para a ata | cópias independentes por entrega; retrato na publicação; `frozen` | `test_altering_a_received_leaderboard...`, `test_every_delivery_is_an_independent_object`, `test_vandalizing_perceptions_changes_nothing_in_the_season` |
| Remetente não registrado, ID do ambiente, licitante não credenciado | `_screen` (papel + credenciamento) | `test_unregistered_and_environment_ids_cannot_bid`, `test_registered_but_not_credentialed_bidder_is_rejected` |
| Resposta fora do protocolo, contraproposta que sobe o preço, aceite por outro preço, resposta atrasada | `ConversationTracker` + regras de conteúdo | `test_bidder_cannot_answer_a_negotiation_that_was_not_opened`, `test_counter_offer_cannot_raise_price...`, `test_reply_after_deadline_is_rejected` |
| LLM devolve NaN, texto, ação inexistente; provedor cai | schema (`LLMDecision`, `LLMNegotiation`, `allow_inf_nan=False`) + guardrails + ação segura | `tests/agents/test_llm_bidder.py`, `test_llm_provider_outage_gives_safe_actions` |
| Agente com bug levanta exceção | Runner isola o agente no certame; `agent_failure` na ata | `test_crashing_agent_is_isolated_and_logged` |
| Licitante lê o canal bruto, ou fala com o canal fechado ou acima do limite | canal moderado: `forum` só o ambiente lê; `forum_post` só sai se o edital abrir e o limite permitir | `test_bidder_cannot_read_raw_channel`, `test_channel_closed_rejects_messages_and_nobody_receives_them`, `test_channel_relays_with_limit_and_pseudonym` |
| Coordenação pelo canal | toda mensagem fica na ata; regra `comunicacao_sensivel` do Controle; nenhum prompt menciona acordo | `test_auditor_flags_sensitive_messages_only` |
| Licitante descobre a identidade dos rivais no placar anônimo | pseudônimo por certame, entregue só ao próprio licitante | `test_anonymous_board_uses_private_pseudonyms_and_result_reveals_ids`, `test_pseudonym_is_private` |
| Lance final acima do próprio lance, fora da margem, duplicado | triagem da etapa fechada | `test_final_bid_rules` |
| Recurso abusivo (do vencedor, fora do prazo, fundamento incabível, efeito trocado) | ambiente recusa; Controle sinaliza recurso protelatório na temporada | `test_appeal_rules_winner_ground_and_deadline`, `test_granted_effect_must_match_ground` |
| Gasto de API descontrolado | teto de chamadas (`MeteredLLMClient`) com ação segura; cache em disco | `test_llm_budget_exhaustion_degrades_to_safe_actions` |
| Controle acusa sem base | alerta exige evidência existente na ata; regra de rodízio exige ciclo regular **e** ausência de disputa | `test_alert_requires_evidence`, `test_legitimate_rotation_from_capacity_is_not_flagged` |

## Observabilidade

- A ata (`logs/ata_*.jsonl`) guarda todo evento com `rationale` integral, `conversation_id`
  e `in_reply_to`: uma conversa inteira é reconstruível filtrando por `conversation_id`.
- Incidentes (`bus_violation`, `agent_failure`) têm visibilidade `audit`: entram na ata, não
  chegam aos licitantes.
- Segredos: a chave de API é lida só do ambiente (`ANTHROPIC_API_KEY`) e nunca vai para a ata;
  o `rationale` do LLM guarda `modelo` e `prompt_hash`, não o prompt.

## Fora do escopo

Approval gate humano e tools externas (CP7); criptografia do JSONL; agentes maliciosos com
acesso ao processo Python (o modelo de ameaça é o de agentes que só falam pelo barramento).
