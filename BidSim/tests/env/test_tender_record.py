from src.env.tender_record import TenderRecord
from src.models.event import Event


def test_tender_record(tmp_path):
    tender_record = TenderRecord(str(tmp_path / "ata.jsonl"), tender_id=1)

    event = Event(
        evt_id=1, tender_id=1, tick=1, phase="publication", agent_id=1,
        topic="tender_created", action="create", content=None,
        rationale="Initial tender creation", visibility="public",
    )
    tender_record.record_event(event)
    tender_record.record_event(event.model_copy(update={"evt_id": 2, "tender_id": 2}))

    events = tender_record.get_events()
    assert len(events) == 1
    assert events[0].evt_id == 1
    assert events[0].topic == "tender_created"

    retrieved_event = tender_record.get_event_by_id(1)
    assert retrieved_event is not None
    assert retrieved_event.evt_id == 1

    tender_record.new_tender(tender_id=2)
    assert tender_record.current_tender_id == 2
    assert [e.evt_id for e in tender_record.get_events()] == [2]
