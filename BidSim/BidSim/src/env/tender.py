from src.env.event_bus import EventBus
from src.models.event import Event
from src.models.tender_notice import TenderNotice
from src.phase import Phase, get_next_phase, TRANSITIONS


class Tender:
    def __init__(self, id: int, event_bus: EventBus):
        self.id = id
        self.event_bus = event_bus
        self.tick = 0 # Current tick of the tender
        self.current_phase = Phase.PUBLICATION # Current phase of the tender
        self.tender_notice = None # The tender notice
        self.leaderboard = {} # Dictionary to hold the leaderboard of bids (agent_id: bid_value)

    def update_leaderboard(self, agent_id: int, bid_value: float):
        self.leaderboard[agent_id] = bid_value

    def validate_bid(self, bid: float, agent_id: int) -> bool:
        """Validate a bid based on the current phase and the agent's previous bids."""
        if self.current_phase not in [Phase.PROPOSAL, Phase.DISPUTE]:
            return False  # Bids can only be made during the proposal or dispute phases
        if self.current_phase == Phase.PROPOSAL and agent_id in self.leaderboard:
            return False  # During the proposal phase, an agent can only submit one bid
        if bid <= 0:
            return False  # Bids must be positive values
        if agent_id in self.leaderboard:
            current_bid = self.leaderboard[agent_id]
            if bid >= current_bid:
                return False  # New bid must be lower than the current bid
            if current_bid - bid < self.tender_notice.minimum_decrement:
                return False  # New bid must be lower than the current bid by at least the minimum decrement
        return True  # Bid is valid

    def initiate_tender(self):
        """Initialize the tender process, setting up necessary parameters and notifying agents."""
        # Logic to initialize the tender, such as setting deadlines, notifying agents, etc.
        self.current_phase = Phase.PUBLICATION
        # Publish the tender notice to all agents
        self.tender_notice = TenderNotice(self.id, title="Sample Tender", description="This is a sample tender for demonstration purposes.", benchmark_price=1000.0, minimum_decrement=10.0)
        self.event_bus.build_and_publish(0, "tender_notice", "tender_notice", self.tender_notice, "Tender notice published.")
        self.current_phase = Phase.PROPOSAL  # Move to the proposal phase after publication

    def update(self, events):
        """Update the tender state based on events and manage phase transitions."""
        old_leaderboard = {agent_id: bid for agent_id, bid in self.leaderboard.items()}  # Copy of the old leaderboard
        for event in events:
            match event.topic:
                case "proposal":
                    if self.validate_bid(event.content, event.agent_id):
                        self.update_leaderboard(event.agent_id, event.content)
                    else:
                        self.event_bus.build_and_publish(event.agent_id, "proposal", "bid_rejected", event.content, "Bid rejected.")
                case "phase_change":
                    self.current_phase = event.content
                case _:
                    pass  # Handle other event types as needed

        if self.leaderboard != old_leaderboard:
            self.event_bus.build_and_publish(0, "leaderboard_update", "leaderboard", self.leaderboard, "Leaderboard updated.")

        if self.current_phase != Phase.CLOSED:
            # Check if the current phase has a deadline and if it has expired
            if self.current_phase in [Phase.PROPOSAL, Phase.DISPUTE]:
                # For demonstration, we assume the deadline has expired after a certain number of ticks
                if self.tick >= 5:  # Example condition for deadline expiration
                    next_phase = get_next_phase(self.current_phase, "deadline_expired")
                    if next_phase != Phase.NULL:
                        self.current_phase = next_phase
                        self.event_bus.build_and_publish(0, "phase_change", "phase_change", self.current_phase, f"Phase changed to {self.current_phase}.")
    