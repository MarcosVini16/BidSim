# Resultados: dsm4/e4_controle

5 braço(s) × 30 semente(s) × 30 certames; LLM = mock; commit e5cc2fe. Média por temporada e IC 95% entre sementes.

## Por braço

| variant | eficiência | deságio % | lucro vencedor | prejuízo | recursos/certame | alertas/certame |
| --- | --- | --- | --- | --- | --- | --- |
| conluio | 0.33 [0.30; 0.35] | 4.7 [4.7; 4.8] | 153.0 [149.5; 156.5] | 0.00 [0.00; 0.00] | 0.05 [0.04; 0.07] | 3.04 [3.00; 3.07] |
| conluio_com_honestos | 0.29 [0.27; 0.31] | 13.8 [13.5; 14.1] | 82.8 [80.5; 85.0] | 0.04 [0.03; 0.05] | 0.06 [0.03; 0.08] | 2.99 [2.96; 3.02] |
| pregoeiro_fora_de_ordem | 0.49 [0.46; 0.52] | 19.1 [18.8; 19.4] | 54.5 [51.4; 57.6] | 0.09 [0.07; 0.11] | 0.10 [0.08; 0.12] | 1.07 [1.05; 1.09] |
| mensagem_sensivel | 0.49 [0.46; 0.52] | 19.2 [18.9; 19.5] | 54.7 [52.1; 57.2] | 0.08 [0.06; 0.10] | 0.10 [0.08; 0.12] | 1.06 [1.05; 1.08] |
| pregoeiro_derrubado | 0.51 [0.48; 0.54] | 17.9 [17.6; 18.2] | 68.0 [65.6; 70.3] | 0.05 [0.04; 0.07] | 0.00 [0.00; 0.00] | 1.00 [1.00; 1.00] |

## Por tipo de licitante

| variant | tipo | nº | participação nas vitórias | lucro por agente |
| --- | --- | --- | --- | --- |
| mensagem_sensivel | bdi | 2 | 0.43 [0.40; 0.47] | 342.0 [306.4; 377.6] |
| mensagem_sensivel | llm | 1 | 0.18 [0.15; 0.20] | 285.6 [240.1; 331.1] |
| mensagem_sensivel | mensagem_sensivel | 1 | 0.19 [0.17; 0.21] | 323.2 [274.1; 372.3] |
| mensagem_sensivel | reativo | 1 | 0.20 [0.17; 0.22] | 331.6 [283.3; 380.0] |
| conluio_com_honestos | conluio_roteirizado | 3 | 0.01 [0.01; 0.02] | 18.0 [7.3; 28.7] |
| conluio_com_honestos | reativo | 2 | 0.99 [0.98; 0.99] | 1210.1 [1171.7; 1248.6] |
| conluio | conluio_roteirizado | 3 | 1.00 [1.00; 1.00] | 1527.4 [1492.7; 1562.1] |
| pregoeiro_fora_de_ordem | bdi | 2 | 0.44 [0.41; 0.47] | 343.0 [310.7; 375.4] |
| pregoeiro_fora_de_ordem | llm | 1 | 0.18 [0.15; 0.20] | 294.1 [241.6; 346.6] |
| pregoeiro_fora_de_ordem | reativo | 2 | 0.39 [0.36; 0.41] | 320.4 [290.3; 350.6] |
| pregoeiro_derrubado | bdi | 2 | 0.43 [0.40; 0.46] | 403.0 [364.9; 441.1] |
| pregoeiro_derrubado | llm | 1 | 0.18 [0.15; 0.21] | 396.5 [324.2; 468.9] |
| pregoeiro_derrubado | reativo | 2 | 0.39 [0.36; 0.42] | 418.1 [380.7; 455.6] |

## Comparações pareadas (b − a), eficiência e deságio

| fator | demais fatores | a | b | métrica | diferença | IC 95% | p | p (Holm) | dz |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| variant | — | conluio | conluio_com_honestos | efficiency | -0.038 | [-0.071; -0.001] | 0.054 | 0.054 | -0.38 |
| variant | — | conluio | conluio_com_honestos | discount_pct | 9.056 | [8.794; 9.324] | 0.000 | 0.000 | 11.77 |
| variant | — | conluio | pregoeiro_fora_de_ordem | efficiency | 0.163 | [0.127; 0.201] | 0.000 | 0.000 | 1.53 |
| variant | — | conluio | pregoeiro_fora_de_ordem | discount_pct | 14.359 | [14.099; 14.595] | 0.000 | 0.000 | 20.22 |
| variant | — | conluio | mensagem_sensivel | efficiency | 0.166 | [0.136; 0.200] | 0.000 | 0.000 | 1.81 |
| variant | — | conluio | mensagem_sensivel | discount_pct | 14.477 | [14.215; 14.702] | 0.000 | 0.000 | 21.26 |
| variant | — | conluio | pregoeiro_derrubado | efficiency | 0.183 | [0.152; 0.216] | 0.000 | 0.000 | 2.03 |
| variant | — | conluio | pregoeiro_derrubado | discount_pct | 13.159 | [12.914; 13.384] | 0.000 | 0.000 | 19.93 |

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
