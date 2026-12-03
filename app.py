"""Online version (Vercel): paste one YouTube link, the MP3 downloads in your browser.

Vercel loads the `app` WSGI callable from this file. Downloads need a password:
set APP_PASSWORD in Vercel -> Settings -> Environment Variables, then redeploy.
Without it every download is refused, so the site is never open to everyone.

The song is streamed from YouTube to the browser as it arrives (Vercel caps
non-streamed responses at 4.5 MB). One song per request: Vercel stops a request
after 300 s, too short for whole playlists. For playlists and the folder picker,
run the local version on your PC: python local.py

Try it locally:  APP_PASSWORD=test .venv/bin/python app.py   (http://127.0.0.1:8000)
"""
import hmac
import html
import os
from pathlib import Path
from string import Template
from urllib.parse import parse_qs, quote

import youtube

WEB_DIR = Path(__file__).resolve().parent / "web"
MAX_BODY = 10_000
TEXT = "text/plain; charset=utf-8"


def app(environ, start_response):
    method, path = environ["REQUEST_METHOD"], environ.get("PATH_INFO") or "/"
    if path == "/style.css" and method == "GET":
        return respond(start_response, "200 OK", (WEB_DIR / "style.css").read_text(encoding="utf-8"),
                       "text/css; charset=utf-8")
    if path != "/":
        return respond(start_response, "404 Not Found", "Not found", TEXT)
    if method == "GET":
        return page(start_response, "200 OK")
    if method != "POST":
        return respond(start_response, "405 Method Not Allowed", "Method not allowed", TEXT)

    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        length = -1
    if not 0 <= length <= MAX_BODY:
        return respond(start_response, "400 Bad Request", "Bad request", TEXT)
    form = parse_qs(environ["wsgi.input"].read(length).decode("utf-8", "replace"))
    url = form.get("url", [""])[0].strip()
    password = form.get("password", [""])[0]

    expected = os.environ.get("APP_PASSWORD", "")
    if not expected:
        return page(start_response, "503 Service Unavailable", url,
                    "Downloads are off: set APP_PASSWORD in Vercel (Settings → Environment Variables), then redeploy.")
    if not hmac.compare_digest(password.encode(), expected.encode()):
        return page(start_response, "403 Forbidden", url, "Wrong password.")
    if not youtube.is_link(url):
        return page(start_response, "400 Bad Request", url, "Paste a YouTube link.")

    video_url = youtube.extract_watch_video_url(url)  # a song inside a playlist/mix → just that song
    if youtube.is_real_playlist_url(video_url):
        return page(start_response, "400 Bad Request", url,
                    "Playlists don't fit in one online request: paste one song's link, or use the local version.")
    try:
        stream = youtube.audio_stream(video_url)
        if stream.is_sabr:
            raise ValueError("YouTube only offers this video in a format that can't be streamed here.")
        size = stream.filesize
    except Exception as e:  # unavailable video, YouTube blocking the server, ...
        return page(start_response, "502 Bad Gateway", url, f"YouTube refused: {e}")

    # Headers go out before the first byte; if YouTube fails mid-way, the browser
    # sees fewer bytes than Content-Length and marks the download as failed.
    start_response("200 OK", [
        ("Content-Type", "application/octet-stream"),
        ("Content-Length", str(size)),
        ("Content-Disposition", attachment(youtube.mp3_name(stream.default_filename))),
        ("Cache-Control", "no-store"),
    ])
    return stream.iter_chunks()


def attachment(filename):
    # Titles are often non-ASCII (Arabic, emoji): ASCII fallback + UTF-8 name (RFC 6266).
    fallback = filename.encode("ascii", "ignore").decode().replace('"', "").replace("\\", "").strip()
    if fallback in ("", ".mp3"):
        fallback = "audio.mp3"
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename)}"


def page(start_response, status, url="", error=""):
    body = Template((WEB_DIR / "online.html").read_text(encoding="utf-8")).substitute(
        url=html.escape(url, quote=True),
        error=f'<p class="error" role="alert">{html.escape(error)}</p>' if error else "",
    )
    return respond(start_response, status, body)


def respond(start_response, status, body, content_type="text/html; charset=utf-8"):
    data = body.encode("utf-8")
    start_response(status, [
        ("Content-Type", content_type),
        ("Content-Length", str(len(data))),
        ("Cache-Control", "no-store"),
        ("X-Frame-Options", "DENY"),
    ])
    return [data]


if __name__ == "__main__":
    from wsgiref.simple_server import make_server

    print("Online version running at http://127.0.0.1:8000  (Ctrl+C to stop)")
    make_server("127.0.0.1", 8000, app).serve_forever()
