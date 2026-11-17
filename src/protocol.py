"""Contrato executável dos protocolos descritos em ``protocols.yaml``.

``ProtocolSpec`` responde ``next_state(estado, evento)`` ou levanta ``InvalidTransition``.
``ConversationTracker`` acompanha as conversas abertas (negociação, diligência,
habilitação) e é usado por quem precisa rejeitar atos fora de ordem: o ambiente (para
registrar ``act_rejected``) e o Pregoeiro (para ignorá-los).
"""

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

PROTOCOLS_PATH = Path(__file__).resolve().parent.parent / "protocols.yaml"


class InvalidTransition(Exception):
    def __init__(self, protocol: str, state: str, event: str):
        super().__init__(f"{protocol}: '{event}' não é válido no estado '{state}'")
        self.protocol, self.state, self.event = protocol, state, event


@dataclass(frozen=True)
class ProtocolSpec:
    name: str
    initial: str
    terminal: frozenset[str]
    transitions: dict[tuple[str, str], str]
    timeouts: dict[str, str]
    description: str = ""

    @property
    def states(self) -> set[str]:
        s = {self.initial, *self.terminal}
        for (src, _), dst in self.transitions.items():
            s |= {src, dst}
        return s

    def next_state(self, state: str, event: str) -> str:
        try:
            return self.transitions[(state, event)]
        except KeyError:
            raise InvalidTransition(self.name, state, event) from None

    def allows(self, state: str, event: str) -> bool:
        return (state, event) in self.transitions

    def run(self, events: list[str], state: str | None = None) -> str:
        state = state or self.initial
        for ev in events:
            state = self.next_state(state, ev)
        return state

    def is_terminal(self, state: str) -> bool:
        return state in self.terminal


@lru_cache(maxsize=None)
def load_protocols(path: str | None = None) -> dict[str, ProtocolSpec]:
    data = yaml.safe_load(Path(path or PROTOCOLS_PATH).read_text(encoding="utf-8"))
    specs = {}
    for name, d in data.items():
        trans = {}
        for src, ev, dst in d["transitions"]:
            if (src, ev) in trans:
                raise ValueError(f"{name}: transição duplicada ({src}, {ev})")
            trans[(src, ev)] = dst
        specs[name] = ProtocolSpec(
            name=name,
            initial=d["initial"],
            terminal=frozenset(d["terminal"]),
            transitions=trans,
            timeouts=dict(d.get("timeouts") or {}),
            description=d.get("description", ""),
        )
    return specs


def protocol(name: str) -> ProtocolSpec:
    return load_protocols()[name]


# Ato que abre cada conversa → protocolo
OPENING_ACTS = {
    "negotiation_request": "negociacao",
    "diligence_request": "diligencia",
    "habilitation_call": "habilitacao",
    "appeal_intent": "recurso",
}


@dataclass
class Conversation:
    conversation_id: str
    protocol: str
    bidder: int
    state: str
    opened_tick: int
    last_tick: int
    acts: list[str] = field(default_factory=list)


class ConversationTracker:
    """Estado das conversas de julgamento de um certame."""

    def __init__(self):
        self.conversations: dict[str, Conversation] = {}

    def get(self, conversation_id: str | None) -> Conversation | None:
        return self.conversations.get(conversation_id) if conversation_id else None

    def step(self, conversation_id: str | None, act: str, bidder: int, tick: int) -> Conversation:
        """Aplica ``act`` à conversa; abre uma nova se ``act`` for ato de abertura.

        Levanta ``InvalidTransition`` (ou ``ValueError``) se o ato não cabe no estado.
        """
        if not conversation_id:
            raise ValueError("ato de julgamento sem conversation_id")
        conv = self.conversations.get(conversation_id)
        if conv is None:
            proto_name = OPENING_ACTS.get(act)
            if proto_name is None:
                raise InvalidTransition("?", "inexistente", act)
            spec = protocol(proto_name)
            conv = Conversation(conversation_id, proto_name, bidder, spec.initial, tick, tick)
            self.conversations[conversation_id] = conv
        elif conv.bidder != bidder:
            raise ValueError(f"conversa {conversation_id} pertence ao licitante {conv.bidder}")
        spec = protocol(conv.protocol)
        conv.state = spec.next_state(conv.state, act)
        conv.acts.append(act)
        conv.last_tick = tick
        return conv

    def check(self, conversation_id: str | None, act: str, bidder: int) -> bool:
        """Verifica sem alterar o estado."""
        conv = self.get(conversation_id)
        if conv is None:
            return act in OPENING_ACTS and bool(conversation_id)
        return conv.bidder == bidder and protocol(conv.protocol).allows(conv.state, act)
