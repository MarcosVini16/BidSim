# Resultados: dsm4/e6_llm_real

2 braço(s) × 10 semente(s) × 20 certames; LLM = anthropic:claude-haiku-5-5; commit 6e74a86. Média por temporada e IC 95% entre sementes.

## Por braço

| population | eficiência | deságio % | lucro vencedor | prejuízo | recursos/certame | alertas/certame |
| --- | --- | --- | --- | --- | --- | --- |
| reativo2+bdi2+llm1 | 0.51 [0.46; 0.55] | 21.3 [20.6; 22.0] | 38.0 [30.3; 45.7] | 0.18 [0.12; 0.24] | 0.18 [0.13; 0.22] | 0.48 [0.40; 0.56] |
| llm5 | 0.59 [0.53; 0.65] | 23.8 [23.4; 24.2] | 17.4 [12.5; 22.4] | 0.33 [0.25; 0.41] | 0.13 [0.08; 0.18] | 2.31 [2.22; 2.40] |

## Por tipo de licitante

| population | tipo | nº | participação nas vitórias | lucro por agente |
| --- | --- | --- | --- | --- |
| reativo2+bdi2+llm1 | bdi | 2 | 0.35 [0.30; 0.41] | 154.8 [120.5; 189.0] |
| reativo2+bdi2+llm1 | llm | 1 | 0.23 [0.15; 0.31] | 53.8 [-0.7; 108.3] |
| reativo2+bdi2+llm1 | reativo | 2 | 0.42 [0.36; 0.47] | 189.7 [120.8; 258.6] |
| llm5 | llm | 5 | 1.00 [1.00; 1.00] | 67.1 [47.5; 86.7] |

## Comparações pareadas (b − a), eficiência e deságio

| fator | demais fatores | a | b | métrica | diferença | IC 95% | p | p (Holm) | dz |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| population | — | llm5 | reativo2+bdi2+llm1 | efficiency | -0.085 | [-0.160; -0.010] | 0.084 | 0.084 | -0.67 |
| population | — | llm5 | reativo2+bdi2+llm1 | discount_pct | -2.489 | [-2.791; -2.127] | 0.002 | 0.002 | -4.33 |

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
