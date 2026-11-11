class SimulationClock:
    """A simple simulation clock, advancing time in discrete ticks."""
    def __init__(self):
        self._tick = 0

    def advance(self):
        """Advance the clock by one tick."""
        self._tick += 1