"""Only for Instagram-login tokens (IGAA…, 60 days). System-user tokens never expire: then this job exits.
Refresh the long-lived Instagram token (valid 60 days) and store it back as the IG_TOKEN secret.
Runs monthly. Needs secrets IG_TOKEN and GH_ADMIN_TOKEN (fine-grained PAT with Secrets: read/write on this repo)."""
import json, os, subprocess, sys, urllib.request
if not os.environ['IG_TOKEN'].startswith('IG'): print('system-user token: never expires, nothing to refresh'); sys.exit(0)
r = json.load(urllib.request.urlopen('https://graph.instagram.com/refresh_access_token?grant_type=ig_refresh_token&access_token=' + os.environ['IG_TOKEN']))
subprocess.run(['gh', 'secret', 'set', 'IG_TOKEN', '--repo', os.environ['GITHUB_REPOSITORY'], '--body', r['access_token']], check=True,
               env={**os.environ, 'GH_TOKEN': os.environ['GH_ADMIN_TOKEN']})
print('token refreshed, expires in', r.get('expires_in'), 's')
