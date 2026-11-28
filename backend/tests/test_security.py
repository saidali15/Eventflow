import pytest
from pydantic import ValidationError

from app.schemas import EndpointInput, EventInput


@pytest.mark.parametrize(
    "url",
    ["ftp://example.com/", "https://user@example.com", "https://example.com/#fragment"],
)
def test_disallowed_endpoint_url(url):
    with pytest.raises(ValidationError):
        EndpointInput(name="Endpoint", url=url)


@pytest.mark.parametrize("event_type", ["", "*", "order *", " order.created"])
def test_exact_event_type(event_type):
    with pytest.raises(ValidationError):
        EventInput(event_type=event_type, source="orders", payload={})


def test_event_payload_must_be_an_object():
    with pytest.raises(ValidationError):
        EventInput(event_type="order.created", source="orders", payload=[])
