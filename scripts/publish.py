#!/usr/bin/env python3
"""Publish one Reel to Instagram via the official Instagram Graph API, then log it.

Flow: wait until the public video URL is reachable -> create a REELS container
-> poll until Instagram has processed it -> media_publish -> read permalink
-> append to state/posted.json.

Environment (secrets come from GitHub Actions, never from the repo):
  IG_ACCESS_TOKEN   required  Instagram User access token (instagram_business_content_publish)
  IG_USER_ID        optional  Instagram professional account ID; looked up via /me if empty
  IG_API_HOST       optional  graph.instagram.com (Instagram Login, default) or graph.facebook.com
  IG_API_VERSION    optional  default v26.0
  PAGE_URL          required  GitHub Pages base URL (from actions/deploy-pages)
  VIDEO_FILE        required  file name of the MP4 on that site
  EPISODE_STEM      required  e.g. ep02 (used for the caption and the log)
  IG_API_BASE       tests only: full base URL override, e.g. http://127.0.0.1:8765
"""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state" / "posted.json"
DEFAULT_CAPTION = ("New HerDay episode. Period cramps, explained.\n\n"
                   "Less pain. Better mood. More you.\n"
                   "Not medical advice. Severe pain? See a doctor.\n\n"
                   "#HerDay #periodcramps #periodcare #menstrualhealth #womenshealth #periodpositive")

POLL_EVERY, POLL_MAX = 10, 90          # up to 15 minutes of processing
URL_WAIT_EVERY, URL_WAIT_MAX = 10, 30  # up to 5 minutes for Pages to go live


def env(name, default=None, required=False):
    v = os.environ.get(name, "").strip() or default
    if required and not v:
        sys.exit(f"Missing required environment variable: {name}")
    return v


TOKEN = env("IG_ACCESS_TOKEN", required=True)
HOST = env("IG_API_HOST", "graph.instagram.com")
VERSION = env("IG_API_VERSION", "v26.0")
BASE = env("IG_API_BASE", f"https://{HOST}/{VERSION}").rstrip("/")


def call(method, path, params=None):
    params = dict(params or {}, access_token=TOKEN)
    data = urllib.parse.urlencode(params).encode()
    url = f"{BASE}/{path.lstrip('/')}"
    if method == "GET":
        req = urllib.request.Request(f"{url}?{data.decode()}", method="GET")
    else:
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace").replace(TOKEN, "***")
            if e.code >= 500 and attempt < 2:
                time.sleep(5 * (attempt + 1)); continue
            sys.exit(f"Instagram API error {e.code} on {method} /{path}: {body}")
        except urllib.error.URLError as e:
            if attempt < 2:
                time.sleep(5 * (attempt + 1)); continue
            sys.exit(f"Network error on {method} /{path}: {e.reason}")


def wait_for_url(url):
    for _ in range(URL_WAIT_MAX):
        try:
            req = urllib.request.Request(url, method="HEAD")
            with urllib.request.urlopen(req, timeout=30) as r:
                ctype = r.headers.get("Content-Type", "")
                if r.status == 200:
                    print(f"Video is live ({ctype}): {url}")
                    return
        except (urllib.error.HTTPError, urllib.error.URLError):
            pass
        time.sleep(URL_WAIT_EVERY)
    sys.exit(f"Video URL never became reachable: {url}")


def caption_for(stem):
    p = ROOT / "episodes" / f"{stem}.caption.txt"
    text = p.read_text(encoding="utf-8").strip() if p.exists() else DEFAULT_CAPTION
    return text[:2200]  # Instagram caption limit


def main():
    video_url = env("PAGE_URL", required=True).rstrip("/") + "/" + env("VIDEO_FILE", required=True)
    stem = env("EPISODE_STEM", required=True)

    user_id = env("IG_USER_ID")
    if not user_id:
        me = call("GET", "me", {"fields": "user_id,username"})
        user_id = str(me.get("user_id") or me.get("id") or "")
        if not user_id:
            sys.exit(f"Could not find the Instagram account ID from /me: {me}")
        print(f"Posting as @{me.get('username', '?')} (id {user_id})")

    wait_for_url(video_url)

    container = call("POST", f"{user_id}/media", {
        "media_type": "REELS", "video_url": video_url,
        "caption": caption_for(stem), "share_to_feed": "true",
    })
    cid = container.get("id")
    if not cid:
        sys.exit(f"No container id returned: {container}")
    print(f"Container {cid} created, waiting for Instagram to process the video...")

    for i in range(POLL_MAX):
        st = call("GET", cid, {"fields": "status_code,status"})
        code = st.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            sys.exit(f"Instagram could not process the video: {st}")
        time.sleep(POLL_EVERY)
    else:
        sys.exit("Timed out waiting for Instagram to process the video")

    pub = call("POST", f"{user_id}/media_publish", {"creation_id": cid})
    media_id = pub.get("id")
    if not media_id:
        sys.exit(f"Publish returned no media id: {pub}")
    info = call("GET", media_id, {"fields": "permalink"})
    permalink = info.get("permalink", "")
    print(f"Published {stem}: {permalink or media_id}")

    rows = json.loads(STATE.read_text(encoding="utf-8") or "[]") if STATE.exists() else []
    rows.append({"episode": stem, "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "media_id": media_id, "permalink": permalink})
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")

    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"permalink={permalink}\n")


if __name__ == "__main__":
    main()
