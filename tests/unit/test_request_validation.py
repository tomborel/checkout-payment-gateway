"""Boundary tests for PostPaymentRequest.

Every group is tagged with where the rule comes from:

    SPEC   the challenge specification ("Processing a payment" field table)
    PLAN   the implementation plan, Phase 2 (a decision the spec leaves open)

Anything that is in neither is deliberately not tested: stick to the spec, avoid over-engineering.

Not tested here: "expiry year must be in the future" (SPEC). It needs the injected Clock, so it
is covered by the service tests, including the month + year combination and the current month.
"""

import pytest
from pydantic import ValidationError
from tests.payloads import PayloadFactory

from payment_gateway.domain.models import Currency
from payment_gateway.schemas.payments import PostPaymentRequest

REQUIRED_FIELDS = ("card_number", "expiry_month", "expiry_year", "currency", "amount", "cvv")


def failing_fields(payload: dict[str, object]) -> set[str]:
    with pytest.raises(ValidationError) as exc_info:
        PostPaymentRequest.model_validate(payload)
    return {str(error["loc"][0]) for error in exc_info.value.errors()}


def test_valid_payload_is_accepted(make_payload: PayloadFactory) -> None:
    request = PostPaymentRequest.model_validate(make_payload())

    assert request.card_number == "2222405343248877"
    assert request.expiry_month == 4
    assert request.expiry_year == 2030
    assert request.currency is Currency.GBP
    assert request.amount == 100
    assert request.cvv == "123"


def test_leading_zeros_are_preserved(make_payload: PayloadFactory) -> None:
    request = PostPaymentRequest.model_validate(
        make_payload(card_number="0000111122223333", cvv="007")
    )

    assert request.card_number == "0000111122223333"
    assert request.cvv == "007"


# --- SPEC: every field is required ----------------------------------------


@pytest.mark.parametrize("field", REQUIRED_FIELDS)
def test_every_field_is_required(make_payload: PayloadFactory, field: str) -> None:
    payload = make_payload()
    del payload[field]

    assert failing_fields(payload) == {field}


def test_all_missing_fields_are_reported_together() -> None:
    assert failing_fields({}) == set(REQUIRED_FIELDS)


# --- SPEC: card number, 14-19 characters, numeric only -------------------


@pytest.mark.parametrize("length", [14, 16, 19])
def test_card_number_accepts_14_to_19_digits(make_payload: PayloadFactory, length: int) -> None:
    PostPaymentRequest.model_validate(make_payload(card_number="1" * length))


@pytest.mark.parametrize("length", [0, 13, 20])
def test_card_number_rejects_wrong_length(make_payload: PayloadFactory, length: int) -> None:
    assert failing_fields(make_payload(card_number="1" * length)) == {"card_number"}


@pytest.mark.parametrize(
    "card_number",
    [
        pytest.param("4111-1111-1111-1111", id="dashes"),
        pytest.param("4111 1111 1111 1111", id="inner-spaces"),
        pytest.param(" 4111111111111111", id="leading-space"),
        pytest.param("4111111111111111 ", id="trailing-space"),
        pytest.param("4111abcd11111111", id="letters"),
        pytest.param("4111111111111.11", id="decimal-point"),
        pytest.param("+411111111111111", id="plus-sign"),
        pytest.param("-411111111111111", id="minus-sign"),
    ],
)
def test_card_number_rejects_non_numeric(make_payload: PayloadFactory, card_number: str) -> None:
    assert failing_fields(make_payload(card_number=card_number)) == {"card_number"}


# --- SPEC: expiry month, 1-12 ---------------------------------------------


@pytest.mark.parametrize("month", [1, 12])
def test_expiry_month_accepts_1_to_12(make_payload: PayloadFactory, month: int) -> None:
    PostPaymentRequest.model_validate(make_payload(expiry_month=month))


@pytest.mark.parametrize("month", [-1, 0, 13])
def test_expiry_month_rejects_out_of_range(make_payload: PayloadFactory, month: int) -> None:
    assert failing_fields(make_payload(expiry_month=month)) == {"expiry_month"}


# --- SPEC: currency, 3 characters, at most 3 supported codes -------------


def test_at_most_three_currencies_are_supported() -> None:
    assert len(Currency) <= 3


def test_every_supported_currency_is_three_characters() -> None:
    assert all(len(currency.value) == 3 for currency in Currency)


@pytest.mark.parametrize("currency", ["USD", "GBP", "EUR"])
def test_currency_accepts_supported_codes(make_payload: PayloadFactory, currency: str) -> None:
    request = PostPaymentRequest.model_validate(make_payload(currency=currency))

    assert request.currency == currency


@pytest.mark.parametrize(
    "currency",
    [
        pytest.param("JPY", id="valid-iso-but-unsupported"),
        pytest.param("US", id="too-short"),
        pytest.param("USDD", id="too-long"),
        pytest.param("", id="empty"),
        pytest.param(840, id="numeric-iso-code"),
        pytest.param(None, id="null"),
    ],
)
def test_currency_rejects_everything_else(make_payload: PayloadFactory, currency: object) -> None:
    assert failing_fields(make_payload(currency=currency)) == {"currency"}


# --- SPEC: amount must be an integer (minor currency unit) ---------------


@pytest.mark.parametrize("amount", [1, 1050, 10**12])
def test_amount_accepts_integers(make_payload: PayloadFactory, amount: int) -> None:
    PostPaymentRequest.model_validate(make_payload(amount=amount))


@pytest.mark.parametrize(
    "amount",
    [
        pytest.param(10.5, id="float"),
        pytest.param(100.0, id="whole-float"),
        pytest.param("100", id="numeric-string"),
        pytest.param("10.5", id="decimal-string"),
        pytest.param(None, id="null"),
    ],
)
def test_amount_must_be_an_integer(make_payload: PayloadFactory, amount: object) -> None:
    assert failing_fields(make_payload(amount=amount)) == {"amount"}


# --- SPEC: CVV, 3-4 characters, numeric only -----------------------------


@pytest.mark.parametrize("cvv", ["123", "1234"])
def test_cvv_accepts_3_or_4_digits(make_payload: PayloadFactory, cvv: str) -> None:
    PostPaymentRequest.model_validate(make_payload(cvv=cvv))


@pytest.mark.parametrize("cvv", ["", "12", "12345"])
def test_cvv_rejects_wrong_length(make_payload: PayloadFactory, cvv: str) -> None:
    assert failing_fields(make_payload(cvv=cvv)) == {"cvv"}


@pytest.mark.parametrize(
    "cvv",
    [
        pytest.param("12a", id="letters"),
        pytest.param("1 2", id="inner-space"),
        pytest.param(" 123", id="leading-space"),
        pytest.param("-12", id="minus-sign"),
        pytest.param("1.5", id="decimal-point"),
    ],
)
def test_cvv_rejects_non_numeric(make_payload: PayloadFactory, cvv: str) -> None:
    assert failing_fields(make_payload(cvv=cvv)) == {"cvv"}


# --- PLAN: decisions the spec leaves open --------------------------------


@pytest.mark.parametrize("currency", ["usd", "Gbp"])
def test_currency_is_case_sensitive_and_not_normalised(
    make_payload: PayloadFactory, currency: str
) -> None:
    assert failing_fields(make_payload(currency=currency)) == {"currency"}


@pytest.mark.parametrize("amount", [0, -1])
def test_amount_must_be_greater_than_zero(make_payload: PayloadFactory, amount: int) -> None:
    assert failing_fields(make_payload(amount=amount)) == {"amount"}


def test_unknown_fields_are_forbidden(make_payload: PayloadFactory) -> None:
    with pytest.raises(ValidationError) as exc_info:
        PostPaymentRequest.model_validate(make_payload(nickname="mine"))

    assert [error["type"] for error in exc_info.value.errors()] == ["extra_forbidden"]


def test_multiple_invalid_fields_are_all_reported(make_payload: PayloadFactory) -> None:
    payload = make_payload(card_number="123", expiry_month=13, currency="XXX", amount=0, cvv="1")

    assert failing_fields(payload) == {"card_number", "expiry_month", "currency", "amount", "cvv"}


@pytest.mark.parametrize(
    "card_number",
    [
        pytest.param("\u0664" + "\u0661" * 15, id="arabic-indic"),
        pytest.param("\uff14" + "\uff11" * 15, id="fullwidth"),
        pytest.param("\u096a" + "\u0967" * 15, id="devanagari"),
    ],
)
def test_card_number_rejects_unicode_digits(make_payload: PayloadFactory, card_number: str) -> None:
    # In Python 3, \d matches these unless re.ASCII is set, so the model must use [0-9].
    assert len(card_number) == 16
    assert failing_fields(make_payload(card_number=card_number)) == {"card_number"}


@pytest.mark.parametrize(
    "cvv",
    [
        pytest.param("\u0663\u0662\u0661", id="arabic-indic"),
        pytest.param("\uff11\uff12\uff13", id="fullwidth"),
    ],
)
def test_cvv_rejects_unicode_digits(make_payload: PayloadFactory, cvv: str) -> None:
    assert failing_fields(make_payload(cvv=cvv)) == {"cvv"}
