# Checkpoints CP1–CP13 (livro, seção 5.16)

Situação na entrega do DSM3. ✅ concluído · 🟡 parcial · ⬜ pendente · ➖ fora do escopo (justificado).

| CP | Tema | Status | Artefatos | Evidência |
| --- | --- | --- | --- | --- |
| CP1 | Cenário e justificativa | ✅ | Relatório do DSM1; `README.md` | Problema, motivação e hipótese de adequação a SMA no DSM1 |
| CP2 | Requisitos, objetivos e papéis | 🟡 | `docs/formal_model.md` (papéis), relatório do DSM1 | Falta `requirements.md`/`roles.yaml` separados; papéis e responsabilidades estão em `formal_model.md` §2 |
| CP3 | Modelo formal e protocolos | ✅ | `docs/formal_model.md`, `protocols.yaml`, `metrics.yaml`, `docs/protocolo.md`, `src/protocol.py` | `tests/protocol/test_protocol_contract.py`: nominal aceito, fora de ordem rejeitado, consistência YAML × catálogo |
| CP4 | Repositório, ambiente e linha de base | ✅ | `src/runner.py`, `uv.lock`, semente; linha de base = julgamento pela regra (`--sem-pregoeiro`) e licitante reativo | `test_same_seed_is_reproducible`, `test_same_seed_same_season_including_alerts` |
| CP5 | Comunicação multiagente | ✅ | `src/env/event_bus.py` (`Port`, catálogo, `READ_POLICY`, destinatário), `conversation_id`, prazos | `tests/env/test_event_bus.py`, `tests/adversarial/` (testes negativos) |
| CP6 | Coordenação | ✅ | Estigmergia (placar/fases), negociação Pregoeiro ↔ licitante, convocação do próximo, planos BDI | `tests/agents/test_pregoeiro.py`, `tests/e2e/` |
| CP7 | Tools | ➖ | — | O domínio não exige tools externas; o LLM é provedor opcional, não tool. Registrado como limitação |
| CP8 | Conhecimento/RAG | ➖ | — | Não há corpus externo no escopo; avaliado como extensão futura |
| CP9 | Memória e estado persistente | 🟡 | Memória entre certames: `history`, `CompetitorModel`, `cost_bias`, `benchmark_belief` (BDI), lições (LLM); ata JSONL | Sem `MemoryStore` SQLite nem TTL; memória é do processo |
| CP10 | Segurança e observabilidade | ✅ | `docs/threat_model.md`, permissões no barramento, triagem no `Tender`, guardrails do LLM, ata com `rationale` | `tests/adversarial/test_adversarial.py` (40 testes): ação bloqueada antes do efeito |
| CP11 | Testes | ✅ | `tests/` por grupo: unit, protocol, adversarial, e2e, fault; `tests/invariants.py` | `uv run pytest` → 144 aprovados, 1 pulado (Agno não instalado) |
| CP12 | Experimentos e avaliação | 🟡 | `experiments/dsm3_evidencias.py`, `experiments/figuras.py`, `results/` | Evidência de comportamento coletivo (10 sementes × 30 certames × 5 configurações). Comparação sistemática reativo × BDI × LLM real com hipótese e estatística fica para o DSM4 |
| CP13 | Integração, documentação e apresentação | 🟡 | `README.md`, `docs/`, `USO_DE_IA.md`, `scripts/empacotar.sh` | Falta relatório final e resultado experimental do DSM4 |
