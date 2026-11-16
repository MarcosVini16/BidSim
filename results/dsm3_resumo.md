# Resumo das evidências do DSM3

Gerado por `experiments/dsm3_evidencias.py --tenders 30 --seeds 10` (licitante LLM = mock). Eficiência = média ± desvio-padrão entre sementes.

| Configuração | Certames | Eficiência alocativa | Deságio médio (%) | Lucro real < 0 | Negociação reduziu preço | Desclassif./inabilit. | Alertas (tipos) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A_aberto | 300 | 77% ± 5% | 19.5 | 0% | 93% | 0 | proposta_cobertura (2) |
| B_fechado | 300 | 51% ± 7% | 14.2 | 0% | 95% | 0 | preco_alto_baixa_dispersao (1) |
| C_fechado_incerto_sigiloso | 300 | 45% ± 7% | 17.5 | 10% | 89% | 46 | nenhum |
| D_capacidade | 300 | 81% ± 10% | 9.0 | 0% | 100% | 0 | nenhum |
| E_conluio_plantado | 300 | 33% ± 0% | 4.9 | 0% | 100% | 0 | preco_alto_baixa_dispersao (300), proposta_cobertura (600), rodizio_vencedores (20) |
