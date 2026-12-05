"""Secure Stripe-compatible webhook workflow, standard library only."""
import hashlib
import hmac
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

MAX_BODY = 65536


def verify_signature(raw_body: bytes, header: str, secret: str) -> bool:
    """Authenticate exact bytes before parsing; support multiple v1 values."""
    if not secret or not isinstance(header, str) or len(header) > 8192:
        return False
    timestamps, signatures = [], []
    for part in header.split(','):
        key, separator, value = part.strip().partition('=')
        if not separator or not key or not value:
            return False
        if key == 't':
            timestamps.append(value)
        elif key == 'v1':
            if not re.fullmatch(r'[0-9a-fA-F]{64}', value):
                return False
            signatures.append(value.lower())
    if len(timestamps) != 1 or not signatures:
        return False
    stamp = timestamps[0]
    if not re.fullmatch(r'[0-9]{1,12}', stamp):
        return False
    if abs(time.time() - int(stamp)) > 300:
        return False
    expected = hmac.new(secret.encode('utf-8'), stamp.encode('ascii') + b'.' + raw_body,
                        hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, candidate) for candidate in signatures)


def _unique_object(pairs):
    """Reject ambiguous duplicate JSON keys, including nested objects."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError('non-JSON number')


def parse_event(raw_body: bytes) -> dict:
    event = json.loads(raw_body.decode('utf-8'), object_pairs_hook=_unique_object,
                       parse_constant=_invalid_constant)
    if not isinstance(event, dict) or not isinstance(event.get('type'), str) or not event['type']:
        raise ValueError('invalid event envelope')
    return event


def map_payment(event: dict):
    """Return exactly six fields, or None for unrelated/unpaid events."""
    if event['type'] != 'checkout.session.completed':
        return None
    data = event.get('data')
    session = data.get('object') if isinstance(data, dict) else None
    if not isinstance(session, dict):
        raise ValueError('missing session')
    status = session.get('payment_status')
    if status not in ('paid', 'unpaid', 'no_payment_required'):
        raise ValueError('invalid payment status')
    if status != 'paid':
        return None
    payload = {
        'event_id': event.get('id'), 'session_id': session.get('id'),
        'amount_total': session.get('amount_total'), 'currency': session.get('currency'),
        'payment_status': status, 'created': event.get('created'),
    }
    for field in ('event_id', 'session_id'):
        if not isinstance(payload[field], str) or not payload[field].strip():
            raise ValueError('invalid identifier')
    for field in ('amount_total', 'created'):
        # bool subclasses int in Python; the contract requires actual integers.
        if type(payload[field]) is not int or payload[field] < 0:
            raise ValueError('invalid integer')
    if not isinstance(payload['currency'], str) or not re.fullmatch(r'[a-z]{3}', payload['currency']):
        raise ValueError('invalid currency')
    return payload


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Prevent forwarding a payment payload to a redirected destination.
        return None


def forward_payment(payload: dict, url: str, timeout: float) -> bool:
    request = urllib.request.Request(url, data=json.dumps(payload, allow_nan=False).encode('utf-8'),
                                     headers={'Content-Type': 'application/json'}, method='POST')
    # Loopback fixtures must not use ambient proxy configuration.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            return response.status == 200
    except (urllib.error.URLError, OSError, ValueError):
        return False


def load_config():
    secret = os.environ.get('STRIPE_WEBHOOK_SECRET', '')
    url = os.environ.get('LOGGING_URL', '')
    timeout = float(os.environ.get('LOGGING_TIMEOUT_SECONDS', '3'))
    parsed = urllib.parse.urlsplit(url)
    if not secret or parsed.scheme not in ('http', 'https') or not parsed.hostname:
        raise ValueError('missing configuration')
    if parsed.username or parsed.password or parsed.fragment:
        raise ValueError('invalid logging URL')
    if parsed.scheme == 'http' and parsed.hostname not in ('127.0.0.1', 'localhost', '::1'):
        raise ValueError('nonlocal logging requires HTTPS')
    if not math.isfinite(timeout) or not 0 < timeout <= 30:
        raise ValueError('invalid timeout')
    return secret, url, timeout


def handle_event(raw_body: bytes, signature_header: str) -> int:
    """400 bad input, 200 ignored/delivered, 502 logger failure, 500 config."""
    try:
        secret, url, timeout = load_config()
    except (ValueError, TypeError):
        return 500
    if not isinstance(raw_body, bytes) or not 0 < len(raw_body) <= MAX_BODY:
        return 400
    if not verify_signature(raw_body, signature_header, secret):
        return 400
    try:
        payload = map_payment(parse_event(raw_body))
    except (ValueError, TypeError, RecursionError):
        return 400
    if payload is None:
        return 200
    return 200 if forward_payment(payload, url, timeout) else 502
