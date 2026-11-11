from src.agents.agent import Agent
from src.env.event_bus import EventBus
from src.env.tender import Tender
from src.env.tender_record import TenderRecord
from src.phase import Phase


class Runner:
    def __init__(self):
        tender_id = 1
        self.tender = Tender(tender_id)
        self.event_bus = EventBus()
        self.agents = []  # List of agents participating in the tender

    def register_agent(self, agent: Agent):
        """Register an agent to participate in the tender."""
        self.agents.append(agent)

    def run(self):
        """Run the tender process."""
        # Initialize the tender and notify agents
        self.tender.initiate_tender()    
        # Simulate the phases of the tender
        while self.tender.current_phase != Phase.CLOSED:

            # Each agent perceives the events and acts accordingly
            for agent in self.agents:
                events = self.event_bus.get_events_for_agent(agent.agent_id)
                agent.perceive(events)
                agent.act()
            
            # Update the leaderboard after each phase
            # leaderboard = {agent.agent_id: agent.current_bid for agent in self.agents if agent.current_bid is not None}
            # self.event_bus.build_and_publish(0, "leaderboard_update", "leaderboard", leaderboard, "Leaderboard updated.")