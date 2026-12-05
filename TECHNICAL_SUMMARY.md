# Technical summary — Zenith payment logging

Job ID: 0bamD7kYbtBsGd27yN2q. Prepared 5 December 2026.

## Architecture and scope

The signed local sender posts raw JSON to `http://127.0.0.1:9000/webhook`. The webhook authenticates the raw bytes, parses and validates the event, filters for paid `checkout.session.completed`, and posts only the six contracted fields to `http://127.0.0.1:9001/internal/payments`. Both services bind to loopback. This scope implements the supplied webhook brief; it does not create Checkout sessions, charge cards, or invoke a live Stripe account.

## Signature verification

`STRIPE_WEBHOOK_SECRET` is supplied through the environment. The handler computes HMAC-SHA256 over the ASCII timestamp, a period and the exact request bytes. It compares hexadecimal digests using `hmac.compare_digest`, accepts any matching valid v1 signature, and rejects missing/malformed headers, duplicate timestamps and timestamps more than 300 seconds in the past or future. Authentication precedes JSON parsing. Customer details and raw payment events are never forwarded. No secrets are written to source or application responses.

## Payload mapping

| Destination | Source | Validation / interpretation |
| --- | --- | --- |
| event_id | id | Nonempty string |
| session_id | data.object.id | Nonempty string |
| amount_total | data.object.amount_total | Nonnegative integer; excludes booleans; kept in minor currency units |
| currency | data.object.currency | Exactly three lowercase ASCII letters |
| payment_status | data.object.payment_status | Must be paid to forward |
| created | created | Nonnegative integer Unix seconds; excludes booleans |

The mapper constructs a fresh object containing exactly these six keys. It does not copy metadata or customer information.

## Error handling

| Condition | Webhook HTTP status | Forwarding |
| --- | --- | --- |
| Valid paid checkout and logger HTTP 200 | 200 | One POST |
| Unrelated event or unpaid/no-payment-required checkout | 200 | None |
| Invalid/missing/stale signature, invalid JSON or invalid required paid fields | 400 | None |
| Unsupported inbound media type | 415 | None |
| Logger non-200, connection error or timeout | 502 | Attempted once |
| Missing/invalid environment configuration | 500, or startup failure | None |
| Unknown route | 404 | None |

Outbound timeout defaults to three seconds (`LOGGING_TIMEOUT_SECONDS`, positive finite value at most 30). Redirects are refused. HTTP destinations are restricted to loopback; remote destinations require HTTPS. The server limits request bodies to 65,536 bytes and inbound socket waits to five seconds. JSON duplicate keys and nonstandard NaN/Infinity values are rejected. No automatic retries are made.

## Verification actually performed

Nine focused unit/security tests passed using Python 3.15.1: altered body, multiple v1 signatures, future timestamp expiry, malformed headers, malformed/ambiguous JSON, invalid paid fields, exact mapping and successful handler result, downstream failure result, and missing configuration. Downstream success/failure is mocked in these unit tests; these are **not** the supplied HTTP acceptance cases.

The first attempt inside the restricted execution session was blocked by WinError 10013. The user then ran `python run_acceptance.py` in their own terminal. The resulting `TEST_RESULTS.json` was inspected: all nine supplied cases passed using real loopback HTTP and the supplied signed sender.

Execution time (UTC): 2026-12-05T14:27:41Z. Python 3.15.1. The runner also asserted the exact six-field forwarded record and its values.

| Supplied case | Expected HTTP | Actual HTTP | Expected log delta | Actual log delta | Result |
| --- | --- | --- | --- | --- | --- |
| 01 Paid checkout | 200 | 200 | 1 | 1 | PASS |
| 02 Invalid signature | 400 | 400 | 0 | 0 | PASS |
| 03 Missing signature | 400 | 400 | 0 | 0 | PASS |
| 04 Expired timestamp | 400 | 400 | 0 | 0 | PASS |
| 05 Signed malformed JSON | 400 | 400 | 0 | 0 | PASS |
| 06 Unrelated event | 200 | 200 | 0 | 0 | PASS |
| 07 Unpaid checkout | 200 | 200 | 0 | 0 | PASS |
| 08 Missing required amount | 400 | 400 | 0 | 0 | PASS |
| 09 Logging service unavailable | 502 | 502 | 0 | 0 | PASS |

## Postman validation

Postman Desktop 12.39.6 sent the supplied direct logger POST after the nine-case webhook suite. The observed response was HTTP 200 OK with `accepted: true` and `event_id: evt_postman_001`. The actual response was saved as an example and the collection was exported using Postman's Collection Format v2.1. The response Date header is `Sat, 05 Dec 2026 14:41:34 GMT` (20:11:34 IST). The local logger record was inspected and matched all six supplied fields. The two supplied test assertions are retained in the exported collection; the HTTP response and body were directly observed.

The exported collection's description retains the preparation-stage wording from before the test. The saved HTTP 200 response example and this verified execution record give the final status. The export bytes were preserved when renamed to the required deliverable filename.

## Repository and delivery

Code repository: https://github.com/AuraXbuilds/zenith-stripe-webhook (private). The repository includes handler, servers, sender, fixtures, contract, setup instructions and actual test evidence. Runtime payment logs and secrets are excluded. The final deliverables are packaged separately for client review. Private repository access must be granted to the authorized reviewer's GitHub account; no reviewer identity was supplied. The Drive package includes the complete source archive so the reviewer can inspect it from the submission folder.

## Operational limitations

As specified in the supplied contract, durable replay protection/idempotency is outside the local test scope. Duplicate valid deliveries can produce duplicate logger entries. Production use would require persistent deduplication, a durable delivery queue, retries and authenticated HTTPS logging behind a managed service. Signature age checking alone is not durable replay protection. Optional Stripe CLI testing was not performed.

Implementation reference: https://docs.stripe.com/webhooks/signature (raw-body signature verification) and https://docs.stripe.com/checkout/fulfillment (payment status and fulfillment).
