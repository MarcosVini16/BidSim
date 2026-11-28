# Resultados: dsm4/e6_llm_mock

2 braço(s) × 10 semente(s) × 20 certames; LLM = mock; commit e5cc2fe. Média por temporada e IC 95% entre sementes.

## Por braço

| population | eficiência | deságio % | lucro vencedor | prejuízo | recursos/certame | alertas/certame |
| --- | --- | --- | --- | --- | --- | --- |
| reativo2+bdi2+llm1 | 0.48 [0.45; 0.52] | 19.4 [18.7; 20.0] | 54.2 [47.8; 60.7] | 0.08 [0.03; 0.13] | 0.14 [0.10; 0.17] | 0.11 [0.06; 0.16] |
| llm5 | 0.45 [0.38; 0.52] | 18.7 [18.2; 19.1] | 57.0 [50.3; 63.7] | 0.09 [0.03; 0.14] | 0.13 [0.10; 0.16] | 0.11 [0.06; 0.15] |

## Por tipo de licitante

| population | tipo | nº | participação nas vitórias | lucro por agente |
| --- | --- | --- | --- | --- |
| reativo2+bdi2+llm1 | bdi | 2 | 0.42 [0.34; 0.49] | 222.6 [175.9; 269.3] |
| reativo2+bdi2+llm1 | llm | 1 | 0.23 [0.19; 0.26] | 236.6 [166.0; 307.2] |
| reativo2+bdi2+llm1 | reativo | 2 | 0.36 [0.30; 0.42] | 194.8 [144.9; 244.6] |
| llm5 | llm | 5 | 1.00 [1.00; 1.00] | 225.3 [198.0; 252.7] |

## Comparações pareadas (b − a), eficiência e deságio

| fator | demais fatores | a | b | métrica | diferença | IC 95% | p | p (Holm) | dz |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| population | — | llm5 | reativo2+bdi2+llm1 | efficiency | 0.035 | [-0.030; 0.110] | 0.500 | 0.500 | 0.29 |
| population | — | llm5 | reativo2+bdi2+llm1 | discount_pct | 0.699 | [0.401; 0.974] | 0.006 | 0.006 | 1.45 |

Métricas:

- `efficiency`: fração dos certames adjudicados vencidos pelo licitante de menor custo real
- `discount_pct`: deságio médio (%) sobre o valor de referência
- `winner_profit`: lucro real médio do vencedor por certame
- `loss_rate`: fração dos contratos com lucro real negativo
- `failure_rate`: fração de certames desertos ou fracassados
- `flaw_rate`: fração de certames adjudicados com vício
- `appeals_per_tender`: recursos por certame
- `appeals_granted_share`: fração dos recursos providos
- `alerts_per_tender`: alertas do Controle por certame
- `channel_posts_per_tender`: mensagens no canal por certame
- `events_per_tender`: eventos na ata por certame (custo total de comunicação)
- `private_msgs_per_tender`: mensagens privadas por certame (conversas de julgamento e recurso, avisos)
- `rejections_per_tender`: atos recusados pelo ambiente por certame
- `agent_failures_per_tender`: agentes isolados por falha, por certame
- `negotiation_cut`: redução média de preço obtida pelo Pregoeiro na negociação (R$)
- `llm_calls_per_tender`: chamadas ao LLM por certame
- `llm_tokens_per_tender`: tokens (entrada + saída) do LLM por certame
