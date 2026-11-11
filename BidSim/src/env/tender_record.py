import os

import jsonlines

from src.models.event import Event


class TenderRecord:
    """Record of events related to a specific tender, stored in a JSON Lines file (a ata)."""
    def __init__(self, file_path, tender_id):
        self.file_path = file_path
        self.current_tender_id = tender_id
        directory = os.path.dirname(file_path)
        if directory:
            os.makedirs(directory, exist_ok=True)

    def record_event(self, event: Event) -> None:
        """Record an event to the tender record file."""
        with jsonlines.open(self.file_path, mode='a') as writer:
            writer.write(event.model_dump(mode="json"))

    def get_events(self, tender_id=None) -> list[Event]:
        """Retrieve all events related to a tender (default: the current one)."""
        if tender_id is None:
            tender_id = self.current_tender_id
        events = []
        with jsonlines.open(self.file_path) as reader:
            for obj in reader:
                if obj.get('tender_id') == tender_id:
                    events.append(Event.model_validate(obj))
        return events

    def get_event_by_id(self, event_id) -> Event | None:
        """Retrieve a specific event by its ID."""
        with jsonlines.open(self.file_path) as reader:
            for obj in reader:
                if obj['evt_id'] == event_id:
                    return Event.model_validate(obj)
        return None

    def new_tender(self, tender_id) -> None:
        """Start recording events for a new tender."""
        self.current_tender_id = tender_id
