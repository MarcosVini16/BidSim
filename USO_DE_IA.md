# Uso de IA

## DSM4

### Sessão de 20/11/2026: correções de integridade apontadas no feedback do DSM3

- Ferramenta: Claude (Anthropic), trabalhando na branch `dsm4/integridade-mensagens`.
- Entrada: o feedback do professor sobre o DSM3 (nota 8,8).

| Parte | Contribuição da IA | Revisão / decisão do autor |
|---|---|---|
| Barramento (`event_bus.py`) | Retrato do conteúdo na publicação; cópias independentes por caixa postal, `recorder`, `audit_log` e retorno ao publicador; `history` como tupla; `authenticate` com comparação campo a campo | ⏳ Aguardando revisão |
| Modelos (`event.py`, `acts.py`) | `Event` e schemas de conteúdo `frozen` | ⏳ Aguardando revisão |
| Ambiente (`tender.py`) | Triagem passa a usar `EventBus.authenticate` (recusa “adulterado”) | ⏳ Aguardando revisão |
| Testes | Grupo `integrity` (40 testes) e 6 adversariais novos; dublês `VandalBidder` e `ForgingBidder`; invariante “placar final só com lances publicados”; dois testes antigos reescritos para usar eventos autênticos | ⏳ Aguardando revisão |
| Documentação | Contagem de testes corrigida (README dizia 184 aprovados; eram 183 + 1 pulado), protocolo, threat model, CHECKPOINTS | ⏳ Aguardando revisão |

### Verificação

- Os testes novos foram rodados contra o código antigo: 44 falham (as duas falhas do
  feedback reproduzidas); com a correção, todos passam.
- `uv run pytest`: 229 aprovados, 1 pulado (pacote opcional `agno` não instalado).
- `uv run python -m experiments.dsm3_evidence` regenera `results/dsm3_*.csv` e o resumo
  idênticos byte a byte aos da entrega do DSM3.
- Custo medido: geração das evidências de 4,2 s para 6,8 s.

### Sessão de 28/11/2026: infraestrutura e rodada dos experimentos com mock

- Ferramenta: Claude (Anthropic), branch `dsm4/experimentos`, a partir do planejamento do
  DSM4 e das hipóteses H1–H7 aprovadas pelo autor antes da rodada.

| Parte | Contribuição da IA | Revisão / decisão do autor |
|---|---|---|
| Runner (`experiments/run.py`) | Variantes nomeadas, falhas por YAML, irregularidades plantadas, ordem de execução, custo de comunicação e uso do LLM por certame, latência, modelo e temperatura no `meta.json` | ⏳ Aguardando revisão |
| Cliente LLM | Latência por chamada, gravação do cache em lote e atômica, modo só-cache (`replay:`) | ⏳ Aguardando revisão |
| Agentes plantados (`experiments/planted.py`) | Conluio (movido de `tests/doubles.py`), Pregoeiro que pula a ordem, mensagem sensível, licitante com bug; gabarito do Controle | ⏳ Aguardando revisão |
| Análise | Holm, d de Cohen pareado, efeitos do fatorial, IC de Wilson; teste de permutação reescrito (~100× mais rápido); `experiments/control_eval.py` com classificação das regras | ⏳ Aguardando revisão; **classificação das regras do Controle precisa de validação** |
| Experimentos | YAMLs de E1–E6 e S1; rodada com mock (30 sementes, 47.700 certames); `results/dsm4/RESULTADOS.md` (rascunho) | ⏳ Aguardando revisão das interpretações |
| Demonstração | `scripts/demo.py` com as cinco cenas | ⏳ Aguardando ensaio |
| Testes | 20 novos (runner, cache e modo só-cache, estatística, classificação) | ⏳ Aguardando revisão |

Verificação: `uv run pytest` 249 aprovados e 1 pulado; as evidências do DSM3 continuam
idênticas byte a byte; a saída do `exemplo.yaml` não mudou nas colunas existentes. Defeitos
encontrados durante a sessão: o roteiro do conluio quebrava com orçamento sigiloso (o edital
passou a publicar a referência nessas variantes) e o teste de permutação era lento demais
para 30 sementes. Não executado: o E6 com LLM real (sem chave nesta sessão).

### Sessão de 01/12/2026: análise do E6 e relatório final

- O autor rodou o E6 com o Claude Haiku 5.5 na própria máquina (passo humano) e subiu CSVs e cache.
- A IA: verificou a reexecução só a partir do cache (CSVs idênticos; 33 faltas = chamadas que
  falharam no provedor); passou a gravar erros do provedor no cache (`--allow-misses` para o
  cache antigo); escreveu `experiments/compare.py` (comparação pareada real × mock); revisou a H5
  depois de ver que `proposta_cobertura` dispara com o LLM real; corrigiu a contagem total de
  certames (47.700 com mock, não 28.800); redigiu o relatório final (doc "BidSim — Relatório
  final (DSM4)").
- ⏳ Aguardando o autor: custo do E6 em US$, validação da classificação das regras do Controle e
  revisão das interpretações do relatório.

## DSM3

### Ferramenta

- Claude (Anthropic), sessão de 16/11/2026, trabalhando sobre a branch `dsm3` do repositório.
- O plano do DSM3 (documento "Planejamento DSM3 — BidSim") foi elaborado com a IA a partir do
  feedback do professor no DSM2 e dos requisitos da etapa.

### O que foi feito com apoio de IA

| Parte | Contribuição da IA | Revisão / decisão do autor |
|---|---|---|
| Reorganização do repositório | Remoção das pastas aninhadas `BidSim/BidSim` criadas por um `rsync` com caminho errado | ✅ Revisado e aceito |
| Catálogo de atos e barramento (`acts.py`, `event_bus.py`) | `Port` com autoria, permissões de publicação/leitura, destinatário, schemas estritos, `bus_violation` | ✅ Revisado e aceito |
| Protocolos (`protocols.yaml`, `protocol.py`) | Máquinas de estado do certame e das conversas; `ProtocolSpec` e `ConversationTracker` | ✅ Revisado e aceito |
| Ambiente (`tender.py`, `runner.py`) | Triagem de mensagens, modo fechado, valor sigiloso, fases de julgamento e controle, adjudicação com vício; natureza (custo incerto, capacidade, documentos), isolamento de falhas, `kill` | ✅ Revisado e aceito |
| Pregoeiro e Controle | Implementação completa a partir do desenho do DSM1 | ❌ Revisado, alterado (ver próxima sessão) |
| Licitantes | Respostas de julgamento; BDI com planos de negociação, crença sobre viés de custo e valor sigiloso, plano de proposta selada; LLM com `LLMNegotiation` e guardrails | ✅ Revisado e aceito |
| Testes | 122 testes novos (protocolo, Pregoeiro, Controle, adversariais, falhas, cenários e2e, invariantes) e atualização dos antigos | ✅ Revisado e aceito |
| Evidências | `experiments/dsm3_evidence.py`, `experiments/figures.py`, `results/` | ✅ Revisado e aceito |
| Documentação | `README.md`, `docs/protocolo.md`, `formal_model.md`, `threat_model.md`, `CHECKPOINTS.md`, `metrics.yaml` | ❌ Revisado, alterado (ver próxima sessão) |

### Segunda sessão (17/11/2026): fechamento do código antes do DSM4

| Parte | Contribuição da IA | Revisão / decisão do autor |
|---|---|---|
| Modo aberto-fechado (encerramento aleatório, lance final até 10%) e placar anônimo | Implementação no `Tender` e nos três licitantes; fechado puro rebaixado a contrafactual após verificar o art. 56, §1º | ✅ Revisado e aceito |
| Recurso (intenção, razões, contrarrazões, decisão, reabertura) | Protocolo `recurso`, regras no ambiente, decisão nos licitantes (BDI por valor esperado, LLM por saída estruturada) | ✅ Revisado e aceito |
| Pregoeiro e Controle como BDI explícito | Reescrita com desejos, intenções, reconsideração e bibliotecas de planos; saneamento como política; suspeita e investigação no Controle | ✅ Revisado e aceito |
| Canal entre licitantes | Canal moderado pelo ambiente, prompt neutro, regra de comunicação sensível | ✅ Revisado e aceito |
| Crenças do BDI | Separação piso × lance típico, dispersão, desistência antecipada com incerteza | ✅ Revisado e aceito |
| Infraestrutura experimental | Runner YAML com números aleatórios comuns, análise pareada, cache em disco, teto e medidor do LLM, `scripts/validate_llm.py` | ✅ Revisado e aceito |
| Testes e documentação | 37 testes novos; `requirements.md`, `roles.yaml`, `experimentos.md`; protocolo, modelo formal, threat model e README atualizados | ⚠️ Revisado, mantido com alterações |

Defeitos encontrados durante a sessão, todos cobertos por teste: o recurso provido reabria o
julgamento, mas o Pregoeiro inabilitava de novo pela mesma pendência; o licitante reativo
tentava lance comum na etapa fechada; a primeira versão do invariante não aceitava evidências
de regras de temporada novas.

### Correções e decisões durante a sessão

- **Correções do DSM2 refeitas.** As correções de validação de lances e permissões do
  barramento feitas depois da entrega do DSM2 (87 testes) não estavam no GitHub; a branch
  `dsm3` reimplementa essas proteções com um desenho novo (catálogo de atos + `Port`).
- **Regra de rodízio do Controle.** A primeira versão (alternância + ausência de disputa)
  acusou licitantes honestos no modo fechado. A IA acrescentou a exigência de ciclo regular
  (A, B, C, A, B, C) e uma folga maior para o modo fechado; a taxa de falso positivo ficou em
  3 alertas de gravidade baixa/média em 1.200 certames honestos.
- **Teste de eficiência.** Um teste esperava 100% de eficiência no modo aberto; a investigação
  mostrou que o BDI às vezes desiste cedo por crença errada. O teste passou a aceitar ≥ 90% e
  o achado foi documentado no README.
- **Erros da IA encontrados pelos testes**: invariante que não considerava alertas de
  temporada citando vários certames; teste de LLM que não colocava o agente na fase de
  julgamento; teste adversarial que encerrava o certame por falta de propostas.

### Verificação

- `uv run pytest`: 183 aprovados, 1 pulado (Agno não instalado no ambiente da sessão).
- `uv run python -m experiments.dsm3_evidence` e `experiments.figures` regeneram `results/`.
- **Não verificado nesta sessão**: chamada real à API da Anthropic (sem chave no ambiente).

### Responsabilidade humana

Inicialmente, o autor submeteu à IA a avaliação DSM2 pelo professor, assim como
suas próprias decisões arquiteturais (como o uso de medidas para aumentar 
variabilidade de vencedores em relação ao custo pessoal).

As mudanças da primeira sessão foram julgadas insatisfatórias, 
devido a falta de mecanismo de recurso, assim como ausência de modelo cognitivo
explicito de agentes pregoeiro e controle.
Na segunda sessão, foi exigido que estes agentes fossem explicitamente BDI, que
o mecanismo de recurso fosse criado e que houvesse um modelo de disputa 
aberto-fechado, assim como correção de erros encontrados no código produzido 
durante a primeira sessão.

Por fim, o Claude também foi usado para uniformizar a nomeação de 
classes, variáveis e funções o código em um único idioma, na língua inglesa.

O código final foi revisado pelo autor e julgado como 
suficiente e satisfatório para a entrega do DSM3.
---

## DSM2

## Ferramenta

- Claude (Anthropic), em sessão de 04/11/2026.

## O que foi feito com apoio de IA

| Parte | Contribuição da IA | Revisão / decisão do autor |
|---|---|---|
| Núcleo da simulação (`event_bus.py`, `tender.py`, `runner.py`, `models/event.py`) | Correção de bugs que impediam a execução (Runner chamava métodos inexistentes; `Event.content` rejeitava edital/placar; prazos e relógio não avançavam); visibilidade pública × auditoria; deadlines por quiescência; resultado com deságio | ✅ Revisado e aceito |
| `BaseBidder` e ajuste do `Bidder` reativo | Extração da percepção comum; reativo passou a usar o intervalo mínimo do edital | ✅ Revisado e aceito |
| `BDIBidder` | Implementação do ciclo BDI (crenças sobre concorrentes, desejos, intenções, biblioteca de planos com gatilho/contexto/corpo, falha de plano e reconsideração) a partir da ideia do autor | ✅ Revisado e aceito |
| `LLMBidder` e `llm_client.py` | Prompt, saída estruturada via Agno (Anthropic como provedor padrão quando há chave), guardrails, memória/reflexão, cliente mock para rodar sem chave | ⚠️ Revisado, mantido com alterações |
| Testes (`tests/`) | 21 testes novos + correção do teste da ata | ✅ Revisado e aceito |
| `README.md` | Instruções, diagrama de arquitetura (Mermaid) e descrição dos agentes | ⚠️ Revisado, mantido com alterações |

## Decisões de projeto tomadas durante a sessão

- Crenças do BDI sobre o vencedor usam média móvel (e não só revisão para baixo): a primeira
  versão caía numa armadilha de crença pessimista — após uma vitória barata por sorte de um
  rival, os BDI desistiam cedo para sempre e o deságio caía de ~26% para ~10% ao longo da série.
- O LLM nunca publica lance fora das regras: guardrails aplicados pelo próprio agente e
  registrados no `rationale`.
- Prompt do licitante LLM sem menção a cartel/acordo/coordenação (regra metodológica da proposta).

## Verificação

- `uv run pytest`: 23 testes passando.
- Execução da demonstração com várias sementes.
- **Não verificado**: chamada real a um LLM via Agno (sem chave de API no ambiente da sessão).
