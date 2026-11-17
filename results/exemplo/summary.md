# Resultados: exemplo

6 braço(s) × 6 semente(s) × 20 certames; LLM = mock; commit 8532153. Média por temporada e IC 95% entre sementes.

## Por braço

| tender.dispute_mode | population | eficiência | deságio % | lucro vencedor | prejuízo | recursos/certame | alertas/certame |
| --- | --- | --- | --- | --- | --- | --- | --- |
| aberto_fechado | reativo5 | 0.39 [0.27; 0.51] | 19.4 [18.9; 20.0] | 45.3 [33.9; 56.7] | 0.17 [0.10; 0.25] | 0.12 [0.05; 0.18] | 0.14 [0.05; 0.23] |
| aberto_fechado | bdi5 | 0.39 [0.28; 0.50] | 19.5 [19.0; 20.1] | 48.1 [37.9; 58.3] | 0.12 [0.04; 0.21] | 0.20 [0.11; 0.29] | 0.13 [0.04; 0.23] |
| aberto | reativo2+bdi2+llm1 | 0.48 [0.43; 0.54] | 20.7 [20.2; 21.2] | 41.7 [30.8; 52.7] | 0.14 [0.06; 0.22] | 0.17 [0.10; 0.25] | 0.10 [0.04; 0.16] |
| aberto | bdi5 | 0.53 [0.40; 0.66] | 17.5 [16.6; 18.3] | 76.6 [67.9; 85.3] | 0.09 [0.04; 0.14] | 0.21 [0.12; 0.30] | 0.22 [0.16; 0.27] |
| aberto | reativo5 | 0.57 [0.52; 0.63] | 22.3 [21.9; 22.6] | 32.4 [23.1; 41.6] | 0.18 [0.09; 0.28] | 0.10 [0.03; 0.17] | 0.11 [0.02; 0.19] |
| aberto_fechado | reativo2+bdi2+llm1 | 0.50 [0.47; 0.53] | 19.6 [18.8; 20.3] | 54.7 [46.3; 63.0] | 0.08 [0.00; 0.15] | 0.15 [0.08; 0.22] | 0.12 [0.03; 0.22] |

## Por tipo de licitante

| tender.dispute_mode | population | tipo | nº | participação nas vitórias | lucro por agente |
| --- | --- | --- | --- | --- | --- |
| aberto_fechado | reativo5 | reativo | 5 | 1.00 [1.00; 1.00] | 179.0 [133.2; 224.8] |
| aberto_fechado | bdi5 | bdi | 5 | 1.00 [1.00; 1.00] | 188.4 [148.4; 228.4] |
| aberto | reativo2+bdi2+llm1 | bdi | 2 | 0.37 [0.26; 0.48] | 168.0 [89.9; 246.2] |
| aberto | reativo2+bdi2+llm1 | llm | 1 | 0.15 [0.06; 0.24] | 109.3 [-0.2; 218.8] |
| aberto | reativo2+bdi2+llm1 | reativo | 2 | 0.48 [0.37; 0.60] | 185.9 [94.0; 277.8] |
| aberto | bdi5 | bdi | 5 | 1.00 [1.00; 1.00] | 302.3 [268.1; 336.4] |
| aberto | reativo5 | reativo | 5 | 1.00 [1.00; 1.00] | 127.4 [91.2; 163.7] |
| aberto_fechado | reativo2+bdi2+llm1 | bdi | 2 | 0.43 [0.34; 0.53] | 238.1 [198.8; 277.4] |
| aberto_fechado | reativo2+bdi2+llm1 | llm | 1 | 0.21 [0.15; 0.27] | 215.9 [127.6; 304.2] |
| aberto_fechado | reativo2+bdi2+llm1 | reativo | 2 | 0.36 [0.27; 0.45] | 193.1 [119.9; 266.3] |

## Comparações pareadas (b − a), eficiência e deságio

| fator | demais fatores | a | b | métrica | diferença | IC 95% | p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| tender.dispute_mode | population=reativo5 | aberto | aberto_fechado | eficiencia | -0.183 | [-0.267; -0.067] | 0.062 |
| tender.dispute_mode | population=reativo5 | aberto | aberto_fechado | desagio_pct | -2.819 | [-3.127; -2.479] | 0.031 |
| tender.dispute_mode | population=bdi5 | aberto | aberto_fechado | eficiencia | -0.142 | [-0.267; 0.033] | 0.188 |
| tender.dispute_mode | population=bdi5 | aberto | aberto_fechado | desagio_pct | 2.074 | [1.700; 2.495] | 0.031 |
| tender.dispute_mode | population=reativo2+bdi2+llm1 | aberto | aberto_fechado | eficiencia | 0.017 | [-0.017; 0.058] | 0.750 |
| tender.dispute_mode | population=reativo2+bdi2+llm1 | aberto | aberto_fechado | desagio_pct | -1.138 | [-1.414; -0.869] | 0.031 |
| population | tender.dispute_mode=aberto_fechado | bdi5 | reativo2+bdi2+llm1 | eficiencia | 0.108 | [0.033; 0.183] | 0.125 |
| population | tender.dispute_mode=aberto_fechado | bdi5 | reativo2+bdi2+llm1 | desagio_pct | 0.022 | [-0.522; 0.635] | 0.969 |
| population | tender.dispute_mode=aberto_fechado | bdi5 | reativo5 | eficiencia | 0.000 | [-0.058; 0.058] | 1.000 |
| population | tender.dispute_mode=aberto_fechado | bdi5 | reativo5 | desagio_pct | -0.085 | [-0.543; 0.437] | 0.812 |
| population | tender.dispute_mode=aberto_fechado | reativo2+bdi2+llm1 | reativo5 | eficiencia | -0.108 | [-0.192; -0.017] | 0.156 |
| population | tender.dispute_mode=aberto_fechado | reativo2+bdi2+llm1 | reativo5 | desagio_pct | -0.107 | [-0.340; 0.161] | 0.438 |
| population | tender.dispute_mode=aberto | bdi5 | reativo2+bdi2+llm1 | eficiencia | -0.050 | [-0.125; 0.058] | 0.469 |
| population | tender.dispute_mode=aberto | bdi5 | reativo2+bdi2+llm1 | desagio_pct | 3.233 | [2.706; 3.705] | 0.031 |
| population | tender.dispute_mode=aberto | bdi5 | reativo5 | eficiencia | 0.042 | [-0.033; 0.125] | 0.500 |
| population | tender.dispute_mode=aberto | bdi5 | reativo5 | desagio_pct | 4.808 | [4.216; 5.335] | 0.031 |
| population | tender.dispute_mode=aberto | reativo2+bdi2+llm1 | reativo5 | eficiencia | 0.092 | [0.042; 0.150] | 0.062 |
| population | tender.dispute_mode=aberto | reativo2+bdi2+llm1 | reativo5 | desagio_pct | 1.574 | [1.411; 1.765] | 0.031 |

Métricas:

- `eficiencia`: fração dos certames adjudicados vencidos pelo licitante de menor custo real
- `desagio_pct`: deságio médio (%) sobre o valor de referência
- `lucro_vencedor`: lucro real médio do vencedor por certame
- `prejuizo`: fração dos contratos com lucro real negativo
- `fracasso`: fração de certames desertos ou fracassados
- `vicio`: fração de certames adjudicados com vício
- `recursos`: recursos por certame
- `recursos_providos`: fração dos recursos providos
- `alertas`: alertas do Controle por certame
- `mensagens_canal`: mensagens no canal por certame
