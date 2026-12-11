# BidSim

Simulador multiagente de licitações públicas (pregão eletrônico, menor preço, inspirado na
Lei 14.133/2021 e na IN SEGES 73/2022). Licitantes autônomos (reativo, BDI e LLM) disputam uma
**temporada de certames**. Um **Pregoeiro** conduz negociação, diligência, habilitação e recurso.
Um agente de **Controle** audita a ata e emite alertas fundamentados. Pregoeiro, Controle e o
licitante BDI têm arquitetura BDI explícita.

Projeto da disciplina Sistemas Multiagentes (UFSC), concluído em dezembro de 2026. Os
experimentos finais avaliaram o sistema em 48.500 certames, 400 deles com o Claude Haiku 5.5
real como licitante. O relatório final está em
[`docs/BidSim — Relatório final (DSM4).pdf`](docs/BidSim%20%E2%80%94%20Relat%C3%B3rio%20final%20%28DSM4%29.pdf) e o resumo dos resultados, em
[`results/dsm4/RESULTADOS.md`](results/dsm4/RESULTADOS.md).

Principais resultados:

- A negociação do Pregoeiro reduz o preço, mas aumenta os contratos com prejuízo real.
- O placar público pesa no preço, não na eficiência alocativa.
- O Controle detecta todas as irregularidades plantadas, mas uma das regras confunde
  passividade com conluio quando o licitante é um LLM real.
- O LLM real é bem mais agressivo que o mock (margem de 7% contra 25%), e um terço dos
  contratos que ele vence dá prejuízo.

> **English summary.** BidSim is a multi-agent simulator of Brazilian public procurement
> (reverse electronic auctions). Reactive, BDI and LLM-based bidders compete over a season of
> tenders, a BDI auctioneer negotiates and rules on appeals, and a BDI auditor flags
> irregularities from the event log. It includes an executable interaction protocol, 250+
> tests (including adversarial and fault-injection tests) and a YAML-driven experiment runner
> with paired statistical analysis. Documentation is in Portuguese.

## Como rodar

Requer Python ≥ 3.12 e [uv](https://docs.astral.sh/uv/).

```bash
uv sync                                    # dependências + dev
uv run python -m src.runner                # 10 certames, modo aberto, 5 licitantes + Pregoeiro + Controle
uv run python -m src.runner --mode aberto_fechado --confidential --anonymous --channel --costs uniforme \
    --cost-uncertainty 0.06 --estimate-bias -0.04 --doc-failure 0.2
uv run python -m src.runner --no-auctioneer   # linha de base do DSM2: julgamento só pela regra de menor preço
uv run pytest                              # todos os testes
uv run pytest -m e2e                       # só os cenários ponta a ponta
```

Opções do runner: `--tenders`, `--seed`, `--mode aberto|aberto_fechado|fechado`, `--confidential`,
`--anonymous`, `--channel`, `--no-appeals`, `--cure-defects`, `--costs choque|uniforme|lognormal`,
`--cost-noise`, `--common-shock`, `--cost-uncertainty σ`, `--estimate-bias`, `--capacity`,
`--doc-failure`, `--no-auctioneer`, `--no-auditor`, `--llm`, `--reflect`, `--log`. Cada execução
grava a **ata** em `logs/ata_<data>.jsonl` (um evento por linha, com `rationale` completo,
`conversation_id` e `in_reply_to`).

### Experimentos (DSM4)

```bash
uv run python -m experiments.run experiments/exemplo.yaml                 # results/exemplo/*.csv
uv run --group analysis python -m experiments.analyze results/exemplo --figures
```

O YAML declara os fatores (modo de disputa, população, distribuição de custos, incerteza,
anonimato, canal, políticas do Pregoeiro, parâmetros das estratégias...) e o runner executa o
produto cartesiano × sementes com **números aleatórios comuns**. A análise agrega por
temporada e dá IC 95% e comparações pareadas (bootstrap e permutação, p ajustado por Holm,
d de Cohen pareado), efeitos de fatoriais e proporções raras com IC de Wilson. Guia completo
em `docs/experimentos.md`.

Experimentos do DSM4 (hipóteses H1–H7) em `experiments/dsm4/`, resultados em `results/dsm4/`
(resumo: `results/dsm4/RESULTADOS.md`):

```bash
uv run python -m experiments.run experiments/dsm4/e2a_ablacoes.yaml        # um experimento
uv run python -m experiments.control_eval results/dsm4                     # Controle × gabarito
uv run python scripts/demo.py                                              # demonstração (5 cenas)
```

### Licitante LLM

Usa a API da Anthropic via [Agno](https://docs.agno.com). Sem modelo configurado, usa o
`MockLLMClient` (sem rede): ele só imita respostas e **não** vale como resultado sobre LLMs.

#### Simulação com o LLM real

```bash
uv sync --extra llm
export ANTHROPIC_API_KEY=sk-ant-...
uv run python -m src.runner --tenders 3 --llm anthropic:claude-haiku-5-5
uv run python -m src.runner --tenders 3 --llm anthropic:claude-haiku-5-5 --mode aberto_fechado --confidential --channel
```

Com `ANTHROPIC_API_KEY` exportada e sem `--llm`, o runner **já usa a Anthropic** (modelo
padrão `claude-haiku-5-5`, ou o de `BIDSIM_ANTHROPIC_MODEL`). Para forçar o mock, use
`--llm mock`. Também funcionam `--llm openai:gpt-4o-mini` (com `OPENAI_API_KEY`) e
`--llm ollama:llama3.2` (local).

> **Atenção ao consumo de tokens.** O licitante LLM consulta o modelo:
> - na proposta;
> - a cada mudança do placar em que não está na liderança;
> - no lance final;
> - na negociação;
> - quando avalia um recurso;
> - mais uma vez por certame com `--reflect`.
>
> Com o mock, isso deu cerca de **9 chamadas por certame** por licitante LLM, e o prompt
> cresce com o histórico. Uma temporada de 30 certames passa de 250 chamadas. Comece com
> `--tenders 3` e confira o consumo no console da Anthropic.

Duas proteções valem por padrão no runner:

- **Teto de chamadas** (`--llm-max-calls`, padrão 300): acima dele, o licitante cai na
  ação segura e o motivo fica na ata.
- **Cache em disco** (`--llm-cache`, padrão `results/llm_cache.json`): repetir a mesma
  execução reaproveita as respostas e não gasta chamadas. Para desligar, use `--llm-cache ''`.

Ao final, o runner mostra quantas chamadas foram ao provedor e quantos tokens foram usados.

#### Validação e estimativa de custo

```bash
uv run python scripts/validate_llm.py --llm anthropic:claude-haiku-5-5 --experiment experiments/exemplo.yaml
```

O script roda poucos certames nos dois modos legais, mostra cada decisão e os ajustes dos
guardrails, mede chamadas e tokens e projeta quantas chamadas o experimento vai fazer. Para
ter também a estimativa em dólares, passe os preços atuais do modelo, em US$ por milhão de
tokens (confira na página de preços do provedor):

```bash
uv run python scripts/validate_llm.py --llm anthropic:claude-haiku-5-5 --experiment experiments/exemplo.yaml \
    --price-in 1.0 --price-out 5.0   # exemplo: troque pelos preços atuais do modelo
```

Nos experimentos, as mesmas proteções aparecem no YAML: `llm_cache` (cache em disco) e
`llm_max_calls` (teto por temporada).

### Evidências de comportamento coletivo (DSM3)

```bash
uv run python -m experiments.dsm3_evidence               # results/dsm3_*.csv e dsm3_summary.md
uv run --group analysis python -m experiments.figures      # results/fig_*.png (lidas só dos CSVs)
```

## Arquitetura

Fonte editável: `docs/arquitetura.mmd`. Protocolos: `docs/protocolo.md`. Modelo formal:
`docs/formal_model.md`. Requisitos: `docs/requirements.md`. Papéis: `roles.yaml`. Segurança:
`docs/threat_model.md`. Checkpoints: `docs/CHECKPOINTS.md`.

```mermaid
flowchart TB
    subgraph ENV["Ambiente (determinístico)"]
        T["Tender: fases · prazos · triagem · placar (anônimo opcional)<br/>aberto / aberto-fechado · regra de preço · recurso<br/>canal moderado · adjudicação"]
        N["Natureza (Runner): custo real e estimado<br/>componente comum · capacidade · documentos"]
    end
    BUS["EventBus + Port: autoria · catálogo de atos<br/>READ_POLICY · destinatário · bus_violation"]
    ATA[("Ata JSONL")]
    SPEC[["protocols.yaml"]]
    B["Licitantes: reativo · BDI · LLM"]
    P["Pregoeiro (BDI): negociação · diligência<br/>habilitação · recurso"]
    C["Controle (BDI): regras sobre a ata<br/>suspeita · alertas com evidência"]
    X["experiments/: runner YAML · análise pareada"]
    T --> BUS
    B --> BUS
    P --> BUS
    C --> BUS
    BUS --> T & B & P
    BUS -- auditoria --> C
    BUS --> ATA
    SPEC -.-> T & P
    N -.-> B
    X -.-> N
```

Princípios:

- **Estigmergia entre licitantes**: não trocam mensagens privadas; reagem ao estado público. O
  canal opcional é público, moderado pelo ambiente e registrado em ata.
- **Só o ambiente muda de fase.** O Pregoeiro decide sobre admissibilidade, habilitação e
  recursos, nunca sobre quem vence: a classificação é a regra de preço do ambiente.
- **Comunicação com conteúdo e finalidade explícitos**: todo ato está no catálogo
  (`src/models/acts.py`) com papel autorizado, schema estrito e finalidade.
- **Protocolo executável**: `protocols.yaml` descreve as máquinas de estado (certame,
  negociação, diligência, habilitação, recurso); ambiente e Pregoeiro rejeitam atos fora de ordem.
- **Falha vira registro, nunca travamento**: atos inválidos viram `bus_violation` ou
  `bid_rejected`/`act_rejected`; agente com bug fica isolado; Pregoeiro ausente gera
  `missing_acts`.

### Ciclo de um certame

| Fase | Encerramento | O que acontece |
| --- | --- | --- |
| `publication` | imediato | edital publicado (sem o valor de referência, se sigiloso); pseudônimos privados, se anônimo |
| `proposal` | `proposal_ticks` | propostas seladas; sem propostas → **deserto** |
| `dispute` | aberto: quiescência; aberto-fechado: **encerramento aleatório** | placar público; lances com intervalo mínimo |
| `final_round` (aberto-fechado) | lances recebidos ou prazo | quem está até 10% do melhor lance (mínimo 3) dá um **lance final fechado** |
| `judgement` | habilitação, fracasso ou prazo | Pregoeiro negocia, faz diligência abaixo do limiar, habilita; eliminado → próximo; prazo esgotado → adjudicação pela regra com vício |
| `appeal` | sem intenção, recursos decididos ou prazo | intenção, razões, contrarrazões e decisão; recurso provido reabre o julgamento uma vez |
| `control` | `audit_complete` ou prazo | Controle lê a ata e emite alertas |
| `closed` | — | ambiente revela ao vencedor o custo real (`execution`) |

O modo `fechado` puro existe só como **contrafactual** experimental: a lei veda o modo
fechado isolado no pregão de menor preço (art. 56, §1º).

## Agentes

### Licitantes (`BaseBidder`)

Percebem edital, fase, placar, rejeições próprias, resultado, canal e os atos do Pregoeiro
endereçados a eles. Conhecem só o **custo estimado** próprio; o real aparece se vencerem.

- **Reativo** (`bidder.py`): margem fixa de 25%; cobre o líder até o piso e declara
  desistência quando não consegue cobrir; no lance final, cobre o melhor lance até o piso. No
  julgamento, aceita o alvo se ele cobrir o piso; senão contrapropõe o piso; senão recusa.
  Recorre só quando foi inabilitado por pendência sanável.
- **BDI** (`bdi_bidder.py`):
  - **Crenças**:
    - sobre cada rival: o piso (com dispersão) e o lance típico, separados;
    - sobre o valor de referência sigiloso;
    - sobre o viés do próprio estimador de custo;
    - sobre a chance de provimento de cada fundamento de recurso.
  - **Desejos**: `!participar`, `!liderar`, `!lance_final`, `!negociar`, `!recorrer`.
  - **Intenções**: com reconsideração quando o líder muda ou um plano falha.
  - **Planos**:
    - a desistência antecipada só ocorre se o rival aceitar menos que o piso do BDI mesmo
      contando a incerteza da crença;
    - o recurso só é interposto se o valor esperado for positivo (chance acreditada × ganho − custo).
- **LLM** (`llm_bidder.py`): o prompt traz edital, modo, estado, histórico e canal. As saídas
  são estruturadas (`LLMDecision`, `LLMNegotiation`, `LLMAppeal`) e os guardrails ficam
  registrados no `rationale`. Falha do provedor ou teto atingido viram ação segura. O prompt
  descreve o canal de forma neutra e nunca menciona acordo ou cartel.

### Pregoeiro — `Auctioneer` (`auctioneer.py`) — BDI

- **Desejos**: `!julgar` e `!decidir_recurso`.
- **Intenção**: o candidato em análise ou o recurso em decisão. É reconsiderada quando chega
  uma resposta, quando um prazo esgota ou quando o julgamento é reaberto.
- **Planos** (17), por etapa:
  - **negociação**: o alvo é o valor de referência se o preço estiver acima dela; senão, 2% de
    redução; até 2 rodadas;
  - **desclassificação** quando o preço continua acima da referência;
  - **diligência** abaixo de 75% da referência;
  - **habilitação**: convocar, habilitar, sanear (art. 64, se `cure_defects=True`) e inabilitar;
  - **fracasso** declarado quando não sobra ninguém;
  - **recurso**: três planos de provimento e um de negativa.

### Controle — `Auditor` (`auditor.py`) — BDI

- **Base**: lê só a ata de auditoria e não vê custos nem gabarito.
- **Crença de suspeita**: cada alerta soma suspeita ao agente envolvido, e a suspeita decai a
  cada certame.
- **Investigação**: acima do limiar, abre a intenção `!investigar(agente)`. Enquanto ela dura,
  a gravidade dos alertas sobre esse agente sobe um nível.
- **Regras por certame**:
  - ato não praticado;
  - decisão de recurso ausente;
  - adjudicação acima da referência;
  - violações de barramento;
  - atos do Pregoeiro recusados;
  - proposta de cobertura;
  - preço alto com baixa dispersão;
  - comunicação sensível no canal;
  - inabilitação revertida.
- **Regras de temporada**:
  - rodízio de vencedores (ciclo regular **e** sem disputa);
  - recurso protelatório;
  - formalismo excessivo do Pregoeiro.
- **Reexecução**: `Auditor.replay(eventos)` refaz a auditoria a partir do JSONL com o mesmo
  resultado.

## Rastreabilidade dos requisitos do DSM3

| Requisito | Onde está | Evidência |
| --- | --- | --- |
| 1. Comunicação com conteúdo e finalidade claros | catálogo `src/models/acts.py`; `docs/protocolo.md` §3 | testes de barramento e adversariais |
| 2. Protocolo de interação documentado | `protocols.yaml`, `src/protocol.py`, `docs/protocolo.md` | `tests/protocol/test_protocol_contract.py` |
| 3. Coordenação, negociação, cooperação ou planejamento | estigmergia (placar, fases); negociação Pregoeiro ↔ licitante; planos BDI; recurso | `tests/agents/`, `tests/env/test_tender_mechanisms.py` |
| 4. Conflito, falha ou alternativa | convocação do próximo, diligência, recurso e reabertura, prazos, `missing_acts`, isolamento de agente, teto do LLM | `tests/fault/`, `docs/protocolo.md` §6 |
| 5. Testes integrados e cenários automatizados | `tests/e2e/`, `tests/invariants.py`, `tests/scenarios.py` | `uv run pytest -m e2e` |
| 6. Evidências de comportamento coletivo | `experiments/`, `results/` | tabela e figuras abaixo |

## Testes

`uv run pytest`: **251 testes coletados → 250 aprovados e 1 pulado**. O teste pulado
(`tests/agents/test_llm_bidder.py`) exige o pacote opcional `agno` (`uv sync --extra llm`);
sem ele, é ignorado. Nenhum teste chama uma API real.

| Grupo (`-m`) | Aprovados | O que protege |
| --- | --- | --- |
| `unit` | 86 (+1 pulado) | barramento, ambiente (aberto-fechado, anonimato, canal, recurso), licitantes, Pregoeiro, Controle |
| `protocol` | 16 | contrato das 5 máquinas de estado e consistência YAML × catálogo |
| `adversarial` | 46 | permissões, sigilo, schema, triagem, ordem do protocolo, cópia adulterada de evento |
| `integrity` | 40 | integridade das mensagens: cópias independentes, evento recebido = evento publicado, temporadas com licitante que adultera percepções ou reapresenta lances adulterados, 8 ordens de execução × 3 configurações |
| `e2e` | 52 | cenários nomeados, invariantes em 24 temporadas (8 sementes × 3 configurações), infraestrutura experimental (variantes, falhas, plantados, ordem, cache e modo só-cache) |
| `fault` | 10 | Pregoeiro (no julgamento e no recurso), Controle, licitante e provedor LLM fora do ar; teto de chamadas; agente com bug |

### Integridade das mensagens (correção pós-DSM3)

O feedback do DSM3 mostrou duas falhas: (1) a distribuição usava cópias rasas, e alterar o
placar recebido por um licitante alterava a caixa postal de outro e a ata; (2) o ambiente
conferia só `evt_id`, autor e ato, e aceitava uma cópia de lance com o preço trocado de 900
para 1. Correção:

- o barramento guarda na ata um **retrato** do conteúdo no momento da publicação e entrega
  **cópias independentes** a cada caixa postal, ao `recorder`, ao `audit_log` e ao próprio
  publicador; `Event` e os schemas de conteúdo são `frozen`; `history` é uma tupla;
- `EventBus.authenticate` compara o evento recebido **campo a campo** com o publicado
  (inclusive o conteúdo e o tipo do conteúdo); `Tender._screen` recusa a diferença como
  “adulterado”;
- `check_season` ganhou o invariante “todo valor do placar final foi publicado pelo próprio
  licitante”.

Os 1.800 certames das evidências do DSM3 reproduzem os mesmos CSVs, byte a byte, depois da
correção. Custo: a geração das evidências ficou cerca de 1,6× mais lenta (cópias por entrega).

## Evidências de comportamento coletivo

10 sementes × 30 certames por configuração; LLM = mock. Gerado por
`experiments/dsm3_evidence.py` (`results/dsm3_summary.md`).

| Configuração | Eficiência alocativa | Deságio médio | Lucro real < 0 | Recursos (providos) | Alertas |
| --- | --- | --- | --- | --- | --- |
| A · aberto | 83% ± 5% | 20,0% | 0% | 15 (0) | nenhum |
| B · aberto-fechado | 47% ± 9% | 18,6% | 0% | 1 (0) | nenhum |
| C · fechado (contrafactual) | 47% ± 10% | 13,7% | 0% | 0 | 1 (dispersão, média) |
| D · aberto-fechado, custo incerto, sigiloso, anônimo, canal, pendências | 44% ± 7% | 21,8% | 31% | 77 (53) | inabilitação revertida (53), formalismo excessivo (10) |
| E · aberto, capacidade limitada | 82% ± 4% | 8,9% | 0% | 0 | nenhum |
| F · conluio plantado (gabarito) | 33% | 4,9% | 0% | 0 | rodízio em 10/10 sementes |

Observado:

- **O lance fechado faz a estratégia decidir o vencedor, e isso vale no modo legal.** O
  aberto-fechado (B) reproduz o efeito do fechado puro (C): a eficiência cai de 83% para 47%
  porque o lance final fechado depende da margem escolhida (`results/fig_efficiency.png`).
  No aberto, a ineficiência restante vem sobretudo de custos mais próximos que o intervalo
  mínimo, que empatam pela ordem de chegada.
- **Maldição do vencedor.** Com custo incerto e estimadores otimistas (D), 31% dos contratos
  dão prejuízo real. O BDI aprende o viés e eleva a margem sobre o custo estimado ao longo da
  temporada (`fig_markups.png`).
- **Aprendizado sobre recursos.** No aberto, cada BDI recorre uma ou duas vezes alegando
  inexequibilidade do vencedor, tem o recurso negado e passa a não recorrer: a chance
  acreditada cai de 0,30 para 0,15 e depois 0,07.
- **Rigor formal custa recursos.** Com pendências sanáveis e o Pregoeiro sem saneamento (D),
  53 de 77 recursos são providos e o Controle aponta **formalismo excessivo** do Pregoeiro. Com
  `cure_defects=True`, os recursos desaparecem (`test_cure_policy_avoids_appeals`).
- **O Controle separa rodízio combinado de rodízio legítimo**: alerta em todas as sementes do
  conluio plantado e em nenhuma da rotação por capacidade (`fig_rotation.png`). Em 900
  certames honestos nos três modos, houve um único alerta, de gravidade baixa.
- **Canal**: em D, o LLM mock publicou 52 mensagens neutras, e nenhuma disparou o alerta de
  comunicação sensível. Se o canal gera coordenação com um LLM real é pergunta do DSM4.

Os números com o licitante LLM vêm do mock. A comparação sistemática entre tipos de
licitante, com hipótese e teste estatístico, é o DSM4.

## Estrutura

```
src/
  agents/  agent.py · base_bidder.py · bidder.py · bdi_bidder.py · llm_bidder.py · llm_client.py
           auctioneer.py · auditor.py
  env/     event_bus.py · tender.py · tender_record.py · simulation_clock.py
  models/  acts.py · event.py · tender_notice.py
  phase.py · protocol.py · runner.py · bidsim/__init__.py (CLI)
protocols.yaml · metrics.yaml · roles.yaml
docs/      protocolo.md · formal_model.md · requirements.md · threat_model.md · experimentos.md
           CHECKPOINTS.md · arquitetura.mmd · relatório final (PDF)
tests/     unit (env/, agents/) · protocol/ · adversarial/ · integrity/ · e2e/ · fault/ · invariants.py · scenarios.py · doubles.py
experiments/  run.py · analyze.py · compare.py · control_eval.py · planted.py · exemplo.yaml
              dsm3_evidence.py · figures.py · dsm4/ (YAMLs dos experimentos E1–E6 e S1)
results/   CSVs, resumos e figuras gerados (dsm4/: resultados finais e cache do LLM real)
scripts/   demo.py · llm_trace.py · validate_llm.py · package.sh
```

## Limitações conhecidas

- **Tempo e decisões de recurso**: a disputa é síncrona por ticks, e a ordem dos agentes é
  embaralhada a cada tick. O recurso é decidido pelo próprio Pregoeiro, sem autoridade
  superior, com um único ciclo por certame.
- **Fora do escopo**: impugnação, homologação, empate ficto ME/EPP, Área demandante, tools
  externas (CP7) e base de conhecimento (CP8).
- **Exequibilidade**: usa o custo declarado pelo próprio licitante, que é sempre o estimado,
  sem declarações falsas.
- **Placar anônimo**: o BDI perde a crença por rival durante a disputa e usa só o que aprendeu
  dos resultados. O resultado identifica os licitantes, como a ata real.
- **Controle**: as regras de texto do canal são palavras-chave e números, não interpretação
  semântica.
- **LLM**: as tabelas acima e os experimentos E1–E5 usam o mock. O LLM real foi avaliado só no
  E6 (`results/dsm4/`): uma rodada, um modelo (Claude Haiku 5.5), uma temperatura e 10 sementes.
  Respostas novas do modelo podem diferir; a reprodução exata vale só a partir do cache
  versionado (`results/dsm4/llm_cache.json`).
