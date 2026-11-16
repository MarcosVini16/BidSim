# Uso de IA — DSM2

> Rascunho. Revise, complete com o seu próprio uso e ajuste ao formato pedido pelo professor.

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
