# Resumo das evidências do DSM3

Gerado por `experiments/dsm3_evidencias.py --tenders 30 --seeds 10` (licitante LLM = mock). Eficiência = média ± desvio-padrão entre sementes.

| Configuração | Certames | Eficiência alocativa | Deságio médio (%) | Lucro real < 0 | Negociação reduziu preço | Desclassif./inabilit. | Recursos (providos) | Alertas (tipos) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A_aberto | 300 | 83% ± 5% | 20.0 | 0% | 90% | 0 | 15 (0) | nenhum |
| B_aberto_fechado | 300 | 47% ± 9% | 18.6 | 0% | 87% | 0 | 1 (0) | nenhum |
| C_fechado_contrafactual | 300 | 47% ± 10% | 13.7 | 0% | 95% | 0 | 0 (0) | preco_alto_baixa_dispersao (1) |
| D_completo | 300 | 44% ± 7% | 21.8 | 31% | 89% | 34 | 77 (53) | formalismo_excessivo (10), inabilitacao_revertida (53) |
| E_capacidade | 300 | 82% ± 4% | 8.9 | 0% | 100% | 0 | 0 (0) | nenhum |
| F_conluio_plantado | 300 | 33% ± 0% | 4.9 | 0% | 100% | 0 | 0 (0) | preco_alto_baixa_dispersao (300), proposta_cobertura (600), rodizio_vencedores (20) |
