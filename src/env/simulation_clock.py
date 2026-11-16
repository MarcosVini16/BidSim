class SimulationClock:
    """A simple simulation clock, advancing time in discrete ticks."""
    def __init__(self):
        self._tick = 0

    @property
    def tick(self) -> int:
        return self._tick

    def advance(self):
        """Advance the clock by one tick."""
        self._tick += 1

    def reset(self):
        self._tick = 0
