"""Catálogo de atos comunicativos do BidSim.

Cada ato (campo ``action`` do ``Event``) tem: tópico, papéis que podem enviá-lo, se é
privado (exige destinatário), o schema do ``content`` e a finalidade. O barramento recusa
qualquer ato fora deste catálogo, enviado por papel não autorizado ou com conteúdo fora do
schema. ``docs/protocolo.md`` é gerado a partir deste arquivo (``python -m src.models.acts``).
"""

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Role(StrEnum):
    ENVIRONMENT = "environment"
    BIDDER = "bidder"
    AUCTIONEER = "auctioneer"
    AUDITOR = "auditor"


# ---------------------------------------------------------------------- schemas de conteúdo


class _Strict(BaseModel):
    # frozen: o conteúdo de um ato publicado não pode ser alterado por quem o recebe
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


def _finite_positive(v: float) -> float:
    if v is None or isinstance(v, bool) or not math.isfinite(v) or v <= 0:
        raise ValueError("valor deve ser número finito e positivo")
    return v


def _fp(cls, v):
    return _finite_positive(v)


class Bid(_Strict):
    """Lance ou proposta. Recusa NaN, infinito, zero, negativo e texto."""

    price: float

    _v = field_validator("price")(_fp)


class NegotiationRequest(_Strict):
    target_price: float
    current_price: float
    round: int = Field(ge=1)

    _v = field_validator("target_price", "current_price")(_fp)


class Offer(_Strict):
    price: float
    justification: str = ""

    _v = field_validator("price")(_fp)


class Refusal(_Strict):
    justification: str = ""


class NegotiationClose(_Strict):
    outcome: Literal["acordo", "sem_acordo"]
    price: float

    _v = field_validator("price")(_fp)


class DiligenceRequest(_Strict):
    price: float
    threshold_price: float

    _v = field_validator("price", "threshold_price")(_fp)


class DiligenceResponse(_Strict):
    declared_cost: float
    justification: str = ""

    _v = field_validator("declared_cost")(_fp)


class HabilitationCall(_Strict):
    price: float

    _v = field_validator("price")(_fp)


class HabilitationDocs(_Strict):
    complete: bool
    documents: list[str] = Field(default_factory=list)
    pending_items: list[str] = Field(default_factory=list)
    curable: bool = False  # pendência formal, corrigível por diligência (art. 64)


class Decision(_Strict):
    """Decisão pública do Pregoeiro sobre um licitante."""

    bidder: int
    price: float | None = None
    reason: str


class FailedDeclaration(_Strict):
    reason: str


class Alert(_Strict):
    tender_id: int | None = None
    alert_type: str
    severity: Literal["baixa", "media", "alta"]
    rule: str
    description: str
    evidence: list[int] = Field(min_length=1)
    recommendation: Literal["registrar", "apurar", "anular"] = "registrar"


APPEAL_GROUNDS = ("documentacao_sanavel", "desclassificacao_indevida", "inexequibilidade_vencedor")
AppealGround = Literal["documentacao_sanavel", "desclassificacao_indevida", "inexequibilidade_vencedor"]


class AppealIntent(_Strict):
    ground: AppealGround


class AppealReasons(_Strict):
    ground: AppealGround
    reasons: str = Field(max_length=600)


class CounterReasons(_Strict):
    reasons: str = Field(max_length=600)


class AppealDecision(_Strict):
    appellant: int
    ground: AppealGround
    effect: Literal["reintegrar_recorrente", "desclassificar_vencedor", "nenhum"]
    reason: str


class ForumMessage(_Strict):
    text: str = Field(min_length=1, max_length=280)


class AuditComplete(_Strict):
    tender_id: int
    n_alerts: int


# ---------------------------------------------------------------------- catálogo


@dataclass(frozen=True)
class ActSpec:
    name: str
    topic: str
    senders: frozenset[Role]
    content: type[BaseModel] | None
    purpose: str
    private: bool = False  # exige destinatário (recipient)


E, B, P, C = Role.ENVIRONMENT, Role.BIDDER, Role.AUCTIONEER, Role.AUDITOR


def _spec(name, topic, senders, content, purpose, private=False) -> ActSpec:
    return ActSpec(name, topic, frozenset(senders), content, purpose, private)


ACTS: dict[str, ActSpec] = {s.name: s for s in [
    # ambiente
    _spec("tender_notice", "tender_notice", [E], None, "Publica o edital: objeto, modo de disputa, intervalo mínimo e, se não for sigiloso, o valor de referência."),
    _spec("phase_change", "phase_change", [E], None, "Anuncia a nova fase do certame (só o ambiente muda fase)."),
    _spec("leaderboard", "leaderboard_update", [E], None, "Publica o placar (menor lance de cada licitante) durante a disputa aberta."),
    _spec("bid_rejected", "bid_rejected", [E], None, "Informa ao licitante, em privado, que o lance dele foi recusado e por quê.", private=True),
    _spec("act_rejected", "act_rejected", [E], None, "Informa ao remetente, em privado, que um ato de julgamento foi recusado (fora do protocolo).", private=True),
    _spec("ranking", "ranking", [E], None, "Entrega ao Pregoeiro, em privado, a classificação, o valor de referência e o limiar de exequibilidade."),
    _spec("tender_result", "tender_result", [E], None, "Publica o resultado final: vencedor, preço, deságio, desclassificações, recursos e atos não praticados."),
    _spec("winner_declared", "declaration", [E], None, "Declara o resultado provisório (vencedor ou fracasso) e abre o prazo de intenção de recurso."),
    _spec("final_round", "phase_change", [E], None, "Aberto-fechado: anuncia quem pode dar o lance final fechado (até 10% do melhor; ao menos 3)."),
    _spec("forum_post", "forum_board", [E], None, "Repassa a todos uma mensagem aceita no canal entre licitantes, com autor (ou pseudônimo) e referência."),
    _spec("pseudonym", "credential", [E], None, "Placar anônimo: informa ao licitante, em privado, o pseudônimo dele neste certame.", private=True),
    _spec("execution", "execution", [E], None, "Revela ao vencedor, em privado, o custo real de execução do contrato (custo incerto).", private=True),
    _spec("bus_violation", "incident", [E], None, "Registra na ata (só auditoria) uma tentativa de publicação recusada pelo barramento."),
    _spec("agent_failure", "incident", [E], None, "Registra na ata (só auditoria) que um agente falhou e ficou inativo no certame."),
    # licitante
    _spec("initial_proposal", "proposal", [B], Bid, "Proposta selada (fase de propostas). Só o ambiente lê."),
    _spec("lower_bid", "proposal", [B], Bid, "Novo lance na disputa aberta. Só o ambiente lê; o placar resultante é público."),
    _spec("final_bid", "proposal", [B], Bid, "Lance final fechado (aberto-fechado), só para os habilitados à etapa; não pode subir o próprio lance."),
    _spec("abstain", "bidder_status", [B], None, "Declara que não participará do certame."),
    _spec("forum_message", "forum", [B], ForumMessage, "Mensagem livre ao canal entre licitantes. Vai só ao ambiente, que a repassa se o edital abrir o canal e o limite permitir."),
    _spec("appeal_intent", "appeal", [B], AppealIntent, "Manifesta intenção de recorrer do resultado declarado, com o fundamento."),
    _spec("appeal_reasons", "appeal", [B], AppealReasons, "Apresenta as razões do recurso."),
    _spec("counter_reasons", "appeal", [B], CounterReasons, "Contrarrazões do vencedor declarado."),
    _spec("withdraw", "bidder_status", [B], None, "Declara que deixa de cobrir lances neste certame."),
    _spec("counter_offer", "judgement", [B], Offer, "Responde à negociação com um preço menor que o atual, mas maior que o alvo.", private=True),
    _spec("accept_offer", "judgement", [B], Offer, "Aceita o preço-alvo proposto pelo Pregoeiro.", private=True),
    _spec("refuse_offer", "judgement", [B], Refusal, "Recusa reduzir o preço.", private=True),
    _spec("diligence_response", "judgement", [B], DiligenceResponse, "Declara a composição de custo que sustenta a exequibilidade da proposta.", private=True),
    _spec("habilitation_docs", "judgement", [B], HabilitationDocs, "Entrega a documentação de habilitação.", private=True),
    # pregoeiro
    _spec("negotiation_request", "judgement", [P], NegotiationRequest, "Pede ao 1º colocado redução até um preço-alvo (art. 61).", private=True),
    _spec("close_negotiation", "judgement", [P], NegotiationClose, "Encerra a negociação, com ou sem acordo.", private=True),
    _spec("diligence_request", "judgement", [P], DiligenceRequest, "Pede justificativa de exequibilidade de um preço abaixo do limiar.", private=True),
    _spec("habilitation_call", "judgement", [P], HabilitationCall, "Convoca o licitante a apresentar a documentação de habilitação.", private=True),
    _spec("accept_proposal", "judgement_decision", [P], Decision, "Declara a proposta aceitável (preço e exequibilidade)."),
    _spec("disqualify", "judgement_decision", [P], Decision, "Desclassifica a proposta, com motivo; o próximo colocado é chamado."),
    _spec("habilitate", "judgement_decision", [P], Decision, "Declara o licitante habilitado; o ambiente adjudica a ele."),
    _spec("inhabilitate", "judgement_decision", [P], Decision, "Declara o licitante inabilitado; o próximo colocado é chamado."),
    _spec("declare_failed", "judgement_decision", [P], FailedDeclaration, "Declara o certame fracassado: nenhuma proposta aceitável e habilitada."),
    _spec("appeal_granted", "appeal", [P], AppealDecision, "Dá provimento ao recurso: reintegra o recorrente ou desclassifica o vencedor; o julgamento é reaberto."),
    _spec("appeal_denied", "appeal", [P], AppealDecision, "Nega provimento ao recurso, com motivo."),
    # controle
    _spec("alert", "control", [C], Alert, "Sinaliza uma irregularidade com gravidade, regra e IDs de evento como evidência."),
    _spec("audit_complete", "control", [C], AuditComplete, "Informa que a auditoria do certame terminou."),
]}

# Quem pode assinar cada tópico (nível público). Nível "audit" só para ambiente e Controle.
READ_POLICY: dict[str, frozenset[Role]] = {
    "tender_notice": frozenset({B, P, C}),
    "phase_change": frozenset({B, P, C}),
    "leaderboard_update": frozenset({B, P, C}),
    "bid_rejected": frozenset({B}),
    "act_rejected": frozenset({B, P}),
    "ranking": frozenset({P}),
    "tender_result": frozenset({B, P, C}),
    "execution": frozenset({B}),
    "incident": frozenset(),
    "proposal": frozenset(),  # propostas seladas: só o ambiente (nível auditoria)
    "bidder_status": frozenset({B, P, C}),
    "judgement": frozenset({B, P}),  # atos privados: entregues só ao destinatário
    "judgement_decision": frozenset({B, P, C}),
    "control": frozenset({B, P, C}),
    "declaration": frozenset({B, P, C}),
    "credential": frozenset({B}),
    "appeal": frozenset({B, P, C}),
    "forum": frozenset(),  # mensagens chegam só ao ambiente, que modera e repassa
    "forum_board": frozenset({B, P, C}),
}
AUDIT_ROLES = frozenset({E, C})


def publish_allowed(role: Role, act: str) -> bool:
    spec = ACTS.get(act)
    return spec is not None and role in spec.senders


def catalog_markdown() -> str:
    """Tabela do catálogo para ``docs/protocolo.md``."""
    lines = ["| Ato | Tópico | Quem envia | Privado | Conteúdo | Finalidade |", "| --- | --- | --- | --- | --- | --- |"]
    for s in ACTS.values():
        fields = ", ".join(s.content.model_fields) if s.content else "—"
        lines.append(f"| `{s.name}` | `{s.topic}` | {', '.join(sorted(s.senders))} | {'sim' if s.private else 'não'} | {fields} | {s.purpose} |")
    return "\n".join(lines)


if __name__ == "__main__":
    print(catalog_markdown())
