"""Local web UI for youtube.py: pick a download folder, paste links, download.

Run:  .venv/bin/python app.py   (then open http://127.0.0.1:8000)

Pages are plain HTML + CSS (web/), no JavaScript. Downloads run one job at a
time in a background thread; the progress panel refreshes itself while busy.
"""
import html
import queue
import threading
import time
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from string import Template
from urllib.parse import parse_qs, quote, urlparse

import youtube

HOST, PORT = "127.0.0.1", 8000
ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
DEFAULT_DIR = (BASE_DIR / youtube.OUTPUT_FOLDER).resolve()
MAX_BODY = 1_000_000


class Status:
    """Download progress, shared by the worker thread and the request threads."""

    def __init__(self):
        self.lock = threading.Lock()
        self.log = deque(maxlen=300)
        self.pending = 0  # jobs queued or running
        self.title = None
        self.percent = 0

    def add(self, message):
        with self.lock:
            self.log.append(f"{time.strftime('%H:%M:%S')}  {message}")

    def progress(self, stream, chunk, bytes_remaining):
        size = stream.filesize or 0
        with self.lock:
            self.title = stream.title
            self.percent = int(100 * (size - bytes_remaining) / size) if size else 0

    def snapshot(self):
        with self.lock:
            return list(self.log), self.pending, self.title, self.percent


status = Status()
jobs = queue.Queue()


def worker():
    while True:
        urls, folder = jobs.get()
        status.add(f"Starting {len(urls)} link(s) → {folder}")
        try:
            youtube.download_all(urls, folder, status.progress, status.add)
        except Exception as e:
            status.add(f"❌ {e}")
        with status.lock:
            status.pending -= 1
            status.title = None


def enqueue(urls, folder):
    with status.lock:
        status.pending += 1
    jobs.put((urls, folder))
    status.add(f"Queued {len(urls)} link(s)")


# ---------- rendering ----------

def esc(value):
    return html.escape(str(value), quote=True)


def template(name, **values):
    return Template((WEB_DIR / name).read_text(encoding="utf-8")).substitute(values)


def resolve_dir(raw):
    raw = raw.strip()
    return (BASE_DIR / Path(raw).expanduser()).resolve() if raw else DEFAULT_DIR


def folder_button(path, label, cls):
    return f'<button type="submit" class="{cls}" name="open" value="{esc(path)}">{esc(label)}</button>'


def render_page(folder, urls="", error=""):
    home = Path.home()
    places = [("Home", home), ("Music", home / "Music"), ("Downloads", home / "Downloads"),
              ("Project downloads", DEFAULT_DIR.parent)]
    places_html = "".join(folder_button(p, label, "place") for label, p in places if p.is_dir())

    buttons = []
    if folder.parent != folder:
        buttons.append(folder_button(folder.parent, "..", "folder up"))
    note = ""
    try:
        subdirs = sorted((p for p in folder.iterdir() if p.is_dir() and not p.name.startswith(".")),
                         key=lambda p: p.name.lower())
        buttons += [folder_button(p, p.name, "folder") for p in subdirs]
    except FileNotFoundError:
        note = "This folder doesn't exist yet. It will be created when you download."
    except NotADirectoryError:
        note = "This path is a file, not a folder."
    except PermissionError:
        note = "You don't have permission to open this folder."

    return template(
        "index.html",
        error=f'<p class="error" role="alert">{esc(error)}</p>' if error else "",
        dir=esc(folder),
        dir_name=esc(folder.name or folder),
        places=places_html,
        folders="".join(buttons),
        note=f'<p class="note">{esc(note)}</p>' if note else "",
        urls=esc(urls),
    )


def render_status():
    log, pending, title, percent = status.snapshot()
    if pending:
        state = f"Downloading <strong>{esc(title)}</strong>" if title else "Starting…"
        if pending > 1:
            state += f" · {pending - 1} more job(s) waiting"
        progress = f'<progress max="100" value="{percent}"></progress><span class="pct">{percent}%</span>'
        refresh = '<meta http-equiv="refresh" content="2">'
    else:
        state, progress, refresh = "Idle. Paste links and press Download.", "", ""
    lines = "".join(f"<li>{esc(line)}</li>" for line in reversed(log))
    return template("status.html", refresh=refresh, state=state, progress=progress,
                    log=lines or '<li class="empty">Nothing downloaded yet.</li>')


def is_link(text):
    parsed = urlparse(text)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


# ---------- HTTP ----------

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if not self.allowed():
            return
        url = urlparse(self.path)
        if url.path == "/":
            folder = resolve_dir(parse_qs(url.query).get("dir", [""])[0])
            self.send(200, render_page(folder))
        elif url.path == "/status":
            self.send(200, render_status())
        elif url.path == "/style.css":
            self.send(200, (WEB_DIR / "style.css").read_text(encoding="utf-8"), "text/css; charset=utf-8")
        else:
            self.send(404, "Not found", "text/plain; charset=utf-8")

    def do_POST(self):
        if not self.allowed(post=True):
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if not 0 <= length <= MAX_BODY:
            self.send(400, "Bad request", "text/plain; charset=utf-8")
            return
        form = parse_qs(self.rfile.read(length).decode("utf-8", "replace"))

        def field(name):
            return form.get(name, [""])[0]

        # A clicked folder button ("open") wins over the typed path ("dir").
        folder = resolve_dir(field("open") or field("dir"))
        text = field("urls")
        path = urlparse(self.path).path
        if path == "/":
            self.send(200, render_page(folder, text))
        elif path == "/download":
            self.start_download(folder, text)
        else:
            self.send(404, "Not found", "text/plain; charset=utf-8")

    def start_download(self, folder, text):
        urls = [line.strip() for line in text.splitlines() if line.strip()]
        bad = [u for u in urls if not is_link(u)]
        error = ""
        if not urls:
            error = "Paste at least one YouTube link."
        elif bad:
            error = f"This line is not a link: {bad[0]}"
        else:
            try:
                folder.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                error = f"Can't use this folder: {e.strerror or e}"
        if error:
            self.send(400, render_page(folder, text, error))
            return
        enqueue(urls, str(folder))
        self.send_response(303)
        self.send_header("Location", "/?dir=" + quote(str(folder)))
        self.end_headers()

    def allowed(self, post=False):
        # Only this machine's browser, on this page: blocks other websites from
        # posting here (CSRF) or reaching it through a rebound DNS name.
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        ok = host in ALLOWED_HOSTS and (not post or origin in (None, f"http://{host}"))
        if not ok:
            self.send(403, "Forbidden", "text/plain; charset=utf-8")
        return ok

    def send(self, code, body, content_type="text/html; charset=utf-8"):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.end_headers()
        self.wfile.write(data)

    def log_request(self, code="-", size="-"):
        pass  # the progress panel polls every 2 s; keep the terminal quiet


def main():
    threading.Thread(target=worker, daemon=True).start()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    url = f"http://{HOST}:{PORT}/"
    print(f"YouTube → MP3 running at {url}  (Ctrl+C to stop)")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
