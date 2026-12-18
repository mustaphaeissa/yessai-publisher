"""Yessai publisher: posts approved, due items from queue/queue.json to Instagram (@yessai.studio) and the Facebook Page "yessai".

Runs in GitHub Actions every 15 minutes. Media live in media/ of this public repo
(raw URLs Meta can fetch) and are removed after posting. Supports REELS (incl. trial reels, cover frame), CAROUSEL (2-10 JPEG/MP4),
IMAGE (feed) and STORIES (image or video; stickers are not possible through any API).
Per item, "platforms": ["IG"] (default), ["FB"] or ["IG", "FB"]; results per platform in item["results"].
Facebook: REELS, IMAGE, CAROUSEL (images only) and STORIES (image or video).
Env: IG_TOKEN, FB_PAGE_TOKEN (system-user token; the Page token is fetched from it), FB_PAGE_ID (default 791722430691131), IG_USER_ID (default @yessai.studio 17841476776469421), API_VERSION (default v23.0), DRY_RUN=1 to test.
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


# ---------- Facebook Page ----------
FB_API = f"https://graph.facebook.com/{os.environ.get('API_VERSION', 'v23.0')}"
FB_PAGE = os.environ.get('FB_PAGE_ID') or '791722430691131'   # Facebook Page "yessai"
_fb_token = None

def fb(method, path, token=None, **params):
    params['access_token'] = token or fb_token()
    data = urllib.parse.urlencode({k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in params.items()}).encode()
    url = f'{FB_API}/{path}' + ('' if method == 'POST' else '?' + data.decode())
    req = urllib.request.Request(url, data=data if method == 'POST' else None, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as r: return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'FB {method} {path}: {e.code} {e.read().decode()[:400]}')

def fb_token():
    global _fb_token
    if not _fb_token:
        sys_token = os.environ.get('FB_PAGE_TOKEN', '')
        if not sys_token: raise RuntimeError('FB_PAGE_TOKEN secret missing')
        _fb_token = fb('GET', FB_PAGE, token=sys_token, fields='access_token')['access_token']
    return _fb_token

def fb_post(item):
    t, m, cap = item['type'], item['media'], item.get('caption', '')
    if t == 'IMAGE':
        r = fb('POST', f'{FB_PAGE}/photos', url=asset(m[0]), message=cap)
        pid = r.get('post_id') or r['id']
    elif t == 'CAROUSEL':
        if any(is_video(f) for f in m): raise RuntimeError('FB multi-photo posts take images only')
        ids = [fb('POST', f'{FB_PAGE}/photos', url=asset(f), published='false')['id'] for f in m]
        p = {f'attached_media[{i}]': json.dumps({'media_fbid': x}) for i, x in enumerate(ids)}
        pid = fb('POST', f'{FB_PAGE}/feed', message=cap, **p)['id']
    elif t == 'REELS':
        start = fb('POST', f'{FB_PAGE}/video_reels', upload_phase='start')
        vid = start['video_id']
        req = urllib.request.Request(start.get('upload_url') or f'https://rupload.facebook.com/video-upload/v23.0/{vid}', method='POST',
                                     headers={'Authorization': f'OAuth {fb_token()}', 'file_url': asset(m[0])})
        try:
            with urllib.request.urlopen(req, timeout=300) as r: up = json.load(r)
        except urllib.error.HTTPError as e:
            raise RuntimeError(f'FB reel upload: {e.code} {e.read().decode()[:400]}')
        if not up.get('success'): raise RuntimeError(f'FB reel upload: {up}')
        fb('POST', f'{FB_PAGE}/video_reels', upload_phase='finish', video_id=vid, video_state='PUBLISHED', description=cap)
        for _ in range(60):                  # wait until Facebook has processed and published it
            st = fb('GET', vid, fields='status').get('status', {})
            if st.get('video_status') in ('ready', 'published') or st.get('publishing_phase', {}).get('status') == 'complete': break
            if st.get('video_status') == 'error': raise RuntimeError(f'FB reel {vid} error: {st}')
            time.sleep(10)
        pid = vid
    elif t == 'STORIES':
        if is_video(m[0]):
            start = fb('POST', f'{FB_PAGE}/video_stories', upload_phase='start'); vid = start['video_id']
            req = urllib.request.Request(start.get('upload_url') or f'https://rupload.facebook.com/video-upload/v23.0/{vid}', method='POST',
                                         headers={'Authorization': f'OAuth {fb_token()}', 'file_url': asset(m[0])})
            try:
                with urllib.request.urlopen(req, timeout=300) as r: up = json.load(r)
            except urllib.error.HTTPError as e:
                raise RuntimeError(f'FB story upload: {e.code} {e.read().decode()[:400]}')
            if not up.get('success'): raise RuntimeError(f'FB story upload: {up}')
            r = fb('POST', f'{FB_PAGE}/video_stories', upload_phase='finish', video_id=vid)
        else:
            photo = fb('POST', f'{FB_PAGE}/photos', url=asset(m[0]), published='false')['id']
            r = fb('POST', f'{FB_PAGE}/photo_stories', photo_id=photo)
        return r.get('post_id') or r.get('id'), None
    else:
        raise ValueError(f'{t} is not posted to Facebook')
    link = fb('GET', pid, fields='permalink_url').get('permalink_url')
    return pid, link

def ig_post(item, uid):
    cid = container(item, uid); wait(cid)
    mid = call('POST', f'{uid}/media_publish', creation_id=cid)['id']
    return mid, call('GET', mid, fields='permalink').get('permalink')

def main():
    q = json.load(open(Q)); now = dt.datetime.now(dt.timezone.utc); changed = False
    uid = os.environ.get('IG_USER_ID') or '17841476776469421'   # @yessai.studio
    for item in sorted(q['items'], key=lambda i: i['publish_at']):
        if item.get('status') != 'approved': continue          # only approved items, never anything else
        when = dt.datetime.fromisoformat(item['publish_at'])
        if when > now: continue
        res = item.setdefault('results', {})
        for p in item.get('platforms') or ['IG']:
            if res.get(p, {}).get('status') in ('published', 'failed', 'missed'): continue
            if now - when > dt.timedelta(hours=6):
                res[p] = {'status': 'missed', 'error': 'more than 6 h late, not posted'}; changed = True; continue
            print(f"posting {item['code']} {item['type']} to {p}, due {item['publish_at']}")
            if DRY: continue
            try:
                pid, link = ig_post(item, uid) if p == 'IG' else fb_post(item)
                res[p] = {'status': 'published', 'id': pid, 'permalink': link, 'published_at': now.isoformat(timespec='seconds')}
            except Exception as e:
                res[p] = {'status': 'failed', 'error': str(e)[:500]}
            changed = True
        states = [res.get(p, {}).get('status') for p in item.get('platforms') or ['IG']]
        if all(states) and None not in states:                  # every platform finished: set the overall status
            item['status'] = 'published' if all(x == 'published' for x in states) else ('failed' if 'failed' in states else 'missed')
            ig = res.get('IG') or res.get('FB') or {}
            if ig.get('status') == 'published':                 # top-level fields kept for the dashboard
                item.update(permalink=ig.get('permalink'), media_id=ig.get('id'), published_at=ig.get('published_at'))
            errs = [f"{p}: {res[p]['error']}" for p in res if res[p].get('error')]
            if errs: item['error'] = ' | '.join(errs)[:500]
    if changed: json.dump(q, open(Q, 'w'), indent=1, ensure_ascii=False)
    print('done', 'changed' if changed else 'nothing due')

if __name__ == '__main__': main()
