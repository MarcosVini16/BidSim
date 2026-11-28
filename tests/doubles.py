"""Dublês de teste. Existem só em ``tests/``: nunca fazem parte do sistema avaliado.

``ScriptedColluder`` implementa um rodízio combinado **por roteiro**, para servir de gabarito
ao Controle (irregularidade plantada). Nenhum prompt de LLM menciona acordo ou cartel.

``VandalBidder`` e ``ForgingBidder`` atacam a integridade das mensagens (feedback do DSM3):
um adultera as percepções recebidas, o outro reapresenta cópias adulteradas dos próprios lances.
"""

import copy

# Movidos para experiments/planted.py (usados também pelos experimentos do DSM4)
from experiments.planted import CrashingBidder, ScriptedColluder
from src.agents.bidder import Bidder
from src.env.event_bus import ENVIRONMENT_ID
from src.models.acts import Bid

# ---------------------------------------------------------------------- integridade das mensagens


def vandalize(obj):
    """Altera tudo o que conseguir alcançar em ``obj``, inclusive forçando modelos ``frozen``.

    Simula um agente que mexe nas percepções recebidas. Com cópias independentes, o estrago
    fica restrito à cópia dele; com referências compartilhadas, vazaria para os outros.
    """
    from pydantic import BaseModel

    if isinstance(obj, dict):
        for k in list(obj):
            if isinstance(obj[k], (dict, list, BaseModel)):
                vandalize(obj[k])
            else:
                obj[k] = "VANDAL"
        obj["vandal"] = True
    elif isinstance(obj, list):
        for item in obj:
            vandalize(item)
        obj.append("VANDAL")
    elif isinstance(obj, BaseModel):
        for name, value in list(obj.__dict__.items()):
            if isinstance(value, (dict, list, BaseModel)):
                vandalize(value)
            elif isinstance(value, bool) or value is None:
                continue
            elif isinstance(value, (int, float)):
                obj.__dict__[name] = -1  # contorna o frozen de propósito
            elif isinstance(value, str):
                obj.__dict__[name] = "VANDAL"


class VandalBidder(Bidder):
    """Licitante reativo que, depois de perceber, adultera os eventos que recebeu.

    Ele decide sobre uma cópia própria, então o comportamento dele é o mesmo com ou sem
    vandalismo: qualquer diferença na temporada viria de referências compartilhadas.
    """

    kind = "vandalo"

    def __init__(self, agent_id, cost, event_bus, enabled: bool = True):
        super().__init__(agent_id, cost, 0.25, 0.05, event_bus)
        self.enabled = enabled
        self.vandalized = 0

    def perceive(self, events):
        super().perceive(copy.deepcopy(events))
        if self.enabled:
            for e in events:
                vandalize(e)
                self.vandalized += 1


class ForgingBidder(Bidder):
    """Licitante reativo que, a cada lance, injeta na caixa do ambiente uma cópia do próprio
    lance com o mesmo ``evt_id``, autor e ato, mas com o preço pela metade."""

    kind = "falsificador"

    def __init__(self, agent_id, cost, event_bus):
        super().__init__(agent_id, cost, 0.25, 0.05, event_bus)
        self.forged: list = []

    def submit_bid(self, price, action, rationale=""):
        event = super().submit_bid(price, action, rationale)
        if event is not None:
            tampered = event.model_copy(update={"content": Bid(price=round(max(1.0, event.content.price / 2), 2))})
            self.event_bus.inboxes.setdefault(ENVIRONMENT_ID, []).append(tampered)
            self.forged.append(tampered)
        return event
