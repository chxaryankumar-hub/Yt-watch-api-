import json
import os
import urllib.error
import urllib.parse
import urllib.request
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

app = FastAPI(title="CHX Music API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Fallback ke taur par wahi key jo tumne chat mein di thi;
# baad mein isko hata kar sirf Vercel Env Var (YT_API_KEY) use karna.
DEFAULT_YT_API_KEY = "AIzaSyDkiU1gEV-xirnhjUlIiGo1Ms3koYFjoLU"
YT_API_KEY = (os.getenv("YT_API_KEY") or DEFAULT_YT_API_KEY).strip()

AUTH_EMAIL = os.getenv("APP_LOGIN_EMAIL", "chxfirebase@gmail.com").strip()
AUTH_PASSWORD = os.getenv("APP_LOGIN_PASSWORD", "CHXARYAN").strip()


class LoginPayload(BaseModel):
    email: str
    password: str


@app.get("/")
def root():
    return {
        "ok": True,
        "service": "chx-music-api",
        "has_yt_api_key": bool(YT_API_KEY),
    }


@app.post("/login")
def login(payload: LoginPayload):
    if payload.email == AUTH_EMAIL and payload.password == AUTH_PASSWORD:
        return {"ok": True, "token": "chx-session-ok"}
    return JSONResponse(status_code=401, content={"ok": False, "error": "Invalid credentials"})


@app.get("/search")
def search_videos(
    q: str = Query(..., min_length=1),
    max_results: int = Query(15, ge=1, le=30),
):
    if not YT_API_KEY:
        return JSONResponse(
            status_code=500,
            content={"error": "YT_API_KEY missing", "items": []},
        )

    params = urllib.parse.urlencode(
        {
            "part": "snippet",
            "q": q,
            "type": "video",
            "maxResults": max_results,
            "key": YT_API_KEY,
        }
    )
    url = f"https://www.googleapis.com/youtube/v3/search?{params}"

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "CHX-Music-API/1.0"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        items = []
        for entry in data.get("items", []):
            vid = (entry.get("id") or {}).get("videoId")
            snippet = entry.get("snippet") or {}
            if not vid:
                continue

            thumbs = snippet.get("thumbnails") or {}
            thumb_url = (
                (thumbs.get("high") or {}).get("url")
                or (thumbs.get("medium") or {}).get("url")
                or (thumbs.get("default") or {}).get("url")
                or f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
            )

            items.append(
                {
                    "id": vid,
                    "title": snippet.get("title", ""),
                    "description": snippet.get("description", ""),
                    "artist": snippet.get("channelTitle", ""),
                    "published_at": snippet.get("publishedAt", ""),
                    "art": thumb_url,
                    "watch_url": f"https://www.youtube.com/watch?v={vid}",
                    "stream_api": f"/stream?video_id={vid}",
                }
            )

        return {"query": q, "count": len(items), "items": items}

    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        return JSONResponse(
            status_code=e.code,
            content={"error": "YouTube API error", "details": err_body, "items": []},
        )
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e), "items": []})


@app.get("/stream")
def get_stream(video_id: str = Query(..., min_length=3)):
    watch_url = f"https://www.youtube.com/watch?v={video_id}"
    cookie_path = os.getenv("YTDLP_COOKIES_FILE", "").strip()

    try:
        import yt_dlp

        ydl_opts = {
            "format": "bestaudio[ext=m4a]/bestaudio/best",
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
        }
        if cookie_path and os.path.exists(cookie_path):
            ydl_opts["cookiefile"] = cookie_path

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(watch_url, download=False)
            stream_url = info.get("url")
            if not stream_url and info.get("formats"):
                for fmt in reversed(info["formats"]):
                    if fmt.get("url") and fmt.get("acodec") != "none":
                        stream_url = fmt["url"]
                        break

            if stream_url:
                return {
                    "id": video_id,
                    "title": info.get("title"),
                    "artist": info.get("uploader") or info.get("channel"),
                    "watch_url": watch_url,
                    "stream_url": stream_url,
                }
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={
                "error": "Direct stream blocked or unavailable on Vercel",
                "reason": str(e),
                "id": video_id,
                "watch_url": watch_url,
                "stream_url": None,
            },
        )

    return JSONResponse(
        status_code=404,
        content={
            "error": "Stream URL not found",
            "id": video_id,
            "watch_url": watch_url,
            "stream_url": None,
        },
    )
