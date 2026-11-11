import jsonlines

from src.models.event import Event


class TenderRecord:
    """Record of events related to a specific tender, stored in a JSON Lines file."""
    def __init__(self, file_path, tender_id):
        self.file_path = file_path
        self.current_tender_id = tender_id
        # self.current_tender_events = [] # List to hold events for the current tender (quick access without reading the file each time)

    def record_event(self, event: Event) -> None:
        """Record an event to the tender record file.

        Args:
            event (Event): The event to be recorded.
        """
        with jsonlines.open(self.file_path, mode='a') as writer:
            writer.write(event.model_dump())

    def get_events(self, tender_id=None) -> list[Event]:
        """Retrieve all events related to the current tender.

        Returns:
            list[Event]: A list of events associated with the current tender.
        """
        if tender_id is None:
            tender_id = self.current_tender_id
        events = []
        with jsonlines.open(self.file_path) as reader:
            for obj in reader:
                if obj['evt_id'] == tender_id:
                    events.append(Event.model_validate(obj))
        return events

    def get_event_by_id(self, event_id) -> Event | None:
        """Retrieve a specific event by its ID.

        Args:
            event_id (int): The ID of the event to retrieve.

        Returns:
            Event | None: The event with the specified ID, or None if not found.
        """
        with jsonlines.open(self.file_path) as reader:
            for obj in reader:
                if obj['evt_id'] == event_id:
                    return Event.model_validate(obj)
        return None

    def new_tender(self, tender_id) -> None:
        """Start recording events for a new tender.

        Args:
            tender_id (int): The ID of the new tender.
        """
        self.current_tender_id = tender_id
        # self.current_tender_events = [] # Clear the list of events for the previous tender