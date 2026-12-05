import hashlib
import hmac
import json
import os
from pathlib import Path
import time
import unittest
from unittest.mock import patch
import webhook_handler as h


class SecurityTests(unittest.TestCase):
    def signed(self, raw, stamp=None):
        stamp = str(int(time.time()) if stamp is None else stamp)
        return 't=' + stamp + ',v1=' + hmac.new(b'test-only', stamp.encode()+b'.'+raw, hashlib.sha256).hexdigest()

    def setUp(self):
        self.env = patch.dict(os.environ, {'STRIPE_WEBHOOK_SECRET':'test-only', 'LOGGING_URL':'http://127.0.0.1:9001/internal/payments'})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.raw = json.loads(Path(__file__).with_name('test_cases.json').read_text())[0]['body'].encode()

    def test_multiple_v1(self):
        header = self.signed(self.raw) + ',v1=' + '0'*64
        self.assertTrue(h.verify_signature(self.raw, header, 'test-only'))

    def test_future_expired(self):
        self.assertFalse(h.verify_signature(self.raw, self.signed(self.raw, int(time.time())+600), 'test-only'))

    def test_body_tamper(self):
        self.assertFalse(h.verify_signature(self.raw+b' ', self.signed(self.raw), 'test-only'))

    def test_malformed_headers(self):
        for header in ('', 't=x,v1='+'0'*64, self.signed(self.raw)+',t=123', 't=123,v1=xyz'):
            self.assertFalse(h.verify_signature(self.raw, header, 'test-only'))

    def test_json_rejections(self):
        for raw in (b'{', b'[]', b'null', b'{"type":"x","type":"y"}', b'{"type":"x","n":NaN}', b'\xff'):
            self.assertEqual(h.handle_event(raw, self.signed(raw)), 400)

    def test_invalid_paid_fields(self):
        for key, value in [('amount_total',True),('amount_total',-1),('created',False),('currency','USD'),('currency','12a'),('id','')]:
            event = json.loads(self.raw)
            target = event if key == 'created' else event['data']['object']
            target[key] = value
            raw = json.dumps(event).encode()
            self.assertEqual(h.handle_event(raw, self.signed(raw)), 400)

    def test_exact_mapping_and_success(self):
        with patch.object(h, 'forward_payment', return_value=True) as forward:
            self.assertEqual(h.handle_event(self.raw,self.signed(self.raw)),200)
            self.assertEqual(forward.call_args.args[0], {'event_id':'evt_local_01','session_id':'cs_test_01','amount_total':4900,'currency':'usd','payment_status':'paid','created':1796400000})

    def test_downstream_failure(self):
        with patch.object(h,'forward_payment',return_value=False):
            self.assertEqual(h.handle_event(self.raw,self.signed(self.raw)),502)

    def test_missing_configuration(self):
        with patch.dict(os.environ, {'STRIPE_WEBHOOK_SECRET':''}):
            self.assertEqual(h.handle_event(self.raw,self.signed(self.raw)),500)

if __name__ == '__main__':
    unittest.main(verbosity=2)

