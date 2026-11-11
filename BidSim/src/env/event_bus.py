from typing import Any, Callable

from src.models.event import Event

ENVIRONMENT_ID = 0  # agent_id reservado ao ambiente (certame)


class EventBus:
    """A simple bus for Events, using a publish-subscribe pattern. Allows agents
    to communicate with each other and the environment by sending and receiving events.

    Além das caixas de entrada, o barramento mantém a ata (``history``) em memória e,
    opcionalmente, repassa cada evento a um ``recorder`` (ex.: ``TenderRecord.record_event``).
    O barramento também carimba ``tick``, ``phase`` e ``tender_id`` correntes, que são
    atualizados pelo ambiente.
    """

    def __init__(self, recorder: Callable[[Event], None] | None = None):
        self.subscribers: dict[str, list[tuple[int, str]]] = {}
        self.inboxes: dict[int, list[Event]] = {}  # agent_id -> eventos pendentes
        self.seq = 0
        self.history: list[Event] = []  # ata completa (nível auditoria)
        self.recorder = recorder
        # Contexto carimbado nos eventos (mantido pelo ambiente)
        self.tick = 0
        self.phase = ""
        self.tender_id = 0

    def subscribe(self, topic: str, agent_id: int, access_level: str = "public"):
        """Subscribe an agent to a specific event topic.

        Args:
            topic (str): The type of event to subscribe to.
            agent_id (int): The ID of the agent subscribing to the event.
            access_level (str): "public" (rationale ocultado) ou "audit" (evento integral).
        """
        subs = self.subscribers.setdefault(topic, [])
        if all(aid != agent_id for aid, _ in subs):
            subs.append((agent_id, access_level))

    def publish(self, event: Event):
        """Publish an event to all subscribers of the event's topic."""
        self.history.append(event)
        if self.recorder is not None:
            self.recorder(event)
        for agent_id, level in self.subscribers.get(event.topic, []):
            if level != "audit":
                if event.visibility == "audit":
                    continue
                delivered = event.model_copy(update={"rationale": ""})
            else:
                delivered = event
            self.inboxes.setdefault(agent_id, []).append(delivered)

    def build_and_publish(
        self,
        agent_id: int,
        topic: str,
        action: str,
        content: Any = None,
        rationale: str | dict = "",
        visibility: str = "public",
        in_reply_to: int | None = None,
    ) -> Event:
        event = Event(
            evt_id=self.seq,
            tender_id=self.tender_id,
            tick=self.tick,
            phase=str(self.phase),
            agent_id=agent_id,
            topic=topic,
            action=action,
            content=content,
            rationale=rationale,
            visibility=visibility,
            in_reply_to=in_reply_to,
        )
        self.seq += 1
        self.publish(event)
        return event

    def drain_inbox(self, agent_id: int) -> list[Event]:
        """Retrieve and clear the inbox for a specific agent."""
        events = self.inboxes.get(agent_id, [])
        self.inboxes[agent_id] = []
        return events
