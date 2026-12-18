"""Read-only Facebook check: confirms FB_PAGE_TOKEN reaches the Page and has the right permissions. Posts nothing."""
import os, json, urllib.request, urllib.parse
API = 'https://graph.facebook.com/v23.0'; PAGE = os.environ.get('FB_PAGE_ID') or '791722430691131'
def get(path, tok, **p):
    p['access_token'] = tok
    try:
        with urllib.request.urlopen(f"{API}/{path}?{urllib.parse.urlencode(p)}", timeout=60) as r: return json.load(r)
    except urllib.error.HTTPError as e: return {'error': e.read().decode()[:300]}
t = os.environ.get('FB_PAGE_TOKEN', '')
print('secret present:', bool(t))
perms = get('me/permissions', t); print('granted:', sorted(x['permission'] for x in perms.get('data', []) if x.get('status') == 'granted') or perms)
page = get(PAGE, t, fields='name,access_token'); pt = page.pop('access_token', None)
print('page:', page, '| page token obtained:', bool(pt))
if pt: print('page posts readable:', 'data' in get(f'{PAGE}/posts', pt, limit=1))
