import argparse, hashlib, hmac, json, os, time, urllib.request, urllib.error
from pathlib import Path

def make_request(case, secret, url):
    raw=case['body'].encode('utf-8'); mode=case['signature_mode']
    stamp=int(time.time())-(600 if mode=='expired' else 0)
    digest=hmac.new(secret.encode(), str(stamp).encode()+b'.'+raw, hashlib.sha256).hexdigest()
    if mode=='invalid': digest='0'*64
    headers={'Content-Type':'application/json'}
    if mode!='missing': headers['Stripe-Signature']=f't={stamp},v1={digest}'
    return urllib.request.Request(url, data=raw, headers=headers, method='POST')

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('case',choices=[f'{i:02}' for i in range(1,10)]); args=parser.parse_args()
    secret=os.environ['STRIPE_WEBHOOK_SECRET']; url=os.environ.get('WEBHOOK_URL','http://127.0.0.1:9000/webhook')
    case=next(c for c in json.loads(Path(__file__).with_name('test_cases.json').read_text()) if c['id']==args.case)
    try:
        with urllib.request.urlopen(make_request(case,secret,url),timeout=5) as res: status=res.status
    except urllib.error.HTTPError as e: status=e.code
    print(f"Case {args.case}: HTTP {status}; expected {case['expected_status']}; expected log delta {case['expected_log_delta']}")
    raise SystemExit(0 if status==case['expected_status'] else 1)
if __name__=='__main__': main()
