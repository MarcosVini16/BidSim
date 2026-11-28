# Resultados: dsm4/e3_pregoeiro

7 braço(s) × 30 semente(s) × 30 certames; LLM = mock; commit e5cc2fe. Média por temporada e IC 95% entre sementes.

## Por braço

| variant | eficiência | deságio % | lucro vencedor | prejuízo | recursos/certame | alertas/certame |
| --- | --- | --- | --- | --- | --- | --- |
| regra | 0.52 [0.49; 0.56] | 18.0 [17.7; 18.3] | 67.7 [65.5; 69.9] | 0.06 [0.05; 0.07] | 0.00 [0.00; 0.00] | 0.00 [0.00; 0.00] |
| pedido1_sem_saneamento | 0.51 [0.47; 0.54] | 18.5 [18.2; 18.7] | 61.0 [58.2; 63.7] | 0.07 [0.05; 0.09] | 0.17 [0.13; 0.21] | 0.17 [0.13; 0.21] |
| pedido2_sem_saneamento | 0.50 [0.47; 0.54] | 19.1 [18.8; 19.4] | 55.5 [52.6; 58.5] | 0.07 [0.05; 0.09] | 0.17 [0.14; 0.20] | 0.17 [0.13; 0.21] |
| pedido5_sem_saneamento | 0.49 [0.46; 0.52] | 20.6 [20.3; 20.9] | 40.2 [37.8; 42.7] | 0.13 [0.11; 0.16] | 0.20 [0.16; 0.23] | 0.17 [0.13; 0.20] |
| pedido1_com_saneamento | 0.50 [0.47; 0.53] | 18.4 [18.1; 18.7] | 61.8 [58.9; 64.7] | 0.06 [0.05; 0.08] | 0.03 [0.02; 0.04] | 0.00 [-0.00; 0.01] |
| pedido2_com_saneamento | 0.50 [0.47; 0.53] | 19.1 [18.8; 19.4] | 54.8 [51.9; 57.8] | 0.07 [0.05; 0.09] | 0.03 [0.02; 0.05] | 0.00 [0.00; 0.00] |
| pedido5_com_saneamento | 0.48 [0.45; 0.51] | 20.5 [20.2; 20.8] | 39.7 [37.2; 42.2] | 0.15 [0.12; 0.17] | 0.07 [0.05; 0.08] | 0.00 [-0.00; 0.00] |

## Por tipo de licitante

| variant | tipo | nº | participação nas vitórias | lucro por agente |
| --- | --- | --- | --- | --- |
| pedido5_com_saneamento | bdi | 2 | 0.43 [0.40; 0.46] | 276.7 [250.6; 302.8] |
| pedido5_com_saneamento | llm | 1 | 0.17 [0.15; 0.19] | 188.0 [151.2; 224.8] |
| pedido5_com_saneamento | reativo | 2 | 0.40 [0.37; 0.43] | 220.3 [193.2; 247.5] |
| regra | bdi | 2 | 0.45 [0.42; 0.49] | 438.4 [393.1; 483.8] |
| regra | llm | 1 | 0.17 [0.15; 0.20] | 361.4 [293.8; 429.1] |
| regra | reativo | 2 | 0.37 [0.34; 0.40] | 396.3 [355.6; 437.0] |
| pedido1_sem_saneamento | bdi | 2 | 0.44 [0.40; 0.48] | 376.1 [331.3; 420.9] |
| pedido1_sem_saneamento | llm | 1 | 0.18 [0.15; 0.20] | 329.4 [272.2; 386.6] |
| pedido1_sem_saneamento | reativo | 2 | 0.38 [0.35; 0.41] | 361.0 [323.2; 398.8] |
| pedido5_sem_saneamento | bdi | 2 | 0.44 [0.41; 0.48] | 277.7 [245.2; 310.2] |
| pedido5_sem_saneamento | llm | 1 | 0.18 [0.16; 0.20] | 203.4 [168.3; 238.4] |
| pedido5_sem_saneamento | reativo | 2 | 0.38 [0.35; 0.41] | 209.0 [176.9; 241.1] |
| pedido2_sem_saneamento | bdi | 2 | 0.44 [0.41; 0.47] | 346.8 [307.9; 385.8] |
| pedido2_sem_saneamento | llm | 1 | 0.18 [0.15; 0.20] | 288.4 [234.6; 342.3] |
| pedido2_sem_saneamento | reativo | 2 | 0.38 [0.35; 0.42] | 328.8 [291.0; 366.6] |
| pedido2_com_saneamento | bdi | 2 | 0.44 [0.40; 0.47] | 338.1 [302.3; 374.0] |
| pedido2_com_saneamento | llm | 1 | 0.17 [0.15; 0.19] | 290.8 [238.3; 343.2] |
| pedido2_com_saneamento | reativo | 2 | 0.39 [0.36; 0.43] | 336.6 [298.6; 374.6] |
| pedido1_com_saneamento | bdi | 2 | 0.43 [0.40; 0.47] | 371.2 [331.5; 410.9] |
| pedido1_com_saneamento | llm | 1 | 0.17 [0.15; 0.20] | 338.5 [274.8; 402.3] |
| pedido1_com_saneamento | reativo | 2 | 0.40 [0.36; 0.43] | 384.1 [341.6; 426.5] |

## Comparações pareadas (b − a), eficiência e deságio

| fator | demais fatores | a | b | métrica | diferença | IC 95% | p | p (Holm) | dz |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| variant | — | regra | pedido1_sem_saneamento | efficiency | -0.017 | [-0.048; 0.013] | 0.340 | 0.382 | -0.19 |
| variant | — | regra | pedido1_sem_saneamento | discount_pct | 0.436 | [0.271; 0.597] | 0.000 | 0.000 | 0.92 |
| variant | — | regra | pedido2_sem_saneamento | efficiency | -0.022 | [-0.051; 0.006] | 0.164 | 0.382 | -0.28 |
| variant | — | regra | pedido2_sem_saneamento | discount_pct | 1.049 | [0.885; 1.202] | 0.000 | 0.000 | 2.33 |
| variant | — | regra | pedido5_sem_saneamento | efficiency | -0.032 | [-0.063; -0.002] | 0.059 | 0.293 | -0.37 |
| variant | — | regra | pedido5_sem_saneamento | discount_pct | 2.546 | [2.320; 2.763] | 0.000 | 0.000 | 4.05 |
| variant | — | regra | pedido1_com_saneamento | efficiency | -0.024 | [-0.053; 0.004] | 0.127 | 0.382 | -0.30 |
| variant | — | regra | pedido1_com_saneamento | discount_pct | 0.394 | [0.227; 0.559] | 0.000 | 0.000 | 0.82 |
| variant | — | regra | pedido2_com_saneamento | efficiency | -0.026 | [-0.052; 0.001] | 0.090 | 0.360 | -0.34 |
| variant | — | regra | pedido2_com_saneamento | discount_pct | 1.069 | [0.886; 1.234] | 0.000 | 0.000 | 2.16 |
| variant | — | regra | pedido5_com_saneamento | efficiency | -0.043 | [-0.073; -0.014] | 0.013 | 0.075 | -0.51 |
| variant | — | regra | pedido5_com_saneamento | discount_pct | 2.484 | [2.272; 2.681] | 0.000 | 0.000 | 4.30 |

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
