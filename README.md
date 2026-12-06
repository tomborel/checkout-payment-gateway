# Payment Gateway

A payment gateway API built with FastAPI. Merchants submit card payments, the gateway validates
them, forwards them to an acquiring bank (a provided simulator), stores the outcome, and lets
merchants retrieve past payments. Only the last four card digits are ever stored or returned.

## Requirements

- [uv](https://docs.astral.sh/uv/) (installs Python 3.12 and all dependencies for you)
- Docker, only if you want the API to talk to the bank simulator

## Getting started

```bash
make install    # uv sync + install the pre-commit hooks
```

### Run the API

```bash
make up     # API (localhost:8000) + bank simulator (localhost:8080) in Docker
make down   # stop them
```

Or run the API directly, with only the simulator in Docker:

```bash
docker compose up -d bank_simulator
make run                # http://localhost:8000
```

Then open http://localhost:8000/docs for the interactive API documentation.

The API starts without the simulator, but `POST /payments` will return `502` until the bank is
reachable.

| Endpoint | Description |
|---|---|
| `GET /` | Liveness check |
| `POST /payments` | Process a payment |
| `GET /payments/{payment_id}` | Retrieve a payment |

Example:

```bash
curl -X POST http://localhost:8000/payments \
  -H 'Content-Type: application/json' \
  -d '{"card_number": "2222405343248877", "expiry_month": 4, "expiry_year": 2030,
       "currency": "GBP", "amount": 100, "cvv": "123"}'
```

The simulator decides the outcome from the card's last digit: odd is `Authorized`, even is
`Declined`, and `0` makes the bank unavailable.

Declined (card ends in an even digit, `201`):

```bash
curl -X POST http://localhost:8000/payments \
  -H 'Content-Type: application/json' \
  -d '{"card_number": "2222405343248112", "expiry_month": 4, "expiry_year": 2030,
       "currency": "GBP", "amount": 100, "cvv": "123"}'
```

Rejected (invalid card number, `400`, the bank is not called):

```bash
curl -X POST http://localhost:8000/payments \
  -H 'Content-Type: application/json' \
  -d '{"card_number": "1234", "expiry_month": 4, "expiry_year": 2030,
       "currency": "GBP", "amount": 100, "cvv": "123"}'
```

### API reference

Conventions:

- JSON field names are `snake_case`.
- `status` is one of `Authorized`, `Declined` or `Rejected`.
- `amount` is an integer in the minor currency unit: `1050` is 10.50 in GBP.
- `currency` is `USD`, `GBP` or `EUR`.
- `expiry_month` is 1-12 and `expiry_year` is a full year such as `2030`.
- Payment ids are UUIDs.

**`POST /payments`** takes `card_number`, `expiry_month`, `expiry_year`, `currency`, `amount` and
`cvv`.

`201` Authorized or Declined (the same shape, only `status` differs):

```json
{
  "id": "d05c8991-204d-4e88-adfd-2737c7a9ee5d",
  "status": "Authorized",
  "card_number_last_four": "8877",
  "expiry_month": 4,
  "expiry_year": 2030,
  "currency": "GBP",
  "amount": 100
}
```

`400` Rejected. Every invalid field is listed:

```json
{
  "status": "Rejected",
  "errors": [
    {"field": "card_number", "message": "String should match pattern '^[0-9]{14,19}$'"},
    {"field": "expiry_month", "message": "Input should be less than or equal to 12"}
  ]
}
```

An expired card is rejected in the same shape, with the field `expiry_year`.

`502` the bank is unavailable, timed out or sent an unreadable reply:

```json
{"message": "The acquiring bank is unavailable. Please try again later."}
```

**`GET /payments/{payment_id}`** returns `200` with the same body as the `201` above, or `404`:

```json
{"message": "Payment not found"}
```

### Configuration

Settings are read from environment variables:

| Variable | Default |
|---|---|
| `PAYMENT_GATEWAY_BANK_BASE_URL` | `http://localhost:8080` |
| `PAYMENT_GATEWAY_BANK_TIMEOUT_SECONDS` | `5.0` |

## Tests and checks

```bash
make test       # unit, client and API tests (offline, no Docker needed)
make e2e        # start the Docker stack, run the e2e tests, stop the stack
make test-e2e   # e2e tests only, against a stack you already started with `make up`
make lint       # ruff check, ruff format --check, mypy --strict
make format     # apply ruff fixes and formatting
make check      # lint + test
```

The e2e tests are marked `e2e`, so `make test` skips them.

### Test strategy

Each layer proves one thing, so a failure points at one place:

- **Unit tests (`tests/unit/`)** check the schema boundaries (every field rule in the spec), the
  service rules with a fake bank and clock (expiry, Authorized/Declined mapping, nothing stored on
  failure), the repository and the response schemas.
- **Client tests (`tests/clients/`)** check the wire format sent to the bank and how each bank
  reply is mapped, with the bank's HTTP calls mocked by respx.
- **API tests (`tests/api/`)** run the real app over HTTP in-process with a fake bank, clock and
  repository. They prove the status codes, the response and error shapes, the POST then GET round
  trip, and that no card data leaks into a response.
- **End-to-end tests (`tests/e2e/`)** run against the Docker stack with the real bank simulator.
  They prove the pieces fit: the simulator's odd, even and `0` rules, the Docker wiring and the
  real HTTP contract. They are opt-in because they need Docker.

## Design decisions and assumptions

### Responses and status codes

| Outcome | HTTP status | Notes |
|---|---|---|
| `Authorized` | `201` | The bank approved the payment. |
| `Declined` | `201` | The bank declined it. |
| `Rejected` | `400` | Invalid request or expired card. The bank is not called. |
| Bank unavailable | `502` | The bank returned 503/400, timed out or sent an unreadable reply. |
| Unknown or malformed id on `GET` | `404` | A malformed id is also `404`, so the id format is not leaked. |

- **Declined is not an error.** A declined payment is a valid result of a request that reached
  the bank, so it is stored and returns the same `201` and body shape as `Authorized`.
- **Only Authorized and Declined payments are stored.** A `Rejected` request never created a
  payment. After a `502` we do not know whether the shopper was charged, so we do not invent a
  status for it and the merchant can retry.
- **No retries on the bank call.** Retrying a payment POST can charge a shopper twice, so the
  gateway makes one attempt and reports `502` on failure.

### Security and PCI scope

The full card number and CVV are accepted in transit, forwarded to the bank and then dropped. Only
the last four digits are stored and returned. The card number and CVV are never persisted, returned
or logged, and validation errors never echo the input. CVV must never be stored after
authorisation, not even encrypted, under PCI DSS. In production the API must be served over TLS.
The app itself does not terminate TLS.

### Validation

- **Expiry date is inclusive.** A card is valid until the end of its expiry month, so a card
  expiring this month is accepted and one that expired last month is rejected.
- **Currencies** are a fixed set of three, `USD`, `GBP` and `EUR`, matching the spec's "no more
  than 3". They are case-sensitive: `gbp` is rejected rather than normalised.
- **Amount** must be a positive integer in minor units. Booleans, floats and numeric strings are
  rejected. A zero-value payment makes no sense for a card charge.
- Unknown fields in the request are rejected.
- Known trade-off: expiry needs the clock, so it is checked after the request shape. A request with
  a bad CVV *and* an expired card reports only the CVV error.

### Testing the clock

Time is injected through a small `Clock` protocol (`SystemClock` in production, `FakeClock` in
tests) instead of patching `datetime`. The expiry rule depends on "now", and this lets tests pin
the date and cover the expiry-month boundary without freezing global time.

The bank and the repository are injected the same way, so the unit and API tests run offline.

### Storage

Payments live in an in-memory repository, as the spec allows. It sits behind a small
`PaymentRepository` protocol (`add` and `get`), so moving to a database is a one-class change:
write a class with the same two methods and create it in the app's lifespan in `main.py`. The
service and the tests do not change.

- **Lost on restart.** The data lives in the process.
- **Run one worker.** A single event loop makes the repository safe without locks, because its
  methods never await. Each worker process would have its own store, though, so with
  `uvicorn --workers N` a payment created on one worker returns `404` on another. Run a single
  worker until a shared database exists.
- **What a real schema needs:** payment id, merchant id, status, last four digits, expiry month and
  year, currency, amount, created_at and the bank's authorization code.
- **The authorization code is not kept.** The bank returns one, but the spec's response and
  retrieval fields do not include it, so it is parsed and then dropped. A real gateway would store
  it for reconciliation and disputes.

## Future improvements

These are deliberately left out to keep the service simple. They are in priority order, and later
items build on earlier ones: idempotency keys and per-merchant access both need the merchant id
that authentication provides.

### 1. JWT authentication and rate limiting

The API is currently open: anyone who can reach it can create payments and read any payment by id.

- Require a signed JWT (`Authorization: Bearer <token>`) on `/payments`, verified with the
  issuer's public key (checking signature, `exp`, `iss` and `aud`).
- The token's subject identifies the merchant. Each payment is stored with its merchant id, and
  `GET /payments/{id}` returns `404` for another merchant's payment.
- A missing or invalid token returns `401`.
- The merchant id is also what idempotency keys are scoped to, so this comes first.
- Add per-merchant rate limits and a request body size limit.

### 2. Idempotency

Merchants retry on timeouts, which could create duplicate payments. Accept an `Idempotency-Key`
header and bind each key to the request that first used it, by storing the key together with a
fingerprint (hash) of the request body and the stored response:

- Same key and same fingerprint: return the stored response without calling the bank again.
- Same key and a different fingerprint: reject with `422`, because the key is being reused for a
  different payment.
- Same key while the first request is still in flight: reject with `409`.
- A request that failed with `502` leaves no stored response, so retrying with the same key calls
  the bank again.

Keys are scoped per merchant and expire after a set period. The key record is written atomically
(a unique constraint on merchant id and key), so two simultaneous requests cannot both pass the
check: one inserts the record and the other gets `409`. This is also what makes retries and bank
failover safe.

### 3. Store the bank's authorization code

The bank returns an `authorization_code` with an approval. The gateway parses it and then drops it.
Store it with the payment (and return it to the merchant if useful), because it is the only
reference to the bank's side of the payment:

- **Capture, void and refund:** later calls to the bank reference the original authorization.
- **Reconciliation and disputes:** matching the gateway's records to the acquirer's settlement
  files, and answering chargebacks.
- **Support:** "the bank says it approved this, which payment is it?" can only be answered by
  looking the code up.

Declined payments have no code, so the field is optional.

### 4. Circuit breaker

If the bank is failing, every request waits for the timeout.

- A breaker around the bank client opens after N consecutive failures.
- While open, it fails fast with `502` for a cool-down period, then lets a trial request through.
- It uses the same `BankUnavailableError` path, so the API contract does not change.

### 5. Multiple banks

The service depends on a single bank client interface.

- Add a routing implementation of that interface that chooses a bank by currency, card scheme or
  merchant configuration, and maps each bank's own request format and responses to the same
  result. `RoutingBank` implements `AcquiringBank.authorize`, so `PaymentService` is unchanged.
- Failing over to a second bank after a timeout risks charging the shopper twice, because the
  first bank may still have processed the payment. It is only safe with idempotency keys at the
  bank, or when the failure is known to be before processing, such as a refused connection.

### 6. Observability

- Structured logs with a request id that follows the request through the gateway and to the bank.
  Card data is never logged.
- Metrics for the decline rate, bank latency and the `502` rate, with alerts on the last two.

## Project structure

```
├── src/payment_gateway/
│   ├── main.py              # create_app() factory, lifespan, exception handlers
│   ├── config.py            # Settings (bank URL, timeout)
│   ├── dependencies.py      # FastAPI dependency wiring
│   ├── clock.py             # Clock protocol + SystemClock (UTC)
│   ├── api/                 # routers: payments, health check
│   ├── schemas/             # Pydantic request/response models, bank wire format
│   ├── domain/              # Payment, PaymentStatus, Currency, domain errors
│   ├── services/            # PaymentService: expiry check -> bank -> store
│   ├── clients/             # AcquiringBank protocol + httpx bank client
│   └── repositories/        # PaymentRepository protocol + in-memory implementation
├── tests/
│   ├── unit/                # validation, service, repository, response schemas
│   ├── clients/             # bank client against a mocked HTTP bank (respx)
│   ├── api/                 # full HTTP tests through the app
│   ├── e2e/                 # tests against the running Docker stack
│   ├── fakes.py             # FakeBank, FakeClock, RecordingRepository
│   └── payloads.py          # test data factories
├── imposters/               # bank simulator configuration (provided, unchanged)
├── Dockerfile               # API image
├── docker-compose.yml       # bank simulator (provided) + the API
├── pyproject.toml           # dependencies and tool configuration
├── uv.lock                  # locked dependency versions
└── Makefile                 # install, run, up/down, test, lint, format, check
```

A request flows through the layers in one direction:
`api` (parse and respond) → `services` (business rules) → `clients` (bank) and `repositories`
(storage). Domain errors raised in the service are turned into HTTP responses in `main.py`.
