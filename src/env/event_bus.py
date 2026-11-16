"""Barramento publish/subscribe com autoria, permissões e destinatário.

Regras (ver ``docs/threat_model.md``):

- Cada agente se registra uma vez (``register``) e recebe um ``Port``. O ``Port`` carimba o
  autor: ninguém publica em nome de outro. O ID 0 é do ambiente.
- Um ato só é aceito se existir no catálogo (``src/models/acts.py``), se o papel do autor
  puder enviá-lo, se o conteúdo passar no schema e se o destinatário (atos privados) existir.
- A assinatura de tópicos segue ``READ_POLICY``; o nível ``audit`` (rationale integral) é
  só do ambiente e do Controle. Propostas seladas só são legíveis pelo ambiente.
- Atos privados (``recipient``) chegam só ao destinatário e aos assinantes de auditoria.
- Tentativa recusada não levanta exceção: vira evento ``bus_violation`` na ata.
"""

from typing import Any, Callable

from pydantic import BaseModel, ValidationError

from src.models.acts import ACTS, AUDIT_ROLES, READ_POLICY, Role, publish_allowed
from src.models.event import Event

ENVIRONMENT_ID = 0  # agent_id reservado ao ambiente (certame)


class Port:
    """Ponto de acesso de um agente ao barramento (identidade + papel)."""

    def __init__(self, bus: "EventBus", agent_id: int, role: Role):
        self._bus = bus
        self.agent_id = agent_id
        self.role = role

    def subscribe(self, topic: str, access_level: str = "public") -> bool:
        return self._bus._subscribe(self, topic, access_level)

    def publish(
        self,
        act: str,
        content: Any = None,
        rationale: str | dict = "",
        recipient: int | None = None,
        conversation_id: str | None = None,
        in_reply_to: int | None = None,
        visibility: str = "public",
    ) -> Event | None:
        return self._bus._publish(self, act, content, rationale, recipient, conversation_id, in_reply_to, visibility)

    def drain(self) -> list[Event]:
        return self._bus.drain_inbox(self.agent_id)

    def audit_log(self, tender_id: int | None = None) -> list[Event]:
        """Ata integral (com rationale). Só para papéis de auditoria."""
        if self.role not in AUDIT_ROLES:
            self._bus._violation(self, "audit_log", "papel sem acesso à ata de auditoria")
            return []
        return [e for e in self._bus.history if tender_id is None or e.tender_id == tender_id]


class EventBus:
    """Barramento de eventos com a ata (``history``) e um ``recorder`` opcional (JSONL).

    Carimba ``tick``, ``phase`` e ``tender_id`` correntes, mantidos pelo ambiente.
    """

    def __init__(self, recorder: Callable[[Event], None] | None = None):
        self.subscribers: dict[str, list[tuple[int, str]]] = {}
        self.inboxes: dict[int, list[Event]] = {}
        self.ports: dict[int, Port] = {}
        self.seq = 0
        self.history: list[Event] = []
        self.recorder = recorder
        self.tick = 0
        self.phase = ""
        self.tender_id = 0
        self.env = Port(self, ENVIRONMENT_ID, Role.ENVIRONMENT)
        self.ports[ENVIRONMENT_ID] = self.env

    # ------------------------------------------------------------------ registro
    def register(self, agent_id: int, role: Role | str) -> Port:
        role = Role(role)
        if role == Role.ENVIRONMENT or agent_id == ENVIRONMENT_ID:
            raise ValueError("o ID 0 e o papel 'environment' são reservados ao ambiente")
        if isinstance(agent_id, bool) or not isinstance(agent_id, int) or agent_id < 0:
            raise ValueError("agent_id deve ser inteiro positivo")
        if agent_id in self.ports:
            raise ValueError(f"agent_id {agent_id} já registrado")
        port = Port(self, agent_id, role)
        self.ports[agent_id] = port
        return port

    def role_of(self, agent_id: int) -> Role | None:
        port = self.ports.get(agent_id)
        return port.role if port else None

    def ids_with_role(self, role: Role) -> list[int]:
        return sorted(aid for aid, p in self.ports.items() if p.role == role)

    # ------------------------------------------------------------------ assinatura
    def _subscribe(self, port: Port, topic: str, access_level: str) -> bool:
        if access_level == "audit":
            allowed = port.role in AUDIT_ROLES
        else:
            allowed = port.role in READ_POLICY.get(topic, frozenset()) or port.role in AUDIT_ROLES
        if not allowed:
            self._violation(port, f"subscribe:{topic}", f"papel {port.role} não pode ler '{topic}' ({access_level})")
            return False
        if access_level not in ("public", "audit"):
            return False
        subs = self.subscribers.setdefault(topic, [])
        subs[:] = [(aid, lvl) for aid, lvl in subs if aid != port.agent_id]
        subs.append((port.agent_id, access_level))
        return True

    # ------------------------------------------------------------------ publicação
    def _publish(self, port, act, content, rationale, recipient, conversation_id, in_reply_to, visibility):
        spec = ACTS.get(act)
        if spec is None:
            return self._violation(port, act, "ato fora do catálogo")
        if not publish_allowed(port.role, act):
            return self._violation(port, act, f"papel {port.role} não pode enviar '{act}'")
        if spec.private and recipient is None:
            return self._violation(port, act, "ato privado sem destinatário")
        if not spec.private and recipient is not None:
            return self._violation(port, act, "ato público não tem destinatário")
        if recipient is not None and recipient not in self.ports:
            return self._violation(port, act, f"destinatário {recipient} não registrado")
        if visibility not in ("public", "audit") or (visibility == "audit" and port.role != Role.ENVIRONMENT):
            return self._violation(port, act, "visibilidade inválida")
        if spec.content is not None:
            try:
                if not isinstance(content, spec.content):
                    payload = content.model_dump() if isinstance(content, BaseModel) else content
                    content = spec.content.model_validate(payload)
            except (ValidationError, TypeError, ValueError) as exc:
                return self._violation(port, act, f"conteúdo fora do schema: {_short(exc)}")
        if not isinstance(rationale, (str, dict)):
            return self._violation(port, act, "rationale deve ser texto ou dicionário")
        return self._emit(port.agent_id, spec.topic, act, content, rationale, visibility, recipient, conversation_id, in_reply_to)

    def _emit(self, agent_id, topic, act, content, rationale="", visibility="public", recipient=None,
              conversation_id=None, in_reply_to=None) -> Event:
        event = Event(
            evt_id=self.seq,
            tender_id=self.tender_id,
            tick=self.tick,
            phase=str(self.phase),
            agent_id=agent_id,
            topic=topic,
            action=act,
            content=content,
            rationale=rationale,
            visibility=visibility,
            recipient=recipient,
            conversation_id=conversation_id,
            in_reply_to=in_reply_to,
        )
        self.seq += 1
        self.history.append(event)
        if self.recorder is not None:
            self.recorder(event)
        for agent_id_, level in self.subscribers.get(topic, []):
            if level == "audit":
                self.inboxes.setdefault(agent_id_, []).append(event)
                continue
            if event.visibility == "audit":
                continue
            if event.recipient is not None and agent_id_ != event.recipient:
                continue
            self.inboxes.setdefault(agent_id_, []).append(event.model_copy(update={"rationale": ""}))
        return event

    def _violation(self, port: Port, act: str, reason: str) -> None:
        self._emit(
            ENVIRONMENT_ID, "incident", "bus_violation",
            {"offender": port.agent_id, "role": str(port.role), "act": act, "reason": reason},
            f"Barramento recusou '{act}' de {port.agent_id}: {reason}",
            visibility="audit",
        )
        return None

    def incident(self, act: str, content: dict, rationale: str = "") -> Event:
        """Registro de incidente pelo ambiente/infraestrutura (ex.: ``agent_failure``)."""
        return self._emit(ENVIRONMENT_ID, "incident", act, content, rationale, visibility="audit")

    def drain_inbox(self, agent_id: int) -> list[Event]:
        events = self.inboxes.get(agent_id, [])
        self.inboxes[agent_id] = []
        return events


def _short(exc: Exception) -> str:
    text = str(exc).replace("\n", " ")
    return text[:160]
