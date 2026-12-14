# yessai-publisher

Posts approved Instagram content for @yessai.studio on time: reels (incl. trial reels), carousels, feed images and stories.

- `queue/queue.json`: the approved items (Claude adds them after the weekly batch approval).
- Media: `media/` (raw URLs that Meta fetches); each file is deleted after it is posted.
- `.github/workflows/publish.yml`: runs every 15 minutes and posts what is due (`publish.py`).
- `.github/workflows/refresh-token.yml`: refreshes the Instagram token monthly.
- Secrets: `IG_TOKEN` (Instagram API with Instagram Login, long-lived token), `GH_ADMIN_TOKEN` (fine-grained PAT, repo secrets read/write).

Item example:
```json
{"code": "R-002", "type": "REELS", "publish_at": "2026-12-21T18:30:00+02:00", "media": ["R-002.mp4"],
 "caption": "…", "cover_ms": 3500, "trial": null, "status": "approved"}
```
type: REELS | CAROUSEL | IMAGE | STORIES · trial: null | "MANUAL" | "SS_PERFORMANCE"
