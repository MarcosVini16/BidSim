from src.models.event import Event


class EventBus:
    """A simple bus for Events, using a publish-subscribe pattern. Allows agents
    to communicate with each other and the environment by sending and receiving events."""
    def __init__(self):
        self.subscribers = {}
        self.inboxes = {}  # Dictionary to hold inboxes for each agent (agent_id: list of events)
        self.seq = 0

    def subscribe(self, topic: str, agent_id: int, access_level: str = "public"):
        """Subscribe a callback function to a specific event type.

        Args:
            topic (str): The type of event to subscribe to.
            agent_id (int): The ID of the agent subscribing to the event.
            access_level (str): The access level for the subscription, either "public" or "audit".
        """
        if topic not in self.subscribers:
            self.subscribers[topic] = []
        self.subscribers[topic].append(agent_id)

    def publish(self, event: Event):
        """Publish an event to all subscribers of the event's topic.

        Args:
            event (Event): The event to publish.
        """
        if event.topic in self.subscribers:
            for agent_id in self.subscribers[event.topic]:
                if agent_id not in self.inboxes:
                    self.inboxes[agent_id] = []
                self.inboxes[agent_id].append(event)
        self.seq += 1

    def build_and_publish(self, agent_id: int, topic: str, action: str, content: None, rationale: str):
        event = {
            "evt_id": self.seq,
            "tick": 1,
            "phase": "",
            "agent_id": agent_id,
            "topic": topic,
            "action": action,
            "content": content,
            "rationale": rationale,
            "visibility": "public"
        }
        event = Event.model_validate(event)
        self.publish(event)

    def drain_inbox(self, agent_id: int) -> list[Event]:
        """Retrieve and clear the inbox for a specific agent.

        Args:
            agent_id (int): The ID of the agent whose inbox to drain.
        Returns:
            list[Event]: The list of events in the agent's inbox.
        """
        if agent_id in self.inboxes:
            events = self.inboxes[agent_id]
            self.inboxes[agent_id] = []
            return events
        return []