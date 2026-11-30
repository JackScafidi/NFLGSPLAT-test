---
type: reference
date: 2026-07-24
source: docs/Agent-context (moved 2026-11-30; an account name removed)
---

# How the NFL Pro All-22 download works

> Written 2026-07-24, before `scripts/06c_download_game_auto.py`. For the steps to run, see
> [play 1's inputs](play-1-inputs.md).

Reverse-engineered 2026-07-24 via Chrome extension network capture, on the previous developer's own NFL+ Premium account, for sourcing real endzone/sideline footage for the calibration project ([endzone calibration](../Findings/calibration-attempts/2026-07-22-jersey-identity-endzone-calibration.md)).

**Video pipeline (pro.nfl.com film room):**
1. `GET pro.nfl.com/api/secured/videos/filmroom/plays?season&seasonType&weekSlug&gameId` → play list (playId, sequence, gameId numeric + fapiGameId, description). **No video ids.**
2. `GET pro.nfl.com/api/secured/videos/coaches?gameId&playId` → per-play All-22 asset ids (`mcpID`). (Shape not fully confirmed — 401'd on replay.)
3. `POST api.nfl.com/play/v1/asset/{mcpID}` with body `{asset:{videoView:"sideline"|"endzone", mcpID, title, ...}, deviceInfo(base64), device, videoId, ...}` → response JSON `{accessUrl, init, metadata, source:"lura"}`. **`accessUrl` = HLS master .m3u8** on `dcs-vod.mp.lura.live` (Anvato/Lura). Sideline & endzone are separate mcpIDs (e.g. first kickoff: sideline 2322980, endzone 2322999).
4. Fetch accessUrl → variant `prog.m3u8` → segments. No DRM observed; plain HLS.

**Auth reality (the load-bearing gotcha):**
- Bearer JWT lives at `localStorage["keystore.token"].accessToken` (~1h exp, has refreshToken + clientId/clientKey). Minted/refreshed via `api.nfl.com/identity/v3/token`; user login via OIDC `api.nfl.com/accounts/v1/auth/oidc/*`.
- The `/secured/*` endpoints (plays, coaches) are **cookie-bootstrap-bound + rotate**: replaying with the stored bearer returns 200 only in a short window right after page load, then 401s within ~1-2 min even though token not expired (811s left). Do NOT reimplement NFL auth.
- `api.nfl.com/play/v1/asset/{mcpID}` IS replayable in-page (got 200 by reusing captured headers+body). `{}` body → 403 "missing deviceId" (deviceId comes from the base64 `deviceInfo` field, not a header).
- **accessUrl is self-signed** (`anvauth` token, TTL ≈ 17 min: te−t ≈ 1032s). Downloads with plain yt-dlp/ffmpeg, **no NFL auth**. => split: browser mints accessUrl, yt-dlp downloads.

**Approach = piggyback the logged-in browser, intercept `api.nfl.com/play/v1/asset/*` responses, yt-dlp each accessUrl immediately.** Scripts written: `scripts/06_download_all22.py` (Playwright over CDP, --manual harvest+download), `scripts/06_harvest_console_snippet.js` (paste-in interceptor → `copy(window.__all22dump())`), `scripts/06_download_from_json.py`. Env has ffmpeg 8.1.2, yt-dlp 2026.03.17 (`python -m yt_dlp`), playwright importable.

**NOT yet done:** end-to-end download not run (needs user to relaunch Chrome with `--remote-debugging-port=9222`); coaches response shape unconfirmed; play-row DOM selector for auto-stepping unpinned (rows virtualized) — manual stepping used instead.
