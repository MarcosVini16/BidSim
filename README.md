# BidSim

Simulador multiagente de licitações públicas (pregão eletrônico, menor preço, inspirado na
Lei 14.133/2021). Licitantes autônomos (reativo, BDI e LLM) disputam uma **temporada de
certames**; um **Pregoeiro** conduz negociação, diligência e habilitação; um agente de
**Controle** audita a ata e emite alertas fundamentados.

Protótipo funcional do DSM3 — Sistemas Multiagentes (UFSC).

## Como rodar

Requer Python ≥ 3.12 e [uv](https://docs.astral.sh/uv/).

```bash
uv sync                                    # dependências + dev
uv run python -m src.runner                # 10 certames, modo aberto, 5 licitantes + Pregoeiro + Controle
uv run python -m src.runner --mode fechado --sigiloso --custos uniforme --custo-incerto 0.06 --vies-estimativa -0.04
uv run python -m src.runner --sem-pregoeiro   # linha de base do DSM2: julgamento só pela regra de menor preço
uv run pytest                              # todos os testes
uv run pytest -m e2e                       # só os cenários ponta a ponta
```

Opções do runner: `--tenders`, `--seed`, `--mode aberto|fechado`, `--sigiloso`,
`--custos choque|uniforme`, `--cost-noise`, `--custo-incerto σ`, `--vies-estimativa`,
`--capacidade`, `--falha-docs`, `--sem-pregoeiro`, `--sem-controle`, `--llm`, `--reflect`,
`--log`. Cada execução grava a **ata** em `logs/ata_<data>.jsonl` (um evento por linha, com
`rationale` completo, `conversation_id` e `in_reply_to`).

### Licitante LLM

Usa a API da Anthropic via [Agno](https://docs.agno.com) quando encontra a chave; sem chave,
usa o `MockLLMClient` (sem rede, só imita respostas e **não** vale como resultado sobre LLMs).

```bash
uv sync --extra llm
export ANTHROPIC_API_KEY=sk-ant-...
uv run python -m src.runner --tenders 3 --llm anthropic:claude-haiku-5-5
```

### Evidências de comportamento coletivo

```bash
uv run python -m experiments.dsm3_evidencias               # results/*.csv e results/dsm3_resumo.md
uv run --group analysis python -m experiments.figuras      # results/fig_*.png (lidas só dos CSVs)
```

Apagar `results/` e rodar os dois comandos regenera tudo. Leva poucos segundos (LLM = mock).

## Arquitetura

Fonte editável: `docs/arquitetura.mmd`. Protocolos: `docs/protocolo.md`. Modelo formal:
`docs/formal_model.md`. Segurança: `docs/threat_model.md`. Checkpoints: `docs/CHECKPOINTS.md`.

```mermaid
flowchart TB
    subgraph ENV["Ambiente (determinístico)"]
        T["Tender: fases · prazos · triagem · placar<br/>regra de preço · conversas · adjudicação"]
        N["Natureza (Runner): custo real e estimado<br/>capacidade · documentos"]
    end
    BUS["EventBus + Port: autoria · catálogo de atos<br/>READ_POLICY · destinatário · bus_violation"]
    ATA[("Ata JSONL")]
    SPEC[["protocols.yaml"]]
    B["Licitantes: reativo · BDI · LLM"]
    P["Pregoeiro: negociação · diligência · habilitação"]
    C["Controle: regras sobre a ata · alertas com evidência"]
    T --> BUS
    B --> BUS
    P --> BUS
    C --> BUS
    BUS --> T & B & P
    BUS -- auditoria --> C
    BUS --> ATA
    SPEC -.-> T & P
    N -.-> B
```

Princípios:

- **Estigmergia entre licitantes**: não trocam mensagens entre si; reagem ao estado público.
- **Só o ambiente muda de fase.** O Pregoeiro decide sobre admissibilidade e habilitação, nunca
  sobre quem vence: a classificação é a regra de preço do ambiente.
- **Comunicação com conteúdo e finalidade explícitos**: todo ato está no catálogo
  (`src/models/acts.py`) com papel autorizado, schema estrito e finalidade.
- **Protocolo executável**: `protocols.yaml` descreve as máquinas de estado; ambiente e
  Pregoeiro rejeitam atos fora de ordem.
- **Falha vira registro, nunca travamento**: atos inválidos viram `bus_violation` ou
  `bid_rejected`/`act_rejected`; agente com bug fica isolado; Pregoeiro ausente gera
  `atos_nao_praticados`.

### Ciclo de um certame

| Fase | Encerramento | O que acontece |
| --- | --- | --- |
| `publication` | imediato | edital publicado (sem o valor de referência, se sigiloso) |
| `proposal` | `proposal_ticks` | propostas seladas; sem propostas → **deserto** |
| `dispute` (só modo aberto) | quiescência ou tempo máximo | placar público; lances com intervalo mínimo |
| `judgement` | habilitação, fracasso ou prazo | Pregoeiro negocia, faz diligência se o preço estiver abaixo do limiar, habilita; eliminado → próximo; prazo esgotado → adjudicação pela regra com vício |
| `control` | `audit_complete` ou prazo | Controle lê a ata e emite alertas |
| `closed` | — | ambiente revela ao vencedor o custo real (`execution`) |

## Agentes

### Licitantes (`BaseBidder`)

Percebem edital, fase, placar, rejeições próprias, resultado e os atos do Pregoeiro
endereçados a eles; conhecem só o **custo estimado** próprio (o real aparece se vencerem).

- **Reativo** (`bidder.py`): margem fixa de 25%, cobre o líder até o piso, declara
  desistência quando não consegue cobrir. No julgamento: aceita o alvo se cobrir o piso,
  senão contrapropõe o piso, senão recusa.
- **BDI** (`bdi_bidder.py`): crenças sobre o piso de cada rival, sobre o valor de referência
  sigiloso (média dos valores revelados) e sobre o **viés do próprio estimador de custo**;
  desejos `!participar`, `!liderar`, `!negociar`; intenções com reconsideração; planos com
  gatilho/contexto/corpo, incluindo `proposta_selada` (modo fechado),
  `contraproposta_teto` (fica logo abaixo do teto que acredita existir) e
  `contraproposta_dividida`.
- **LLM** (`llm_bidder.py`): prompt com edital, modo, estado e histórico; saídas estruturadas
  `LLMDecision` e `LLMNegotiation`; guardrails registrados no `rationale`; falha do provedor
  vira ação segura.

### Pregoeiro (`pregoeiro.py`)

Recebe a classificação em privado. Para cada colocado, em ordem: negocia (alvo = valor de
referência se estiver acima; senão 2% de redução; até 2 rodadas), desclassifica se continuar
acima da referência, abre diligência se o preço estiver abaixo do limiar de exequibilidade
(75% da referência), convoca para habilitação e habilita ou inabilita. Eliminado um
licitante, chama o próximo; sem ninguém, declara o certame fracassado.

### Controle (`controle.py`)

Lê só a ata de auditoria (não vê custos nem gabarito). Regras por certame: ato obrigatório
não praticado, adjudicação acima da referência, violações de barramento, atos do Pregoeiro
recusados, proposta de cobertura, preço alto com baixa dispersão. Regra de temporada:
rodízio de vencedores em ciclo regular **sem disputa** entre os membros. Todo alerta tem
gravidade, regra, IDs de evento como evidência e recomendação (registrar, apurar, anular).
`Controle.replay(eventos)` refaz a auditoria a partir do JSONL com o mesmo resultado.

## Rastreabilidade dos requisitos do DSM3

| Requisito | Onde está | Evidência |
| --- | --- | --- |
| 1. Comunicação com conteúdo e finalidade claros | catálogo `src/models/acts.py`; `docs/protocolo.md` §3 | testes de barramento e adversariais (ato fora do catálogo, papel errado, schema) |
| 2. Protocolo de interação documentado | `protocols.yaml`, `src/protocol.py`, `docs/protocolo.md` | `tests/protocol/test_protocol_contract.py` |
| 3. Coordenação, negociação, cooperação ou planejamento | estigmergia (placar/fases); negociação Pregoeiro ↔ licitante; planos BDI | `tests/agents/test_pregoeiro.py`, `tests/agents/test_bdi_bidder.py` |
| 4. Conflito, falha ou alternativa | convocação do próximo, diligência, prazos, `atos_nao_praticados`, isolamento de agente | `tests/fault/`, `docs/protocolo.md` §6 |
| 5. Testes integrados e cenários automatizados | `tests/e2e/test_scenarios.py`, `tests/invariants.py`, `tests/scenarios.py` | `uv run pytest -m e2e` |
| 6. Evidências de comportamento coletivo | `experiments/`, `results/` | tabela e figuras abaixo |

## Testes

`uv run pytest` na versão entregue: **144 aprovados, 1 pulado** (o teste do cliente Agno real é
pulado sem a dependência `agno`).

| Grupo (`-m`) | Aprovados | O que protege |
| --- | --- | --- |
| `unit` | 54 | barramento, ambiente, fases, licitantes, Pregoeiro, Controle |
| `protocol` | 14 | contrato das máquinas de estado e consistência YAML × catálogo |
| `adversarial` | 40 | permissões, sigilo, schema, triagem, ordem do protocolo |
| `e2e` | 28 | cenários nomeados e invariantes em 20 temporadas (10 sementes × 2 modos) |
| `fault` | 8 | Pregoeiro, Controle, licitante e provedor LLM fora do ar; agente com bug |

## Evidências de comportamento coletivo

10 sementes × 30 certames por configuração; LLM = mock. Gerado por
`experiments/dsm3_evidencias.py` (`results/dsm3_resumo.md`).

| Configuração | Eficiência alocativa | Deságio médio | Lucro real < 0 | Alertas |
| --- | --- | --- | --- | --- |
| A · aberto, custos sorteados | 77% ± 5% | 19,5% | 0% | 2 (cobertura, baixa) |
| B · fechado | 51% ± 7% | 14,2% | 0% | 1 (dispersão, média) |
| C · fechado, custo incerto, valor sigiloso | 45% ± 7% | 17,5% | 10% | 0 |
| D · aberto, capacidade limitada | 81% ± 10% | 9,0% | 0% | 0 |
| E · conluio plantado (gabarito) | 33% | 4,9% | 0% | rodízio em 10/10 sementes |

Observado:

- **O mecanismo decide quanto a estratégia pesa.** No modo fechado a eficiência cai de 77%
  para 51% (45% com custo incerto): o vencedor passa a depender da margem escolhida, e não
  só do custo (`results/fig_eficiencia.png`, `fig_fechado_lances.png`).
- **Maldição do vencedor.** Com custo incerto e estimadores otimistas, 10% dos contratos
  dão prejuízo real; o BDI aprende o viés e sobe o próprio piso (`cost_bias`).
- **Adaptação sem canal direto.** A margem do BDI cai e volta a subir ao longo da temporada
  em resposta ao que observa dos rivais; o reativo fica fixo em 25% (`fig_margens.png`).
- **O Controle separa rodízio combinado de rodízio legítimo**: alerta em todas as sementes
  do conluio plantado e em nenhuma da rotação por capacidade (`fig_rodizio.png`).

Interpretação e limites: no modo aberto com custos sorteados a cada certame, os 23% de
ineficiência vêm sobretudo do BDI desistindo cedo (`desistencia_antecipada`) com base em
crenças sobre rivais formadas em certames com outros custos. É um erro de crença, não do
ambiente: o histórico deixa de informar quando o custo muda a cada certame. Os números com o
licitante LLM vêm do mock. A comparação sistemática entre tipos de licitante, com hipótese e
teste estatístico, é o DSM4.

## Estrutura

```
src/
  agents/  agent.py · base_bidder.py · bidder.py · bdi_bidder.py · llm_bidder.py · llm_client.py
           pregoeiro.py · controle.py
  env/     event_bus.py · tender.py · tender_record.py · simulation_clock.py
  models/  acts.py · event.py · tender_notice.py
  phase.py · protocol.py · runner.py · bidsim/__init__.py (CLI)
protocols.yaml · metrics.yaml
docs/      protocolo.md · formal_model.md · threat_model.md · CHECKPOINTS.md · arquitetura.mmd
tests/     unit (env/, agents/) · protocol/ · adversarial/ · e2e/ · fault/ · invariants.py · scenarios.py · doubles.py
experiments/  dsm3_evidencias.py · figuras.py
results/   CSVs, resumo e figuras gerados
scripts/   empacotar.sh
```

## Limitações conhecidas

- Identidades aparecem no placar durante a disputa (no pregão real ficam ocultas até o fim).
- Execução síncrona por ticks; a ordem dos agentes é embaralhada a cada tick.
- Fora do escopo: impugnação, recurso, homologação, empate ficto ME/EPP, Área demandante,
  tools externas (CP7) e base de conhecimento (CP8).
- A exequibilidade usa o custo declarado pelo próprio licitante (sempre o estimado, sem
  declarações falsas).
- O Controle tem falsos positivos de gravidade baixa/média em temporadas honestas (3 em
  1.200 certames das configurações A–D): proposta de cobertura e preço alto com baixa
  dispersão.
- Resultados com o licitante LLM usam o mock; execução com modelo real só em amostra pequena,
  por custo de API.

## Entrega

`./scripts/empacotar.sh` gera o ZIP só com arquivos versionados (sem `.venv`, caches ou logs).
