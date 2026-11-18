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
uv run python scripts/validar_llm.py --llm anthropic:claude-haiku-5-5 --experimento experiments/meu_experimento.yaml
# com estimativa em dólares: acrescente os preços atuais do modelo (US$ por milhão de tokens), ex.:
#   --preco-entrada 1.0 --preco-saida 5.0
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
