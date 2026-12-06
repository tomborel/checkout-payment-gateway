import pytest
from tests import payloads


@pytest.fixture(name="make_payload")
def make_payload_fixture() -> payloads.PayloadFactory:
    return payloads.make_payload
