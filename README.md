# Zenith payment webhook

Secure, standard-library Python implementation for the supplied local Stripe-compatible webhook assignment. No Stripe account or API key is required.

## Current verification status

- Nine focused security/unit tests passed on Python 3.15.1.
- All nine supplied HTTP acceptance cases passed in the user-run loopback test suite. The saved TEST_RESULTS.json was inspected; HTTP statuses, log deltas and exact mapped payload matched expectations.
- The Postman collection is prepared for import. An actual Postman send and export remain pending.
- GitHub publication requires refreshed AuraXbuilds authentication. No remote repository has been created.

## Run the supplied nine cases

Requires Python 3.10+. From this folder, with ports 9000 and 9001 free:

```powershell
python run_acceptance.py
```

The runner generates a secret in memory, starts both supplied local services, uses `send_event.make_request` for all nine fixtures, records actual HTTP statuses and before/after log line counts, stops the logger for case 09, checks the exact forwarded payload, and stops its child services. It writes `TEST_RESULTS.json`. Runtime transaction logs live in a temporary directory and are not committed.

Run focused unit tests separately:

```powershell
python -m unittest -v test_security
```

## Manual development and Postman

Open PowerShell in this folder:

```powershell
$env:STRIPE_WEBHOOK_SECRET = python -c "import secrets; print(secrets.token_hex(32))"
$env:LOGGING_URL = 'http://127.0.0.1:9001/internal/payments'
$env:LOGGING_TIMEOUT_SECONDS = '3'
# Start a child terminal which inherits these values:
Start-Process powershell -ArgumentList '-NoExit', '-Command', 'python webhook_server.py'
python logging_server.py
```

In another terminal, set the SAME generated secret if using `send_event.py` manually. Do not commit or share it. `.env.example` documents settings only; there is no dotenv dependency and no automatic `.env` loading.

After the nine acceptance cases, restart a healthy logger with `python logging_server.py`. In Postman:

1. Import `Zenith_Payment_Logging.postman_collection.json`.
2. Open `Log a paid checkout` and send it using the Desktop app/agent, which can reach localhost.
3. Confirm HTTP 200, `accepted: true`, and both Tests passing.
4. Save the actual response as an example and export the collection as v2.1, replacing the prepared collection.
5. Record the actual status and time in `TECHNICAL_SUMMARY.md`.

The collection POST is separate from the webhook suite and adds its own logger record.

## Files

`webhook_handler.py`: signature validation, strict JSON parsing, filtering, six-field mapping, outbound forwarding and HTTP result selection.

`webhook_server.py`: loopback HTTP adapter with bounded request size/time and JSON responses. `logging_server.py`, `send_event.py`, `test_cases.json`, contract and payload files are the supplied fixtures.

`run_acceptance.py`: real HTTP integration runner. `test_security.py`: focused tests, with downstream behavior mocked where explicitly stated.

## Publishing and submission

The source brief is confidential. Use a private repository unless the client authorizes a public one, and grant the authorized reviewer access. Never commit `.env` or `received.jsonl`.

```powershell
gh auth login -h github.com
gh auth switch --user AuraXbuilds
# From this folder after reviewing the commit:
gh repo create AuraXbuilds/zenith-stripe-webhook --private --source . --remote origin --push
```

Replace `REPOSITORY_LINK.txt` with the actual returned repository URL. Upload the finished deliverables to one Drive folder and grant the authorized reviewer Viewer access. Supply that folder URL in SkillNexa after completing the pending checks. No platform submission or production deployment has been performed.
