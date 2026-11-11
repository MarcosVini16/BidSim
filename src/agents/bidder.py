from src.agents.agent import Agent
from src.models.event import Event
from src.env.event_bus import EventBus
from src.phase import Phase

class Bidder(Agent):
    def __init__(self, agent_id: int, cost: float, ideal_margin: float, minimum_margin: float, event_bus: EventBus):
        self.agent_id = agent_id
        self.cost = cost
        self.ideal_margin = ideal_margin
        self.minimum_margin = minimum_margin
        self.current_bid = None  # Current bid value
        self.beliefs = {}  # Beliefs about the environment, other agents, and the tender
        self.goals = []  # List of goals for the agent
        self.event_bus = event_bus

    def perceive(self, events: list[Event]):
        """Update the agent's beliefs based on perceived events."""
        for event in events:
            match event.topic:
                case "tender_notice":
                    self.beliefs["tender_notice"] = event.content
                    self.beliefs["benchmark_price"] = event.content.benchmark_price
                case "phase_change":
                    self.beliefs["current_phase"] = event.content
                    if event.content == Phase.PROPOSAL:
                        self.goals.append("submit_initial_proposal")
                case "leaderboard_update":
                    self.beliefs["leaderboard"] = event.content
                    min_bidder_id = min(self.beliefs["leaderboard"], key=self.beliefs["leaderboard"].get)
                    if min_bidder_id != self.agent_id:
                        if self.beliefs["current_phase"] == Phase.DISPUTE and self.beliefs["leaderboard"][min_bidder_id] > self.minimum_price():
                            self.goals.append("lower_bid")
                        else: 
                            pass # Maybe change this to give up on the auction

    def act(self):
        """Decide on actions based on current beliefs and goals."""
        goals = [goal for goal in self.goals]  # Create a copy of the goals list to iterate over
        for goal in goals:
            match goal:
                case "submit_initial_proposal":
                    benchmark_price = self.beliefs.get("benchmark_price", float('inf'))
                    self.make_initial_proposal(benchmark_price)
                    self.goals.remove(goal)
                case "lower_bid":
                    decrement = 10  # Example decrement value; this could be dynamic based on strategy
                    new_bid = self.lower_bid(decrement)
                    self.event_bus.build_and_publish(self.agent_id, "proposal", "lower_bid", new_bid, f"Lowered bid by {decrement}.")
                    self.goals.remove(goal)

    def minimum_price(self) -> float:
        """Calculate the minimum price the agent can bid based on its cost and minimum margin."""
        return self.cost * (1 + self.minimum_margin)
    
    def make_initial_proposal(self, benchmark_price):
        """Make an initial proposal based on the benchmark price and the agent's cost and margins."""
        initial_bid = self.cost * (1 + self.ideal_margin)
        initial_bid = min(initial_bid, benchmark_price)  # Cap the bid at the benchmark price
        self.current_bid = initial_bid
        self.event_bus.build_and_publish(self.agent_id, "proposal", "initial_proposal", initial_bid, "Calculated as cost * (1 + ideal_margin).")

        
    def lower_bid(self, decrement):
        """Lower the current bid by a specified decrement, ensuring it doesn't go below the minimum margin."""
        if self.current_bid is not None:
            new_bid = self.current_bid - decrement
            min_allowed_bid = self.cost * (1 + self.minimum_margin)
            new_bid = max(new_bid, min_allowed_bid)
            self.current_bid = new_bid
        return self.current_bid