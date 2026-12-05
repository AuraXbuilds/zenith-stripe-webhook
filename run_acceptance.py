"""Run the nine supplied fixtures through real loopback HTTP servers."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def wait_ready(url, process):
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError('server exited before becoming ready')
        try:
            with opener.open(url, timeout=.2):
                return
        except urllib.error.HTTPError:
            return  # A 501/404 still proves the listener is ready.
        except OSError:
            time.sleep(.05)
    raise RuntimeError('server did not become ready')


def main():
    from send_event import make_request
    cases = json.loads((ROOT / 'test_cases.json').read_text())
    secret = secrets.token_hex(32)
    env = {**os.environ, 'STRIPE_WEBHOOK_SECRET': secret,
           'LOGGING_URL': 'http://127.0.0.1:9001/internal/payments'}
    results = []
    with tempfile.TemporaryDirectory(prefix='zenith-tests-') as temp:
        log = Path(temp) / 'received.jsonl'
        env['LOG_FILE'] = str(log)
        logger = subprocess.Popen([sys.executable, str(ROOT / 'logging_server.py')], env=env,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        webhook = None
        try:
            wait_ready('http://127.0.0.1:9001/health', logger)
            webhook = subprocess.Popen([sys.executable, str(ROOT / 'webhook_server.py')], env=env,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            wait_ready('http://127.0.0.1:9000/health', webhook)
            for case in cases:
                if case['id'] == '09':
                    logger.terminate()
                    logger.wait(timeout=5)
                before = len(log.read_text().splitlines()) if log.exists() else 0
                try:
                    with opener.open(make_request(case, secret, 'http://127.0.0.1:9000/webhook'), timeout=5) as res:
                        status = res.status
                except urllib.error.HTTPError as error:
                    status = error.code
                after = len(log.read_text().splitlines()) if log.exists() else 0
                result = {'id': case['id'], 'description': case['description'],
                          'expected_status': case['expected_status'], 'actual_status': status,
                          'expected_log_delta': case['expected_log_delta'], 'actual_log_delta': after-before,
                          'log_before': before, 'log_after': after,
                          'pass': status == case['expected_status'] and after-before == case['expected_log_delta']}
                results.append(result)
                print(json.dumps(result))
            records = [json.loads(line) for line in log.read_text().splitlines()]
            assert records == [{'event_id': 'evt_local_01', 'session_id': 'cs_test_01',
                                'amount_total': 4900, 'currency': 'usd', 'payment_status': 'paid',
                                'created': 1796400000}], records
            report = {'executed_at_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                      'python': sys.version, 'transport': 'real loopback HTTP; supplied signed sender',
                      'results': results, 'payload_assertion': 'PASS: exact six-field record, correct values',
                      'all_passed': all(row['pass'] for row in results)}
            (ROOT / 'TEST_RESULTS.json').write_text(json.dumps(report, indent=2) + '\n')
            return 0 if report['all_passed'] else 1
        finally:
            for process in (webhook, logger):
                if process and process.poll() is None:
                    process.terminate()
                    process.wait(timeout=5)


if __name__ == '__main__':
    raise SystemExit(main())
