"""Yessai publisher: posts approved, due items from queue/queue.json to Instagram (@yessai.studio).

Runs in GitHub Actions every 15 minutes. Media live in media/ of this public repo
(raw URLs Meta can fetch) and are removed after posting. Supports REELS (incl. trial reels, cover frame), CAROUSEL (2-10 JPEG/MP4),
IMAGE (feed) and STORIES (image or video; stickers are not possible through any API).
Env: IG_TOKEN (secret), IG_USER_ID (default @yessai.studio 17841476776469421), API_VERSION (default v23.0), DRY_RUN=1 to test.
"""
import json, os, sys, time, datetime as dt, urllib.request, urllib.parse

TOKEN = os.environ.get('IG_TOKEN', ''); DRY = os.environ.get('DRY_RUN') == '1'
# Instagram-login tokens (IGAA…) use graph.instagram.com; Facebook/system-user tokens (EAA…, never expire) use graph.facebook.com
HOST = 'graph.instagram.com' if TOKEN.startswith('IG') else 'graph.facebook.com'
API = f"https://{HOST}/{os.environ.get('API_VERSION', 'v23.0')}"
REPO = os.environ.get('GITHUB_REPOSITORY', 'OWNER/yessai-publisher')
Q = 'queue/queue.json'

def call(method, path, **params):
    params['access_token'] = TOKEN
    data = urllib.parse.urlencode({k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in params.items()}).encode()
    url = f'{API}/{path}' + ('' if method == 'POST' else '?' + data.decode())
    req = urllib.request.Request(url, data=data if method == 'POST' else None, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'{method} {path}: {e.code} {e.read().decode()[:400]}')

def asset(name): return f'https://raw.githubusercontent.com/{REPO}/main/media/{urllib.parse.quote(name)}'
def is_video(name): return name.lower().endswith(('.mp4', '.mov'))

def wait(cid):
    for _ in range(60):                      # up to ~10 min for video processing
        s = call('GET', cid, fields='status_code,status').get('status_code')
        if s == 'FINISHED': return
        if s in ('ERROR', 'EXPIRED'): raise RuntimeError(f'container {cid} {s}')
        time.sleep(10)
    raise RuntimeError(f'container {cid} not ready')

def container(item, uid):
    t, m, cap = item['type'], item['media'], item.get('caption', '')
    if t == 'REELS':
        p = dict(media_type='REELS', video_url=asset(m[0]), caption=cap, share_to_feed='true')
        if item.get('cover_ms') is not None: p['thumb_offset'] = int(item['cover_ms'])
        if item.get('trial'): p['trial_params'] = {'graduation_strategy': item['trial']}
        return call('POST', f'{uid}/media', **p)['id']
    if t == 'STORIES':
        k = 'video_url' if is_video(m[0]) else 'image_url'
        return call('POST', f'{uid}/media', media_type='STORIES', **{k: asset(m[0])})['id']
    if t == 'IMAGE':
        return call('POST', f'{uid}/media', image_url=asset(m[0]), caption=cap)['id']
    if t == 'CAROUSEL':
        kids = []
        for f in m:
            p = dict(is_carousel_item='true', **({'media_type': 'VIDEO', 'video_url': asset(f)} if is_video(f) else {'image_url': asset(f)}))
            c = call('POST', f'{uid}/media', **p)['id']; wait(c); kids.append(c)
        return call('POST', f'{uid}/media', media_type='CAROUSEL', children=','.join(kids), caption=cap)['id']
    raise ValueError(f'unknown type {t}')

def main():
    q = json.load(open(Q)); now = dt.datetime.now(dt.timezone.utc); changed = False
    uid = os.environ.get('IG_USER_ID') or '17841476776469421'   # @yessai.studio
    for item in sorted(q['items'], key=lambda i: i['publish_at']):
        if item.get('status') != 'approved': continue
        when = dt.datetime.fromisoformat(item['publish_at'])
        if when > now: continue
        if now - when > dt.timedelta(hours=6):
            item['status'] = 'missed'; item['error'] = 'more than 6 h late, not posted'; changed = True; continue
        print(f"posting {item['code']} {item['type']} due {item['publish_at']}")
        if DRY: continue
        try:
            cid = container(item, uid); wait(cid)
            mid = call('POST', f'{uid}/media_publish', creation_id=cid)['id']
            item['permalink'] = call('GET', mid, fields='permalink').get('permalink')
            item.update(status='published', media_id=mid, published_at=now.isoformat(timespec='seconds'))
        except Exception as e:
            item['status'] = 'failed'; item['error'] = str(e)[:500]
        changed = True
    if changed: json.dump(q, open(Q, 'w'), indent=1, ensure_ascii=False)
    print('done', 'changed' if changed else 'nothing due')

if __name__ == '__main__': main()
