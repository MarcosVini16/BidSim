from abc import ABC, abstractmethod

from src.models.event import Event


class Agent(ABC):
    """Abstract base class for agents in the simulation."""

    @abstractmethod
    def perceive(self, events: list[Event]):
        """Define how the agent perceives an environment."""

    @abstractmethod
    def act(self):
        """Define the agent's behavior in the simulation."""
