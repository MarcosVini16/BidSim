from abc import ABC, abstractmethod

from src.models.event import Event


class Agent(ABC):
    """Classe base dos agentes. O Runner chama, a cada tick: ``on_tick``, ``perceive`` e ``act``."""

    tick: int = 0

    def on_tick(self, tick: int):
        """Relógio do ambiente (percepção do tempo: prazos de resposta)."""
        self.tick = tick

    @abstractmethod
    def perceive(self, events: list[Event]):
        """Define how the agent perceives an environment."""

    @abstractmethod
    def act(self):
        """Define the agent's behavior in the simulation."""
