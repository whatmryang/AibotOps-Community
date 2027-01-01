"""Compose deployment smoke check for AibotOps Community (R34 / V1.0.7)."""
import json
import os
import urllib.error
import urllib.request

base = 'http://127.0.0.1:' + str(int(os.getenv('CE_PORT', '8180')))
assert os.getenv('CE_TEST_DEMO') == '1', 'Run only against a disposable local demo stack'


def get(path, expected=200):
    try:
        with urllib.request.urlopen(base + path, timeout=8) as r:
            assert r.status == expected, (path, r.status, expected)
            return r.read()
    except urllib.error.HTTPError as e:
        assert e.code == expected, (path, e.code, expected)
        return b''


html = get('/').decode('utf-8')
assert 'AibotOps' in html
health = json.loads(get('/api/health'))
assert health['status'] == 'ok' and health['build']['channel'] == 'community'
assert health['build']['release'] == 'R34'
brand = json.loads(get('/api/license/brand'))
assert brand['edition'] == 'community'
get('/api/hosts', expected=401)
get('/api/users', expected=401)
get('/api/audit/logs', expected=401)
print('PASS compose R34: health, frontend, brand, anonymous route guards')
