# Resultados: dsm4/s1_ordem

5 braço(s) × 30 semente(s) × 30 certames; LLM = mock; commit e5cc2fe. Média por temporada e IC 95% entre sementes.

## Por braço

| order_seed | eficiência | deságio % | lucro vencedor | prejuízo | recursos/certame | alertas/certame |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 0.50 [0.47; 0.53] | 19.2 [18.9; 19.5] | 54.0 [51.0; 57.0] | 0.09 [0.07; 0.11] | 0.08 [0.07; 0.10] | 0.06 [0.05; 0.08] |
| 1 | 0.50 [0.47; 0.53] | 19.1 [18.9; 19.4] | 55.1 [52.3; 57.9] | 0.09 [0.07; 0.11] | 0.08 [0.07; 0.10] | 0.06 [0.04; 0.07] |
| 2 | 0.49 [0.46; 0.52] | 19.2 [18.9; 19.4] | 54.5 [52.0; 57.1] | 0.09 [0.07; 0.11] | 0.08 [0.06; 0.10] | 0.06 [0.04; 0.07] |
| 3 | 0.51 [0.47; 0.55] | 19.2 [18.9; 19.4] | 55.3 [52.5; 58.2] | 0.09 [0.07; 0.10] | 0.08 [0.06; 0.10] | 0.06 [0.04; 0.08] |
| 4 | 0.50 [0.47; 0.54] | 19.1 [18.9; 19.4] | 55.4 [52.9; 57.9] | 0.08 [0.06; 0.10] | 0.08 [0.07; 0.10] | 0.06 [0.04; 0.08] |

## Por tipo de licitante

| order_seed | tipo | nº | participação nas vitórias | lucro por agente |
| --- | --- | --- | --- | --- |
| 2 | bdi | 2 | 0.44 [0.41; 0.47] | 353.8 [318.6; 388.9] |
| 2 | llm | 1 | 0.18 [0.16; 0.21] | 301.2 [244.4; 358.0] |
| 2 | reativo | 2 | 0.38 [0.35; 0.40] | 307.7 [281.3; 334.1] |
| 1 | bdi | 2 | 0.45 [0.41; 0.48] | 357.6 [319.2; 395.9] |
| 1 | llm | 1 | 0.17 [0.14; 0.19] | 271.9 [220.5; 323.3] |
| 1 | reativo | 2 | 0.39 [0.36; 0.41] | 326.7 [292.1; 361.2] |
| 4 | bdi | 2 | 0.41 [0.38; 0.45] | 329.3 [294.4; 364.1] |
| 4 | llm | 1 | 0.18 [0.16; 0.21] | 304.6 [241.5; 367.8] |
| 4 | reativo | 2 | 0.40 [0.38; 0.43] | 343.3 [311.0; 375.5] |
| 3 | bdi | 2 | 0.45 [0.41; 0.48] | 359.0 [323.5; 394.5] |
| 3 | llm | 1 | 0.17 [0.14; 0.19] | 277.2 [221.9; 332.5] |
| 3 | reativo | 2 | 0.38 [0.36; 0.41] | 326.3 [292.4; 360.1] |
| 0 | bdi | 2 | 0.44 [0.40; 0.47] | 342.6 [309.9; 375.3] |
| 0 | llm | 1 | 0.18 [0.16; 0.20] | 305.8 [254.3; 357.3] |
| 0 | reativo | 2 | 0.38 [0.36; 0.41] | 308.4 [277.7; 339.0] |

## Comparações pareadas (b − a), eficiência e deságio

| fator | demais fatores | a | b | métrica | diferença | IC 95% | p | p (Holm) | dz |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| order_seed | — | 0 | 1 | efficiency | -0.002 | [-0.022; 0.020] | 0.919 | 1.000 | -0.04 |
| order_seed | — | 0 | 1 | discount_pct | -0.052 | [-0.187; 0.087] | 0.465 | 1.000 | -0.14 |
| order_seed | — | 0 | 2 | efficiency | -0.013 | [-0.038; 0.014] | 0.386 | 1.000 | -0.18 |
| order_seed | — | 0 | 2 | discount_pct | -0.041 | [-0.149; 0.076] | 0.494 | 1.000 | -0.13 |
| order_seed | — | 0 | 3 | efficiency | 0.008 | [-0.021; 0.037] | 0.663 | 1.000 | 0.09 |
| order_seed | — | 0 | 3 | discount_pct | -0.044 | [-0.153; 0.068] | 0.455 | 1.000 | -0.14 |
| order_seed | — | 0 | 4 | efficiency | 0.000 | [-0.029; 0.028] | 1.000 | 1.000 | 0.00 |
| order_seed | — | 0 | 4 | discount_pct | -0.056 | [-0.206; 0.087] | 0.468 | 1.000 | -0.14 |
| order_seed | — | 1 | 2 | efficiency | -0.011 | [-0.032; 0.012] | 0.390 | 1.000 | -0.18 |
| order_seed | — | 1 | 2 | discount_pct | 0.011 | [-0.118; 0.148] | 0.872 | 1.000 | 0.03 |
| order_seed | — | 1 | 3 | efficiency | 0.010 | [-0.013; 0.032] | 0.469 | 1.000 | 0.15 |
| order_seed | — | 1 | 3 | discount_pct | 0.009 | [-0.106; 0.128] | 0.884 | 1.000 | 0.03 |
| order_seed | — | 1 | 4 | efficiency | 0.002 | [-0.022; 0.023] | 0.926 | 1.000 | 0.03 |
| order_seed | — | 1 | 4 | discount_pct | -0.004 | [-0.133; 0.124] | 0.952 | 1.000 | -0.01 |
| order_seed | — | 2 | 3 | efficiency | 0.021 | [-0.008; 0.049] | 0.192 | 1.000 | 0.26 |
| order_seed | — | 2 | 3 | discount_pct | -0.003 | [-0.115; 0.114] | 0.965 | 1.000 | -0.01 |
| order_seed | — | 2 | 4 | efficiency | 0.013 | [-0.009; 0.034] | 0.291 | 1.000 | 0.22 |
| order_seed | — | 2 | 4 | discount_pct | -0.015 | [-0.142; 0.112] | 0.823 | 1.000 | -0.04 |
| order_seed | — | 3 | 4 | efficiency | -0.008 | [-0.038; 0.021] | 0.659 | 1.000 | -0.09 |
| order_seed | — | 3 | 4 | discount_pct | -0.013 | [-0.137; 0.109] | 0.839 | 1.000 | -0.04 |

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
