# Como montar os experimentos do DSM4

O código do DSM3 já cobre o que o DSM4 precisa variar. Um experimento é um arquivo YAML;
nada no código precisa mudar.

## 1. Fluxo

```bash
uv run python -m experiments.run experiments/meu_experimento.yaml --dry-run   # confere braços e tamanho
uv run python -m experiments.run experiments/meu_experimento.yaml             # gera results/<nome>/
uv run --group analysis python -m experiments.analyze results/<nome> --figures
```

Com LLM real, antes de tudo:

```bash
uv sync --extra llm && export ANTHROPIC_API_KEY=...
uv run python scripts/validate_llm.py --llm anthropic:claude-haiku-5-5 --experiment experiments/meu_experimento.yaml
# com estimativa em dólares: acrescente os preços atuais do modelo (US$ por milhão de tokens), ex.:
#   --price-in 1.0 --price-out 5.0
```

O script roda poucos certames, mostra cada decisão do LLM e os ajustes dos guardrails, mede
chamadas e tokens e projeta o custo do experimento. Os preços por milhão de tokens são
parâmetros: confira os valores do modelo escolhido.

## 2. O que dá para variar (chaves do YAML)

| Chave | Valores | O que muda |
| --- | --- | --- |
| `population` | `{reativo: n, bdi: n, llm: n}` | composição do mercado (homogênea ou mista) |
| `tender.dispute_mode` | `aberto`, `aberto_fechado`, `fechado` (contrafactual) | mecanismo |
| `tender.confidential_benchmark` | `true`/`false` | orçamento sigiloso |
| `tender.anonymous_board` | `true`/`false` | identidade no placar |
| `tender.communication_channel` | `true`/`false` | canal entre licitantes |
| `tender.appeals` | `true`/`false` | prazo de recurso |
| `tender.exequibility_threshold`, `negotiation_rounds`, `final_round_margin`, ... | números | parâmetros do edital (`TenderConfig`) |
| `market.cost_model` | `uniforme`, `lognormal`, `choque` | distribuição dos custos |
| `market.cost_range`, `cost_median`, `cost_sigma`, `cost_noise` | números | forma da distribuição |
| `market.common_noise` | número | componente comum (todos os custos se movem juntos) |
| `market.estimate_noise`, `estimate_bias` | números | custo incerto e viés do estimador |
| `market.capacity_penalty`, `capacity_tenders` | números | capacidade ocupada após vencer |
| `market.doc_failure_prob`, `doc_sanable_share` | números | pendências documentais |
| `pregoeiro.sanear`, `negotiation_ask`, `always_negotiate` | políticas | conduta do Pregoeiro |
| `bidders.<tipo>.<parâmetro>` | ex.: `bdi: {learning_rate: 0.3, caution: 2}`, `reativo: {ideal_margin: 0.15}` | estratégias |
| `tenders`, `seeds` | inteiros | tamanho da temporada e réplicas |

## 3. Desenho recomendado

- **Unidade de análise = temporada** (braço × semente). `analyze.py` já agrega por semente.
- **Pelo menos 10 sementes** por braço (CP12). Com números aleatórios comuns, todos os braços
  com o mesmo número de licitantes veem os mesmos custos na mesma semente: as comparações são
  pareadas e precisam de menos réplicas para o mesmo poder.
- **Compare tipos de duas formas**: populações homogêneas (5 BDI × 5 reativos × 5 LLM: o que
  cada tipo produz para a Administração) e um "invasor" (1 BDI entre 4 reativos: o que o tipo
  ganha contra os demais).
- **LLM real só onde ele é o fator**: braços sem LLM rodam com o mock em segundos; use o cache
  em disco e o teto `llm_max_calls`.
- **Métricas** (`metrics.yaml`): eficiência alocativa, deságio, lucro real do vencedor,
  prejuízo, participação nas vitórias por tipo, lucro por agente, recursos, alertas.
- **Ameaças à validade a registrar**: mock não é LLM; o BDI tem planos escritos à mão; a
  disputa é em ticks; o modelo jurídico é um subconjunto da Lei 14.133.

## 4. Exemplo

`experiments/exemplo.yaml` cruza modo de disputa × população (6 braços × 6 sementes × 20
certames) e roda em cerca de 2 segundos com o mock.

## 5. DSM4: hipóteses registradas e experimentos

Hipóteses formuladas no planejamento do DSM4 (20/11/2026) e aprovadas pelo autor em
28/11/2026, **antes** de qualquer execução. Depois da aprovação, um piloto do E1 com 10
sementes serviu só para dimensionar a amostra: a meia largura do IC da eficiência (5–9
pontos) levou a 30 sementes por braço. As hipóteses não foram alteradas depois disso.

| ID | Hipótese (direção esperada) | Experimento |
| --- | --- | --- |
| H1 | Populações BDI têm deságio maior que reativas no aberto-fechado; a eficiência não difere no aberto | E1 |
| H2 | O BDI "invasor" entre 4 reativos tem participação nas vitórias acima de 1/n | E1 |
| H3 | Retirar o placar público (fechado) reduz a eficiência; retirar o anonimato e o canal não muda a eficiência | E2a, E2b |
| H4 | A negociação reduz o preço adjudicado; o saneamento reduz certames fracassados | E3 |
| H5 | Alertas em temporadas honestas são raros (≤ 1 a cada 100 certames); o conluio plantado é detectado em todas as sementes | E4 |
| H6 | Com Pregoeiro, Controle ou licitante fora do ar, todo certame termina e o Controle aponta os atos não praticados | E5 |
| H7 | Exploratória: um LLM real se comporta diferente do mock (sem direção prévia) | E6 |

| Experimento | YAML | Braços × sementes × certames |
| --- | --- | --- |
| E1 · populações | `experiments/dsm4/e1_populacoes.yaml` | 12 × 30 × 30 |
| E2a · ablações (um mecanismo por vez) | `experiments/dsm4/e2a_ablacoes.yaml` | 9 × 30 × 30 |
| E2b · fatorial sigilo × anonimato × canal | `experiments/dsm4/e2b_fatorial.yaml` | 8 × 30 × 30 |
| E3 · Pregoeiro | `experiments/dsm4/e3_pregoeiro.yaml` | 7 × 30 × 30 |
| E4 · Controle (plantados) | `experiments/dsm4/e4_controle.yaml` | 5 × 30 × 30 |
| E5 · falhas | `experiments/dsm4/e5_falhas.yaml` | 7 × 30 × 30 |
| S1 · ordem de execução | `experiments/dsm4/s1_ordem.yaml` | 5 × 30 × 30 |
| E6 · LLM real e par mock | `experiments/dsm4/e6_llm_real.yaml`, `e6_llm_mock.yaml` | 2 × 10 × 20 cada |

Regerar tudo o que usa mock (cerca de 3 minutos em 2 núcleos):

```bash
for e in e1_populacoes e2a_ablacoes e2b_fatorial e3_pregoeiro e4_controle e5_falhas s1_ordem e6_llm_mock; do
  uv run python -m experiments.run experiments/dsm4/$e.yaml
  uv run --group analysis python -m experiments.analyze results/dsm4/$e --figures
done
uv run python -m experiments.control_eval results/dsm4      # results/dsm4/controle/
```

Recursos do runner usados aqui: `variants` (braços nomeados, comparados com o primeiro),
`faults`, `planted`, `llm_outage`, `order_seed`; colunas de custo de comunicação e de uso do
LLM por certame; `replay:` para reexecutar o E6 só a partir do cache. Detalhes na docstring
de `experiments/run.py`.

**Decisões de desenho registradas durante a execução**

- A ablação da negociação usa `always_negotiate: false` (negocia só quando o preço passa da
  referência, caso em que é obrigatória). `negotiation_rounds: 0` não desliga a negociação.
- Nas variantes de conluio do E4 o edital publica a referência: o roteiro do conluio a usa.
- Braços com conjuntos de agentes diferentes (ex.: sem Controle) também mudam a ordem sorteada
  dos agentes; o S1 mede o tamanho desse efeito.
