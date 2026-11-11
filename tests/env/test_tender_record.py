from src.env.tender_record import TenderRecord
from src.models.event import Event


def test_tender_record():
    # Create a TenderRecord instance
    tender_record = TenderRecord("logs/test_tender_record.jsonl", tender_id=1)

    # Create a sample event
    event = {
        "evt_id": 1,
        "tick": 1,
        "phase": "publication",
        "agent_id": 1,
        "topic": "tender_created",
        "action": "create",
        "content": None,
        "rationale": "Initial tender creation",
        "visibility": "public"
    }
    event = Event(**event)

    # Record the event
    tender_record.record_event(event)

    # Retrieve events for the current tender
    events = tender_record.get_events()
    assert len(events) == 1
    assert events[0].evt_id == 1
    assert events[0].topic == "tender_created"

    # Retrieve the event by its ID
    retrieved_event = tender_record.get_event_by_id(1)
    assert retrieved_event is not None
    assert retrieved_event.evt_id == 1

    # Start a new tender and check that the current tender ID is updated
    tender_record.new_tender(tender_id=2)
    assert tender_record.current_tender_id == 2