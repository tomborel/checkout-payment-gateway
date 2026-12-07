class BankUnavailableError(Exception):
    """The acquiring bank could not give a usable answer (timeout, connection error, non-200)."""


class BankRejectedRequestError(Exception):
    """The bank answered 400: the gateway sent a request it should not have. A gateway bug."""


class PaymentRejectedError(Exception):
    """The request is invalid in a way only the service can tell (e.g. an expired card)."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
        self.message = message


class PaymentNotFoundError(Exception):
    """No payment exists with the requested id."""
