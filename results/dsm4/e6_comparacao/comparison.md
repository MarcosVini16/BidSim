# Comparação pareada: mock × real

mock: `dsm4/e6_llm_mock` (LLM = mock); real: `dsm4/e6_llm_real` (LLM = anthropic:claude-haiku-5-5). Diferença = real − mock, pareada por semente; IC 95% por bootstrap; p por permutação de sinais, ajustado por Holm dentro de cada métrica.

## Braço {"population": "llm5"}

| métrica | mock | real | diferença | IC 95% | p (Holm) | dz |
| --- | --- | --- | --- | --- | --- | --- |
| efficiency | 0.450 | 0.590 | 0.140 | [0.065; 0.210] | 0.020 | 1.15 |
| discount_pct | 18.663 | 23.800 | 5.136 | [4.911; 5.367] | 0.004 | 13.01 |
| winner_profit | 56.987 | 17.421 | -39.567 | [-45.558; -33.901] | 0.004 | -3.87 |
| loss_rate | 0.085 | 0.330 | 0.245 | [0.165; 0.320] | 0.008 | 1.80 |
| appeals_per_tender | 0.130 | 0.130 | -0.000 | [-0.040; 0.045] | 1.000 | -0.00 |
| events_per_tender | 49.455 | 37.930 | -11.525 | [-12.555; -10.310] | 0.004 | -6.02 |
| llm_calls_per_tender | 24.500 | 16.970 | -7.530 | [-8.250; -6.760] | 0.004 | -5.95 |

| tipo | margem média sobre o custo estimado (mock) | (real) | vitórias (mock) | (real) |
| --- | --- | --- | --- | --- |
| llm | 0.249 [0.246; 0.252] | 0.070 [0.066; 0.073] | 1.00 | 1.00 |

## Braço {"population": "reativo2+bdi2+llm1"}

| métrica | mock | real | diferença | IC 95% | p (Holm) | dz |
| --- | --- | --- | --- | --- | --- | --- |
| efficiency | 0.485 | 0.505 | 0.020 | [-0.020; 0.060] | 0.516 | 0.30 |
| discount_pct | 19.362 | 21.311 | 1.948 | [1.566; 2.294] | 0.004 | 3.17 |
| winner_profit | 54.245 | 38.016 | -16.229 | [-19.866; -11.927] | 0.004 | -2.35 |
| loss_rate | 0.080 | 0.180 | 0.100 | [0.055; 0.145] | 0.008 | 1.28 |
| appeals_per_tender | 0.135 | 0.175 | 0.040 | [0.005; 0.075] | 0.250 | 0.65 |
| events_per_tender | 54.285 | 44.325 | -9.960 | [-11.495; -8.170] | 0.004 | -3.50 |
| llm_calls_per_tender | 5.355 | 4.975 | -0.380 | [-0.875; 0.150] | 0.205 | -0.43 |

| tipo | margem média sobre o custo estimado (mock) | (real) | vitórias (mock) | (real) |
| --- | --- | --- | --- | --- |
| bdi | 0.225 [0.218; 0.232] | 0.226 [0.220; 0.231] | 0.42 | 0.35 |
| llm | 0.250 [0.247; 0.252] | 0.074 [0.068; 0.080] | 0.23 | 0.23 |
| reativo | 0.250 [0.250; 0.250] | 0.250 [0.250; 0.250] | 0.36 | 0.42 |

