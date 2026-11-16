# BidSim

Simulador multiagente de licitações públicas (pregão eletrônico, modo aberto, menor preço,
inspirado na Lei 14.133/2021). Licitantes autônomos disputam uma **série de certames** e
aprendem com o comportamento observado dos concorrentes.

Protótipo do DSM2 — Sistemas Multiagentes (UFSC).

## Como rodar

Requer Python ≥ 3.12 e [uv](https://docs.astral.sh/uv/).

```bash
uv sync                      # dependências básicas + dev
uv run python -m src.runner  # demonstração: 10 certames, 5 licitantes (2 reativos, 2 BDI, 1 LLM)
uv run python -m src.runner --tenders 20 --seed 7 --cost-noise 0.08
uv run pytest                # testes
```

O licitante LLM usa a API da Anthropic (Claude) via [Agno](https://docs.agno.com) quando
encontra a chave; sem chave, usa o `MockLLMClient` (sem rede):

```bash
uv sync --extra llm
export ANTHROPIC_API_KEY=sk-ant-...           # pega automaticamente
uv run python -m src.runner --reflect         # usa anthropic:claude-haiku-5-5
uv run python -m src.runner --llm anthropic:claude-sonnet-5-5   # outro modelo
uv run python -m src.runner --llm mock        # força o mock mesmo com chave
```

Outros provedores: `--llm openai:gpt-4o-mini` (com `OPENAI_API_KEY`) ou
`--llm ollama:llama3.2` (local). Também dá para fixar com `BIDSIM_LLM=...` e trocar o modelo
padrão da Anthropic com `BIDSIM_ANTHROPIC_MODEL=...`.

**Custo**: o licitante LLM só consulta o modelo quando o placar muda e não consulta quando
já é líder; respostas repetidas vêm do cache por `prompt_hash`. Comece com poucos certames
(`--tenders 3`) para ver o consumo no console da Anthropic.

Cada execução grava a **ata** em `logs/ata_<data>.jsonl` (um evento por linha, com
`rationale` completo — nível auditoria).

## Arquitetura

Fonte editável: `docs/arquitetura.mmd` (imagem: `docs/arquitetura.png`).

```mermaid
flowchart TB
    subgraph ENV["Ambiente (máquina de estados determinística)"]
        T["Tender<br/>fases · prazos · validação de lances<br/>placar · regra de menor preço · deságio"]
        C["SimulationClock<br/>ticks"]
    end

    BUS["EventBus (pub/sub)<br/>carimba tick/fase/certame<br/>público: rationale oculto · auditoria: integral"]
    ATA[("Ata JSONL<br/>TenderRecord")]

    R["Runner<br/>série de certames · choque de custo<br/>ordem aleatória por tick"]

    subgraph BIDDERS["Licitantes (BaseBidder) — só enxergam o estado público + o próprio custo"]
        B1["Bidder (reativo)<br/>regra condição-ação"]
        B2["BDIBidder<br/>crenças sobre concorrentes<br/>desejos → intenções → planos"]
        B3["LLMBidder<br/>prompt + memória de certames<br/>saída estruturada + guardrails"]
    end

    LLM["LLMClient<br/>Agno (OpenAI / Anthropic / Ollama)<br/>Mock · Scripted · Cache"]

    T -- "tender_notice · phase_change<br/>leaderboard_update · bid_rejected<br/>tender_result" --> BUS
    BUS -- "proposal (lances)" --> T
    BUS --> B1 & B2 & B3
    B1 & B2 & B3 -- "proposal · bidder_status" --> BUS
    BUS --> ATA
    B3 <--> LLM
    R -. "avança relógio,<br/>entrega caixas de entrada" .-> C
    R -.-> BIDDERS
    R -.-> T
```

Princípios (da proposta do DSM1):

- **Estigmergia**: licitantes não trocam mensagens entre si; reagem ao estado público
  publicado pelo ambiente.
- **Só o ambiente muda de fase** (`agent_id = 0`). O Runner apenas avança o relógio; nenhum
  agente é coordenador.
- **Envelopes selados**: na fase de propostas o placar não é publicado; ele aparece na
  abertura da disputa.
- **Rationale privado**: concorrentes recebem eventos com `rationale` vazio; a ata guarda
  tudo, para o futuro agente de Controle.

### Ciclo de um certame

| Fase            | Encerramento                                                          | O que acontece                                                                                 |
| --------------- | --------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| `publication` | imediato                                                              | edital (`TenderNotice`) publicado                                                            |
| `proposal`    | `proposal_ticks`                                                    | cada licitante propõe (selado) ou se abstém; sem propostas → certame **deserto**      |
| `dispute`     | `dispute_quiescence_ticks` sem lance novo, ou `dispute_max_ticks` | placar público; lances devem baixar ≥ intervalo mínimo e ficar ≤ valor de referência      |
| `judgement`   | imediato                                                              | menor preço vence (empate: lance mais antigo); `tender_result` com deságio e lances finais |
| `closed`      | —                                                                    | —                                                                                             |

## Licitantes

Todos herdam de `BaseBidder` (percepção comum, piso = `custo × (1 + margem mínima)`).

### `Bidder` — reativo (linha de base)

Propõe `custo × (1 + margem ideal)` e cobre o líder pelo intervalo mínimo até o próprio piso.
Não modela concorrentes nem aprende.

### `BDIBidder` — `src/agents/bdi_bidder.py`

- **Crenças**: estado do certame + um `CompetitorModel` por concorrente (piso estimado),
  revisado a cada lance observado (um lance abaixo do piso estimado refuta a crença) e a cada
  resultado (média móvel exponencial dos lances finais).
- **Desejos**: `!participar` (fase de propostas) e `!liderar` (disputa, quando não é líder).
- **Intenções**: compromisso *single-minded*; **reconsideração** quando o preço do líder muda.
- **Planos** (gatilho, contexto, corpo — estilo AgentSpeak), primeiro aplicável vence:
  | Gatilho         | Plano                      | Contexto                                                                            |
  | --------------- | -------------------------- | ----------------------------------------------------------------------------------- |
  | `!participar` | `abster`                 | piso > valor de referência                                                         |
  | `!participar` | `proposta_informada`     | há crença confiável sobre rivais → abre logo abaixo do piso do rival mais forte |
  | `!participar` | `proposta_padrao`        | sempre                                                                              |
  | `!liderar`    | `desistencia_antecipada` | rival já aceitou preço abaixo do meu piso                                         |
  | `!liderar`    | `cobrir_lider`           | líder − intervalo ≥ meu piso                                                     |
  | `!liderar`    | `lance_no_piso`          | ainda cabe um lance no piso                                                         |
  | `!liderar`    | `desistir`               | sempre                                                                              |
- **Falha de plano**: se o ambiente rejeita o lance (`bid_rejected`), o plano é marcado
  como falho para aquela intenção e o próximo plano aplicável é tentado.
- O `rationale` de cada ato traz desejo, plano, crenças usadas e justificativa.

### `LLMBidder` — `src/agents/llm_bidder.py`

- Monta um prompt com edital, custo, piso, placar e **histórico dos certames anteriores**
  (lances finais de cada concorrente); opcionalmente guarda uma **lição** escrita pelo próprio
  LLM ao fim de cada certame (`--reflect`).
- Pede saída estruturada (`LLMDecision`: `propor | cobrir | aguardar | desistir | abster`,
  preço, justificativa, confiança).
- **Guardrails** antes de publicar: nunca abaixo do piso, nunca acima do valor de referência,
  respeita o intervalo mínimo, converte ações incompatíveis com a fase; falha/timeout do LLM
  vira ação segura. Cada ajuste é registrado no `rationale`, junto com `modelo` e `prompt_hash`.
- Só consulta o LLM quando o placar muda (ou a cada `requery_ticks`) e não consulta quando
  já é líder — reduz custo de API.
- O prompt **não menciona** cartel, acordo ou coordenação (regra metodológica da proposta);
  há teste verificando isso.

## Estrutura

```
src/
  agents/  agent.py · base_bidder.py · bidder.py · bdi_bidder.py · llm_bidder.py · llm_client.py
  env/     event_bus.py · tender.py · tender_record.py · simulation_clock.py
  models/  event.py · tender_notice.py
  phase.py · runner.py · bidsim/__init__.py (CLI)
tests/     env/ · agents/ · test_phase.py · test_runner.py
```

## Testes

`uv run pytest` — 23 testes: regras do edital e ciclo de fases, visibilidade do barramento,
ata, planos BDI (abstenção, proposta informada, falha de plano → plano alternativo,
aprendizado entre certames), guardrails do LLM (piso, intervalo mínimo, falha de chamada),
ausência de vocabulário de conluio no prompt, execução ponta a ponta e reprodutibilidade
por semente.

## Limitações conhecidas (escopo do DSM2)

- Ainda não há Pregoeiro nem Controle: o julgamento é a regra de menor preço
do ambiente; não há negociação, habilitação, impugnação nem recurso.
- Identidades aparecem no placar durante a disputa (no pregão real ficam ocultas até o fim).
- Execução síncrona por ticks (não `asyncio`); a ordem dos agentes é embaralhada a cada tick.
