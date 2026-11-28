# Resultados: dsm4/e5_falhas

7 braço(s) × 30 semente(s) × 30 certames; LLM = mock; commit e5cc2fe. Média por temporada e IC 95% entre sementes.

## Por braço

| variant | eficiência | deságio % | lucro vencedor | prejuízo | recursos/certame | alertas/certame |
| --- | --- | --- | --- | --- | --- | --- |
| sem_falha | 0.49 [0.46; 0.53] | 19.1 [18.8; 19.3] | 55.0 [52.0; 58.0] | 0.07 [0.05; 0.09] | 0.36 [0.32; 0.40] | 0.39 [0.35; 0.43] |
| pregoeiro_fora_no_julgamento | 0.51 [0.48; 0.54] | 17.9 [17.6; 18.2] | 68.0 [65.6; 70.3] | 0.05 [0.04; 0.07] | 0.00 [0.00; 0.00] | 1.00 [1.00; 1.00] |
| pregoeiro_fora_no_recurso | 0.44 [0.40; 0.47] | 18.4 [18.1; 18.6] | 56.2 [53.7; 58.7] | 0.06 [0.04; 0.08] | 0.35 [0.31; 0.39] | 0.27 [0.24; 0.30] |
| controle_fora | 0.51 [0.48; 0.54] | 19.1 [18.9; 19.4] | 55.9 [52.5; 59.3] | 0.08 [0.06; 0.10] | 0.38 [0.34; 0.42] | 0.00 [0.00; 0.00] |
| licitante_fora_na_disputa | 0.42 [0.40; 0.45] | 17.9 [17.7; 18.1] | 60.0 [57.8; 62.2] | 0.07 [0.05; 0.09] | 0.34 [0.29; 0.39] | 1.31 [1.26; 1.37] |
| licitante_com_bug | 0.42 [0.40; 0.45] | 17.9 [17.7; 18.1] | 60.0 [57.8; 62.2] | 0.07 [0.05; 0.09] | 0.34 [0.29; 0.39] | 1.31 [1.26; 1.37] |
| provedor_llm_fora | 0.44 [0.41; 0.47] | 17.8 [17.5; 18.2] | 61.9 [59.1; 64.7] | 0.07 [0.06; 0.09] | 0.36 [0.32; 0.40] | 0.41 [0.37; 0.45] |

## Por tipo de licitante

| variant | tipo | nº | participação nas vitórias | lucro por agente |
| --- | --- | --- | --- | --- |
| licitante_fora_na_disputa | bdi | 2 | 0.56 [0.53; 0.59] | 481.1 [442.5; 519.7] |
| licitante_fora_na_disputa | llm | 1 | 0.21 [0.18; 0.24] | 365.1 [302.6; 427.7] |
| licitante_fora_na_disputa | reativo | 2 | 0.23 [0.21; 0.26] | 211.3 [179.8; 242.9] |
| pregoeiro_fora_no_recurso | bdi | 2 | 0.41 [0.37; 0.44] | 327.5 [288.7; 366.2] |
| pregoeiro_fora_no_recurso | llm | 1 | 0.19 [0.16; 0.21] | 315.1 [258.7; 371.4] |
| pregoeiro_fora_no_recurso | reativo | 2 | 0.41 [0.38; 0.43] | 331.1 [292.0; 370.1] |
| controle_fora | bdi | 2 | 0.42 [0.39; 0.46] | 333.1 [294.0; 372.1] |
| controle_fora | llm | 1 | 0.20 [0.17; 0.22] | 333.5 [281.6; 385.4] |
| controle_fora | reativo | 2 | 0.38 [0.35; 0.41] | 310.6 [272.4; 348.7] |
| provedor_llm_fora | bdi | 2 | 0.56 [0.53; 0.59] | 504.2 [458.5; 549.9] |
| provedor_llm_fora | llm | 1 | 0.00 [0.00; 0.00] | 0.0 [0.0; 0.0] |
| provedor_llm_fora | reativo | 2 | 0.44 [0.41; 0.47] | 397.1 [345.6; 448.6] |
| licitante_com_bug | bdi | 2 | 0.56 [0.53; 0.59] | 481.1 [442.5; 519.7] |
| licitante_com_bug | com_bug | 1 | 0.00 [0.00; 0.00] | 0.0 [0.0; 0.0] |
| licitante_com_bug | llm | 1 | 0.21 [0.18; 0.24] | 365.1 [302.6; 427.7] |
| licitante_com_bug | reativo | 1 | 0.23 [0.21; 0.26] | 422.7 [359.6; 485.8] |
| sem_falha | bdi | 2 | 0.42 [0.39; 0.46] | 333.9 [288.9; 379.0] |
| sem_falha | llm | 1 | 0.19 [0.16; 0.22] | 297.0 [239.4; 354.5] |
| sem_falha | reativo | 2 | 0.38 [0.35; 0.41] | 315.4 [280.4; 350.5] |
| pregoeiro_fora_no_julgamento | bdi | 2 | 0.43 [0.40; 0.46] | 403.0 [364.9; 441.1] |
| pregoeiro_fora_no_julgamento | llm | 1 | 0.18 [0.15; 0.21] | 396.5 [324.2; 468.9] |
| pregoeiro_fora_no_julgamento | reativo | 2 | 0.39 [0.36; 0.42] | 418.1 [380.7; 455.6] |

## Comparações pareadas (b − a), eficiência e deságio

| fator | demais fatores | a | b | métrica | diferença | IC 95% | p | p (Holm) | dz |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| variant | — | sem_falha | pregoeiro_fora_no_julgamento | efficiency | 0.017 | [-0.010; 0.044] | 0.304 | 0.304 | 0.21 |
| variant | — | sem_falha | pregoeiro_fora_no_julgamento | discount_pct | -1.190 | [-1.327; -1.056] | 0.000 | 0.000 | -3.07 |
| variant | — | sem_falha | pregoeiro_fora_no_recurso | efficiency | -0.056 | [-0.089; -0.020] | 0.005 | 0.016 | -0.57 |
| variant | — | sem_falha | pregoeiro_fora_no_recurso | discount_pct | -0.731 | [-0.889; -0.559] | 0.000 | 0.000 | -1.58 |
| variant | — | sem_falha | controle_fora | efficiency | 0.019 | [-0.001; 0.041] | 0.114 | 0.228 | 0.32 |
| variant | — | sem_falha | controle_fora | discount_pct | 0.033 | [-0.071; 0.128] | 0.530 | 0.530 | 0.12 |
| variant | — | sem_falha | licitante_fora_na_disputa | efficiency | -0.069 | [-0.106; -0.036] | 0.001 | 0.004 | -0.69 |
| variant | — | sem_falha | licitante_fora_na_disputa | discount_pct | -1.159 | [-1.338; -0.999] | 0.000 | 0.000 | -2.42 |
| variant | — | sem_falha | licitante_com_bug | efficiency | -0.069 | [-0.103; -0.033] | 0.001 | 0.004 | -0.69 |
| variant | — | sem_falha | licitante_com_bug | discount_pct | -1.159 | [-1.331; -0.992] | 0.000 | 0.000 | -2.42 |
| variant | — | sem_falha | provedor_llm_fora | efficiency | -0.056 | [-0.084; -0.028] | 0.001 | 0.004 | -0.71 |
| variant | — | sem_falha | provedor_llm_fora | discount_pct | -1.269 | [-1.542; -1.026] | 0.000 | 0.000 | -1.71 |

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
