# Resultados do DSM4 (rascunho para revisão do autor)

Gerado a partir de `results/dsm4/*/summary.md`, `comparisons.csv`, `effects.csv` e
`controle/control_eval.md`. LLM = **mock** em todos os experimentos abaixo; o E6 (LLM real)
está pendente. Unidade de análise: temporada (30 certames); 30 sementes por braço; IC 95%
entre sementes; diferenças pareadas por semente (números aleatórios comuns) com p ajustado
por Holm dentro de cada métrica. "pp" = pontos percentuais.

## Resumo por hipótese

| Hipótese | Resultado | Evidência principal |
| --- | --- | --- |
| H1 · BDI com deságio maior no aberto-fechado; eficiência igual no aberto | **Parcial** | Aberto-fechado: BDI×5 19,7% vs reativo×5 19,4% (+0,36 pp, IC [0,16; 0,55]). Aberto: a eficiência difere (reativo×5 0,64 vs BDI×5 0,59; +5,3 pp, IC [2,4; 8,2], Holm p = 0,04) e o BDI tem deságio 4,8 pp **menor** |
| H2 · BDI invasor vence acima de 1/n | **Não sustentada como geral** | Aberto-fechado: 23% das vitórias (IC [20; 25]) contra 20%, no limite. Aberto: 12% (IC [10; 14]), abaixo de 1/n |
| H3 · sem placar público cai a eficiência; anonimato e canal não mudam | **Parcial** | Sem placar: eficiência −1,7 pp (IC [−4,4; 0,8], sem diferença detectada), mas deságio −4,4 pp, lucro do vencedor +R$ 42,8 e prejuízo −21 pp. Anonimato e canal: nenhuma diferença detectada em E2a nem no fatorial E2b (nenhuma interação) |
| H4 · negociação reduz o preço; saneamento reduz fracassos | **Parcial** | Negociação: deságio +0,4 a +2,5 pp sobre a regra (redução de R$ 6,8 a R$ 28,1 por certame). Fracassos: zero em todos os braços, então a 2ª parte não é testável nesta configuração; o saneamento reduziu recursos de 0,17 para 0,03 por certame |
| H5 · alertas incorretos ≤ 1/100 certames; conluio detectado sempre | **Sustentada, com ressalva importante** | Honestos: 0,38 alerta de inferência por 100 certames (IC de Wilson [0,33; 0,45]%). Revocação de 100% nas 5 irregularidades plantadas. **Mas** com licitante fora do ar, `proposta_cobertura` dispara em 94% dos certames |
| H6 · todo certame termina e o Controle aponta o vício | **Sustentada** | Todos os 6.300 certames do E5 terminam, com e sem falha. Pregoeiro fora no julgamento: 100% com vício e `ato_nao_praticado`. Fora no recurso: 26% com vício, `decisao_recurso_ausente` em 239 certames |
| H7 · LLM real × mock | Pendente | E6 roda na máquina do autor |

## Achados que valem destaque no relatório

1. **O Pregoeiro troca preço por risco de prejuízo.** Contra a regra de menor preço, a
   negociação aumenta o deságio, mas com pedido de 5% o prejuízo do vencedor sobe de 6% para
   13–15% dos contratos (E3). Em E2a, retirar o Pregoeiro reduz o deságio em 1,2 pp e o
   prejuízo em 8,7 pp. Com custo incerto, apertar o preço empurra contratos para abaixo do
   custo real (maldição do vencedor).
2. **O placar público é o mecanismo que mais pesa no preço, não na eficiência.** Sem ele
   (proposta selada) o deságio cai 4,4 pp e os prejuízos quase somem (30% → 8%), com
   eficiência estatisticamente igual (E2a).
3. **O prazo de recurso melhora a eficiência.** Sem recursos, a eficiência cai 4,9 pp (IC
   [−7,6; −2,2], Holm p = 0,01). Explicação provável, a confirmar na ata: o recurso reverte
   inabilitações por pendência sanável que eliminavam o licitante mais barato.
4. **O Controle confunde falha com conluio.** Um licitante que cai na disputa deixa uma
   proposta alta sem lances, e a regra `proposta_cobertura` o acusa em 843 de 900 certames
   (E5). A regra `recurso_protelatorio` nunca acertou: 25 disparos, nenhum com irregularidade
   plantada.
5. **Negociar só quando é obrigatório é visto como vício.** Com `always_negotiate: false`, o
   Controle registra `ato_nao_praticado` em 899 de 900 certames: no modelo, a negociação é
   ato esperado do Pregoeiro. A ablação não é neutra para o Controle.
6. **Anonimato, canal e sigilo do orçamento não mudam o resultado com estes agentes.** Os
   licitantes do mock e o BDI pouco usam o que esses mecanismos escondem ou revelam; o
   efeito pode aparecer com LLM real (E6) ou com conluio (fora do escopo, H8 adiada).
7. **A ordem de execução importa pouco.** Entre 5 ordens com a mesma natureza (S1), as
   diferenças pareadas de eficiência ficam dentro de ±2 pp e nenhuma é significativa. O
   braço "sem Controle" (−2,3 pp, sem significância após Holm) está nessa faixa: retirar um
   agente muda a ordem sorteada, não o desfecho.

## Custo de comunicação

Eventos na ata por certame (E1): 49–64. Populações reativas falam mais (64 no aberto: cobrem
o líder a cada tick); o BDI e o LLM-mock param antes (50–51). Com LLM, ~26 chamadas por
certame na população LLM×5 e ~5,5 na mista. Sem o Pregoeiro, a ata tem 14,8 eventos a menos
por certame (E2a).

## Classificação dos alertas (validar)

`experiments/control_eval.py` separa as regras do Controle em **fato** (registra o que
ocorreu), **conduta** (política do Pregoeiro, como formalismo) e **inferência** (suspeita
sobre licitantes). Só alertas de inferência sem irregularidade plantada contam como
incorretos. Essa classificação é uma proposta e precisa da revisão do autor.

## Limites destes resultados

- O licitante LLM é o mock: os braços "LLM" medem o mock, não um modelo de linguagem.
- Os planos do BDI e as regras do Controle foram escritos à mão; as irregularidades
  plantadas são roteiros; a disputa é em ticks síncronos; o modelo jurídico é um recorte.
- "Sem diferença detectada" não prova igualdade: as meias-larguras dos IC (≈ 2–3 pp na
  eficiência) dizem que efeitos menores que isso não seriam vistos.
