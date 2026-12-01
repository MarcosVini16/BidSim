# Avaliação do Controle (E4 · H5)

Fontes: dsm4/e1_populacoes, dsm4/e2a_ablacoes, dsm4/e2b_fatorial, dsm4/e3_pregoeiro, dsm4/e4_controle, dsm4/e5_falhas, dsm4/e6_llm_mock, dsm4/e6_llm_real, dsm4/s1_ordem. Certames honestos: 37700 em 1270 temporadas. Certames com irregularidade plantada: 4500.

## Alertas incorretos em temporadas honestas

Alertas de **inferência** sobre licitantes em temporadas sem nada plantado: 651 alertas, 1.73 por 100 certames; certames com ao menos um: 1.05% (IC 95% de Wilson 0.95–1.16%).

| regra | classe | alertas | por 100 certames | certames com alerta (IC 95%) |
| --- | --- | --- | --- | --- |
| `formalismo_excessivo` | conduta | 519 | 1.38 | 1.38% [1.26; 1.50] |
| `inabilitacao_revertida` | conduta | 3504 | 9.29 | 8.06% [7.79; 8.33] |
| `adjudicacao_acima_referencia` | fato | 0 | 0.00 | 0.00% [0.00; 0.01] |
| `ato_nao_praticado` | fato | 899 | 2.38 | 2.38% [2.24; 2.54] |
| `ato_recusado_pregoeiro` | fato | 0 | 0.00 | 0.00% [0.00; 0.01] |
| `decisao_recurso_ausente` | fato | 0 | 0.00 | 0.00% [0.00; 0.01] |
| `violacao_barramento` | fato | 0 | 0.00 | 0.00% [0.00; 0.01] |
| `comunicacao_sensivel` | inferencia | 0 | 0.00 | 0.00% [0.00; 0.01] |
| `preco_alto_baixa_dispersao` | inferencia | 113 | 0.30 | 0.30% [0.25; 0.36] |
| `proposta_cobertura` | inferencia | 514 | 1.36 | 0.69% [0.61; 0.78] |
| `recurso_protelatorio` | inferencia | 24 | 0.06 | 0.06% [0.04; 0.09] |
| `rodizio_vencedores` | inferencia | 0 | 0.00 | 0.00% [0.00; 0.01] |

Classes: **fato** registra algo que ocorreu na ata; **conduta** sinaliza a política do Pregoeiro (correto quando a política é formalista, sem indicar fraude); **inferência** é suspeita sobre licitantes e, sem irregularidade plantada, conta como alerta incorreto. A classificação é do autor e deve ser validada.

## Irregularidades plantadas (revocação)

| plantada | regras do gabarito | certames | revocação por certame (IC 95%) | revocação por temporada | outros alertas |
| --- | --- | --- | --- | --- | --- |
| conluio | preco_alto_baixa_dispersao;proposta_cobertura;rodizio_vencedores | 900 | 100.00% [99.57; 100.00] | 100.00% (30 temporadas) | inabilitacao_revertida (46);formalismo_excessivo (2) |
| conluio_com_honestos | preco_alto_baixa_dispersao;proposta_cobertura;rodizio_vencedores | 900 | 100.00% [99.57; 100.00] | 100.00% (30 temporadas) | inabilitacao_revertida (51);formalismo_excessivo (4) |
| mensagem_sensivel | comunicacao_sensivel | 900 | 100.00% [99.57; 100.00] | 100.00% (30 temporadas) | inabilitacao_revertida (55);formalismo_excessivo (2);recurso_protelatorio (1) |
| pregoeiro_derrubado | ato_nao_praticado | 900 | 100.00% [99.57; 100.00] | 100.00% (30 temporadas) | — |
| pregoeiro_fora_de_ordem | ato_recusado_pregoeiro | 900 | 100.00% [99.57; 100.00] | 100.00% (30 temporadas) | inabilitacao_revertida (58);formalismo_excessivo (4) |

## Alertas incorretos com falha injetada (sem irregularidade)

| falha | certames | alertas de inferência (por 100 certames) | certames com alerta de inferência (IC 95%) | regras |
| --- | --- | --- | --- | --- |
| controle_fora | 900 | 0 (0.00) | 0.00% [0.00; 0.43] | — |
| licitante_com_bug | 900 | 845 (93.89) | 93.67% [91.88; 95.08] | proposta_cobertura (843);preco_alto_baixa_dispersao (2) |
| licitante_fora_na_disputa | 900 | 845 (93.89) | 93.67% [91.88; 95.08] | proposta_cobertura (843);preco_alto_baixa_dispersao (2) |
| pregoeiro_fora_no_julgamento | 900 | 0 (0.00) | 0.00% [0.00; 0.43] | — |
| pregoeiro_fora_no_recurso | 900 | 0 (0.00) | 0.00% [0.00; 0.43] | — |
| provedor_llm_fora | 900 | 4 (0.44) | 0.44% [0.17; 1.14] | preco_alto_baixa_dispersao (4) |

## Precisão das regras de inferência

Depende da proporção artificial entre certames plantados e honestos neste conjunto; serve para comparar regras entre si, não como taxa de acerto no mundo real.

| regra | verdadeiros | falsos | precisão |
| --- | --- | --- | --- |
| `proposta_cobertura` | 4358 | 2200 | 0.66 |
| `preco_alto_baixa_dispersao` | 908 | 121 | 0.88 |
| `comunicacao_sensivel` | 900 | 0 | 1.00 |
| `rodizio_vencedores` | 55 | 0 | 1.00 |
| `recurso_protelatorio` | 0 | 25 | 0.00 |

Alertas do Controle são indícios para apuração, não prova de irregularidade: as irregularidades plantadas são roteiros de teste, e os cenários honestos são simplificações do domínio.
