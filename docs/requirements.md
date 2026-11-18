# Requisitos — BidSim (CP2)

Cada requisito aponta para onde está implementado e para o teste que o verifica.
F = funcional, N = não funcional, P = de pesquisa (o que os experimentos do DSM4 respondem).

| ID | Requisito | Implementação | Evidência |
| --- | --- | --- | --- |
| F1 | Simular uma temporada de pregões eletrônicos com os mesmos agentes, que persistem e aprendem entre certames | `src/runner.py` | `tests/test_runner.py`, `tests/e2e/` |
| F2 | Modos de disputa aberto e aberto-fechado (IN 73/2022); fechado puro só como contrafactual | `Tender` | `tests/env/test_tender_mechanisms.py` |
| F3 | Valor de referência público ou sigiloso (art. 24) | `TenderConfig.confidential_benchmark` | `test_confidential_benchmark_is_hidden_and_bids_above_it_are_accepted` |
| F4 | Julgamento pelo Pregoeiro: negociação (art. 61), diligência de exequibilidade, habilitação, convocação do próximo, fracasso | `src/agents/auctioneer.py` | `tests/agents/test_pregoeiro.py` |
| F5 | Recurso contra o resultado declarado (art. 165), com reabertura do julgamento se provido | `Tender._on_appeal`, Pregoeiro, licitantes | `tests/env/test_tender_mechanisms.py` |
| F6 | Auditoria pelo Controle a partir só da ata, com alertas fundamentados e reexecutável | `src/agents/auditor.py` | `tests/agents/test_controle.py`, `test_dsm3_agents.py` |
| F7 | Licitantes reativo, BDI e LLM com a mesma percepção | `src/agents/` | `tests/agents/` |
| F8 | Canal opcional de mensagens entre licitantes, moderado e registrado | `Tender._on_forum` | `test_channel_*` |
| F9 | Placar opcionalmente anônimo (pseudônimo por certame) | `TenderConfig.anonymous_board` | `test_anonymous_board_*` |
| F10 | Custos reais, estimados (incertos), capacidade e situação documental sorteados pela natureza | `MarketConfig`, `Runner._nature` | `tests/e2e/test_experiments.py` |
| N1 | Só o ambiente muda de fase; nenhum agente coordena | `Tender._change_phase`, catálogo de atos | `test_auctioneer_never_publishes_phase_changes`, adversariais |
| N2 | Comunicação tipada: todo ato tem catálogo, papel autorizado, schema e finalidade | `src/models/acts.py`, `EventBus` | `tests/env/test_event_bus.py`, adversariais |
| N3 | Protocolos executáveis; ato fora de ordem é rejeitado | `protocols.yaml`, `src/protocol.py` | `tests/protocol/` |
| N4 | Sigilo: propostas, lances finais, classificação e pseudônimos só para quem pode ver | `READ_POLICY` | `tests/adversarial/` |
| N5 | Falha de agente nunca trava o certame; vira registro na ata | `Runner`, prazos do `Tender` | `tests/fault/` |
| N6 | Reprodutibilidade por semente, inclusive com LLM real (cache em disco) | `Runner`, `CachingLLMClient` | `test_same_seed_*` |
| N7 | Números aleatórios comuns entre braços de um experimento | `Runner._nature` | `test_common_random_numbers_across_arms` |
| N8 | Custo de API controlado: teto de chamadas e medição de tokens | `MeteredLLMClient` | `test_llm_budget_exhaustion_degrades_to_safe_actions` |
| N9 | Rastreabilidade: cada decisão de agente traz `rationale` estruturado na ata | agentes | `check_season` (ata), testes de agentes |
| P1 | Comparar reativo, BDI e LLM em deságio, lucro, eficiência e competitividade | `experiments/run.py`, `analyze.py` | DSM4 |
| P2 | Medir o efeito do mecanismo (modo de disputa, sigilo, anonimato) e do mercado (distribuição de custos, incerteza) | idem | DSM4 |
| P3 | Observar comportamento emergente (coordenação tácita, uso do canal) sem instruir os agentes a coordenar | canal + Controle | DSM4 |
