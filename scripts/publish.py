"""RETAINED publisher.
Publishes posts from posts/<id>/post.json to Instagram via the official Graph API.
A post is published only when post.json has "approved": true, "status": "scheduled"
and publish_at (UTC, ISO 8601) is in the past. Approval is set only after the
founder writes "schvaľujem" in chat.
"""
import json, os, sys, time, glob, datetime, urllib.request, urllib.parse

API = "https://graph.facebook.com/v21.0"
TOKEN = os.environ.get("IG_TOKEN", "")
IG = os.environ.get("IG_USER_ID", "")
BASE = os.environ.get("MEDIA_BASE", "")  # public URL prefix of this repo's files
MODE = sys.argv[1] if len(sys.argv) > 1 else "publish"

def call(method, path, **params):
    params["access_token"] = TOKEN
    data = urllib.parse.urlencode(params).encode()
    url = f"{API}/{path}"
    if method == "GET":
        req = urllib.request.Request(url + "?" + data.decode())
    else:
        req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        raise SystemExit(f"API error {e.code} on {path}: {body}")

def wait_ready(cid, label):
    for _ in range(60):
        s = call("GET", cid, fields="status_code,status")
        code = s.get("status_code")
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise SystemExit(f"{label}: container {code}: {s.get('status')}")
        time.sleep(10)
    raise SystemExit(f"{label}: container not ready in time")

def item(url, carousel=True):
    p = {"is_carousel_item": "true"} if carousel else {}
    if url.lower().endswith(".mp4"):
        p.update(media_type="VIDEO" if carousel else "REELS", video_url=url)
    else:
        p.update(image_url=url)
    return p

def publish(folder, meta):
    files = meta["files"]
    url = lambda f: f"{BASE}/posts/{os.path.basename(folder)}/{f}"
    if meta["type"] == "carousel":
        kids = []
        for f in files:
            c = call("POST", f"{IG}/media", **item(url(f)))["id"]
            wait_ready(c, f)
            kids.append(c)
        cid = call("POST", f"{IG}/media", media_type="CAROUSEL", children=",".join(kids), caption=meta["caption"])["id"]
    elif meta["type"] == "reel":
        p = dict(media_type="REELS", video_url=url(files[0]), caption=meta["caption"], share_to_feed="true")
        if meta.get("cover"):
            p["cover_url"] = url(meta["cover"])
        cid = call("POST", f"{IG}/media", **p)["id"]
    else:
        raise SystemExit("unknown type")
    wait_ready(cid, "post")
    res = call("POST", f"{IG}/media_publish", creation_id=cid)
    return res["id"]

def safe(path, **params):
    try:
        return call("GET", path, **params)
    except SystemExit as e:
        return {"error": str(e)[:200]}

def insights():
    me = call("GET", IG, fields="username,followers_count,follows_count,media_count")
    print(f"Account @{me.get('username')}: {me.get('followers_count')} followers, {me.get('media_count')} posts")
    media = call("GET", f"{IG}/media", fields="id,caption,timestamp,media_type,like_count,comments_count,permalink", limit=25).get("data", [])
    metrics = ["views", "reach", "saved", "shares", "likes", "comments", "total_interactions", "profile_visits", "follows"]
    for m in media:
        vals = {}
        for k in metrics:
            r = safe(f"{m['id']}/insights", metric=k)
            d = r.get("data")
            if d:
                v = d[0].get("values", [{}])[0].get("value", d[0].get("total_value", {}).get("value"))
                vals[k] = v
        title = (m.get("caption") or "").split("\n")[0][:60]
        print(f"\nPOST {m['timestamp'][:16]} {m['media_type']} | {title}")
        print("  ", json.dumps(vals))
    for k in ["reach", "views", "profile_views", "follows_and_unfollows", "accounts_engaged"]:
        r = safe(f"{IG}/insights", metric=k, period="day", metric_type="total_value")
        d = r.get("data")
        print(f"ACCOUNT {k} (last day):", d[0].get("total_value", {}).get("value") if d else r.get("error"))

def main():
    if not TOKEN or not IG:
        raise SystemExit("Missing IG_TOKEN or IG_USER_ID secret.")
    if MODE == "insights":
        insights()
        return
    if MODE == "check":
        me = call("GET", IG, fields="username,media_count")
        lim = call("GET", f"{IG}/content_publishing_limit", fields="quota_usage,config")
        print("Connected:", me.get("username"), "| posts:", me.get("media_count"), "| limit:", json.dumps(lim))
        try:
            code = urllib.request.urlopen(f"{BASE}/README.md", timeout=20).status
        except Exception as e:
            code = str(e)
        print("Media hosting (GitHub Pages):", BASE, "->", code)
        return
    now = datetime.datetime.now(datetime.timezone.utc)
    changed = False
    for pj in sorted(glob.glob("posts/*/post.json")):
        folder = os.path.dirname(pj)
        meta = json.load(open(pj))
        if not meta.get("approved") or meta.get("status") != "scheduled":
            continue
        when = datetime.datetime.fromisoformat(meta["publish_at"].replace("Z", "+00:00"))
        if when > now:
            continue
        print("Publishing", folder)
        mid = publish(folder, meta)
        meta.update(status="published", media_id=mid, published_at=now.isoformat())
        json.dump(meta, open(pj, "w"), ensure_ascii=False, indent=2)
        changed = True
        print("Published", folder, mid)
    print("changes" if changed else "nothing due")

if __name__ == "__main__":
    main()
