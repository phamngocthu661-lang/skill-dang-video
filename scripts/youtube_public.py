"""Read public YouTube data on explicit request only. No browser, OAuth or cookies."""

import contextlib
import http.client
import json
import os
import re
import time
from datetime import datetime, timedelta
from urllib.parse import urlencode

import store as st

HOST = "www.googleapis.com"
COOLDOWN = 300
GAP = 1.1
CHANNEL_GAP = 5
MAX_CALLS = 240
NO_KEY = (
    "Chưa có YOUTUBE_API_KEY. Cần khóa YouTube Data API v3 để lấy số liệu công khai."
)
VID = re.compile(r"[A-Za-z0-9_-]{11}")


def api_key():
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key and os.name == "nt":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                key = str(winreg.QueryValueEx(k, "YOUTUBE_API_KEY")[0]).strip()
        except OSError:
            pass
    return key


class ApiFailure(Exception):
    def __init__(self, message, stop=False):
        super().__init__(message)
        self.stop = stop


class Client:
    def __init__(self, key):
        self.key = key
        self.calls = 0

    def get(self, method, **params):
        if self.calls >= MAX_CALLS:
            raise ApiFailure(
                "Chạm giới hạn an toàn của lượt kiểm tra. Dữ liệu cũ được giữ nguyên.",
                True,
            )
        if self.calls:
            time.sleep(GAP)
        self.calls += 1
        conn = http.client.HTTPSConnection(HOST, timeout=18)
        try:
            conn.request(
                "GET",
                "/youtube/v3/" + method + "?" + urlencode(params),
                headers={"X-Goog-Api-Key": self.key, "Accept": "application/json"},
            )
            res = conn.getresponse()
            if res.status != 200:
                if res.status in (401, 403, 429, 400):
                    raise ApiFailure(
                        f"YouTube API trả HTTP {res.status}. Kiểm tra khóa, quyền API và hạn mức.",
                        True,
                    )
                raise ApiFailure(
                    f"YouTube API trả HTTP {res.status}.", res.status >= 500
                )
            doc = json.loads(res.read(6000001))
            if not isinstance(doc, dict) or not isinstance(doc.get("items"), list):
                raise ApiFailure("Phản hồi YouTube không đầy đủ.")
            return doc
        except (OSError, http.client.HTTPException):
            raise ApiFailure(
                "Chưa kết nối được YouTube Data API. Vui lòng thử lại sau.", True
            ) from None
        finally:
            conn.close()


def number(value):
    return int(value) if str(value).isascii() and str(value).isdigit() else None


def render_video(v):
    s = v["snippet"]
    counts = v.get("statistics", {})
    published = None
    if s.get("publishedAt"):
        published = (
            datetime.fromisoformat(s["publishedAt"].replace("Z", "+00:00"))
            .astimezone(st.ICT)
            .isoformat(timespec="seconds")
        )
    return dict(
        vid=v["id"],
        status="public",
        title=s["title"],
        published_at=published,
        duration=v.get("contentDetails", {}).get("duration"),
        views=number(counts.get("viewCount")),
        likes=number(counts.get("likeCount")),
        comments=number(counts.get("commentCount")),
    )


def collect(client, cid):
    if not re.fullmatch(r"UC[\w-]{22}", cid, flags=re.ASCII):
        raise ApiFailure("ID kênh không hợp lệ.")
    result = client.get(
        "channels",
        id=cid,
        part="snippet,statistics,contentDetails,brandingSettings",
        fields="items(id,snippet(title,customUrl,description,publishedAt,thumbnails),brandingSettings/image/bannerExternalUrl,statistics,contentDetails/relatedPlaylists/uploads)",
    )
    channel = next((v for v in result["items"] if v["id"] == cid), None)
    if not channel:
        raise ApiFailure("Không tìm thấy dữ liệu công khai cho ID kênh.")
    s = channel["snippet"]
    stats = channel["statistics"]
    hidden = stats.get("hiddenSubscriberCount", False)
    summary = dict(
        title=s["title"],
        avatar=s.get("thumbnails", {}).get("high", {}).get("url"),
        banner=channel.get("brandingSettings", {})
        .get("image", {})
        .get("bannerExternalUrl"),
        handle=s.get("customUrl"),
        description=s.get("description", ""),
        created=s.get("publishedAt"),
        subscribers=None if hidden else number(stats.get("subscriberCount")),
        hidden=hidden,
        views=number(stats.get("viewCount")),
        video_count=number(stats.get("videoCount")),
    )
    playlist = channel["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = {}
    tokens = set()
    token = ""
    while True:
        if token in tokens:
            raise ApiFailure("YouTube trả lại cùng một trang. Dừng để tránh lặp.")
        tokens.add(token)
        page = client.get(
            "playlistItems",
            playlistId=playlist,
            part="contentDetails",
            maxResults=50,
            fields="nextPageToken,items(contentDetails/videoId)",
            **({"pageToken": token} if token else {}),
        )
        for row in page["items"]:
            vid = row["contentDetails"]["videoId"]
            if VID.fullmatch(vid):
                ids[vid] = None
        token = page.get("nextPageToken")
        if not token:
            break
    # Only IDs returned by the public uploads list leave this machine.
    order = list(ids)
    for i in range(0, len(order), 50):
        batch = order[i : i + 50]
        reply = client.get(
            "videos",
            id=",".join(batch),
            part="snippet,statistics,status,contentDetails",
            fields="items(id,snippet(channelId,title,publishedAt),statistics(viewCount,likeCount,commentCount),status/privacyStatus,contentDetails/duration)",
        )
        for v in reply["items"]:
            if (
                v["id"] in batch
                and v["snippet"]["channelId"] == cid
                and v["status"]["privacyStatus"] == "public"
            ):
                ids[v["id"]] = render_video(v)
    videos = [x or dict(vid=k, status="unknown") for k, x in ids.items()]
    summary["returned"] = sum(x["status"] == "public" for x in videos)
    return summary, videos


def expire_cache():
    """Drop expired YouTube data locally, without requesting a refresh."""
    limit = (st.now() - timedelta(days=30)).isoformat(timespec="seconds")
    if not st.rows("SELECT 1 FROM yt_cache WHERE checked<=? LIMIT 1", limit):
        return
    with contextlib.closing(st.db()) as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute(
            "DELETE FROM yt_public_dates WHERE channel IN (SELECT channel FROM yt_cache WHERE checked<=?)",
            (limit,),
        )
        c.execute("DELETE FROM yt_cache WHERE checked<=?", (limit,))
        c.commit()


def cached(cid, details=False):
    cols = "*" if details else "checked,summary"
    old = st.rows("SELECT " + cols + " FROM yt_cache WHERE channel=?", cid)
    tries = st.rows("SELECT * FROM yt_attempts WHERE channel=?", cid)
    last = tries[0] if tries else {}
    result = dict(
        checked=old[0]["checked"] if old else None,
        attempted=last.get("attempted"),
        error=last.get("error", ""),
        summary=json.loads(old[0]["summary"]) if old else None,
    )
    if details:
        result["videos"] = json.loads(old[0]["videos"]) if old else []
    return result


def save(cid, summary, videos):
    at = st.stamp()
    with contextlib.closing(st.db()) as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute(
            "INSERT OR REPLACE INTO yt_cache VALUES(?,?,?,?)",
            (
                cid,
                at,
                json.dumps(summary, ensure_ascii=False),
                json.dumps(videos, ensure_ascii=False),
            ),
        )
        c.execute("INSERT OR REPLACE INTO yt_attempts VALUES(?,?,?)", (cid, at, ""))
        c.execute("DELETE FROM yt_public_dates WHERE channel=?", (cid,))
        c.executemany(
            "INSERT INTO yt_public_dates VALUES(?,?,?)",
            [
                (cid, x["vid"], x["published_at"])
                for x in videos
                if x["status"] == "public" and x.get("published_at")
            ],
        )
        c.commit()


def recent(at):
    return bool(
        at and (st.now() - datetime.fromisoformat(at)).total_seconds() < COOLDOWN
    )


def report(alias=None, cache_only=False):
    if alias:
        links = st.rows(
            "SELECT alias,channel FROM links WHERE alias=? AND active=1", alias
        )
    else:
        links = st.rows("SELECT alias,channel FROM links WHERE active=1 ORDER BY alias")
    st.need(links, "Không tìm thấy kênh cần kiểm tra")
    results = []
    with st.lock("public_stats"):
        expire_cache()
        key = "" if cache_only else api_key()
        client = Client(key)
        halted = ""
        failure = st.get("yt_delay", {})
        if failure and recent(failure.get("at")):
            halted = failure.get("error", "")
        for l in links:
            cid = l["channel"]
            prev = cached(cid)
            error = ""
            source = "cache"
            if cache_only:
                pass
            elif not key:
                error = NO_KEY
            elif recent(prev["attempted"]) and prev["error"] != NO_KEY:
                source = "cooldown"
            elif halted:
                source = "skipped"
                error = halted
            else:
                source = "api"
                if client.calls:
                    time.sleep(CHANNEL_GAP)
                try:
                    save(cid, *collect(client, cid))
                except ApiFailure as e:
                    error = str(e)
                    if e.stop:
                        halted = error
                        st.put("yt_delay", {"at": st.stamp(), "error": error})
                except (
                    KeyError,
                    IndexError,
                    AttributeError,
                    ValueError,
                    TypeError,
                    OverflowError,
                ):
                    error = "Thiếu trường dữ liệu YouTube. Đã giữ bản lưu trước."
            if error:
                st.run(
                    "INSERT OR REPLACE INTO yt_attempts VALUES(?,?,?)",
                    cid,
                    st.stamp(),
                    error,
                )
            out = cached(cid, details=True)
            if error:
                out["error"] = error
            if out["error"]:
                source = "error" if source != "skipped" else source
            out.update(alias=l["alias"], source=source)
            results.append(out)
    if not cache_only:
        st.log(
            f"YouTube công khai · {len(links)} kênh · {client.calls} yêu cầu · {sum(bool(x['error']) for x in results)} lỗi"
        )
    return dict(
        channels=results,
        requests=client.calls,
        complete=all(x["checked"] and not x["error"] for x in results),
    )


if __name__ == "__main__":
    from cli import main

    main("youtube_public")
