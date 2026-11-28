"""
Grabbr - a local video & audio downloader.
Runs on your own computer at http://localhost:8765
Supports YouTube, TikTok, Instagram, X/Twitter, Facebook, Snapchat and 1000+ other sites via yt-dlp.
"""
import hashlib
import hmac
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from pathlib import Path

from flask import Flask, jsonify, make_response, redirect, request, send_file, send_from_directory

import yt_dlp

APP_DIR = Path(__file__).resolve().parent
TEMP_DIR = APP_DIR / ".tmp"
SETTINGS_FILE = APP_DIR / "settings.json"
HISTORY_FILE = APP_DIR / "history.json"
PORT = int(os.environ.get("PORT") or os.environ.get("GRABBR_PORT") or "8765")

# ---- Online (hosted) mode: set GRABBR_HOSTED=1 on a server ----
HOSTED = os.environ.get("GRABBR_HOSTED") == "1"
ACCESS_PASSWORD = os.environ.get("ACCESS_PASSWORD", "")          # protects your server from strangers
MAX_HEIGHT = int(os.environ.get("MAX_HEIGHT", "1080" if HOSTED else "0") or 0)  # 0 = no limit
KEEP_MINUTES = int(os.environ.get("KEEP_MINUTES", "30"))          # hosted files are deleted after this
MAX_PARALLEL = int(os.environ.get("MAX_PARALLEL", "2" if HOSTED else "4"))
COOKIES_FILE = None
if os.environ.get("COOKIES_TXT"):                                  # optional: paste a cookies.txt into this env var
    COOKIES_FILE = APP_DIR / ".cookies.txt"
    COOKIES_FILE.write_text(os.environ["COOKIES_TXT"], encoding="utf-8")
slots = threading.Semaphore(MAX_PARALLEL)
TEMP_DIR.mkdir(exist_ok=True)

DEFAULT_SETTINGS = {
    "save_dir": str(Path.home() / "Downloads" / "Grabbr"),
    "cookies_browser": "",  # "", "chrome", "edge", "firefox", "brave", "opera", "safari"
}

app = Flask(__name__, static_folder=str(APP_DIR / "static"))
jobs = {}
jobs_lock = threading.Lock()


# ---------------------------------------------------------------- helpers
def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def get_settings():
    if HOSTED:
        return {"save_dir": str(TEMP_DIR / "out"), "cookies_browser": ""}
    s = dict(DEFAULT_SETTINGS)
    s.update(load_json(SETTINGS_FILE, {}))
    return s


def find_ffmpeg():
    if shutil.which("ffmpeg"):
        return None  # yt-dlp finds it on PATH (and ffprobe with it)
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def find_deno():
    try:
        import deno
        return deno.find_deno_bin()
    except Exception:
        return shutil.which("deno")


FFMPEG = find_ffmpeg()
DENO = find_deno()


def detect_platform(url):
    u = url.lower()
    table = [
        ("youtube", ["youtube.com", "youtu.be"]),
        ("tiktok", ["tiktok.com"]),
        ("instagram", ["instagram.com"]),
        ("x", ["twitter.com", "x.com"]),
        ("facebook", ["facebook.com", "fb.watch", "fb.com"]),
        ("snapchat", ["snapchat.com"]),
    ]
    for name, hosts in table:
        if any(h in u for h in hosts):
            return name
    return "other"


def base_opts():
    s = get_settings()
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "windowsfilenames": True,
        "socket_timeout": 30,
        "retries": 5,
        "fragment_retries": 5,
    }
    if FFMPEG:
        opts["ffmpeg_location"] = FFMPEG
    if DENO:
        opts["js_runtimes"] = {"deno": {"path": DENO}}
    if s.get("cookies_browser"):
        opts["cookiesfrombrowser"] = (s["cookies_browser"],)
    if COOKIES_FILE:
        opts["cookiefile"] = str(COOKIES_FILE)
    if HOSTED:
        opts["max_filesize"] = 2 * 1024 ** 3
    return opts


def friendly_error(e):
    msg = str(e)
    for prefix in ("ERROR: ", "[download] "):
        msg = msg.replace(prefix, "")
    msg = msg.split("; please report this issue")[0]
    low = msg.lower()
    if any(k in low for k in ("unable to connect", "timed out", "getaddrinfo", "network is unreachable", "connection reset")):
        return "Couldn't reach the site. Check your internet connection and try again."
    if HOSTED and ("not a bot" in low or "sign in to confirm" in low):
        return ("This site is blocking downloads from the online server (YouTube often does this to cloud servers). "
                "Use the installed version of Grabbr on your computer for this link.")
    if "login" in low or "log in" in low or "cookies" in low or "private" in low or "rate-limit" in low:
        msg += ("\n\nTip: this post may need you to be signed in. Open Settings and pick the browser "
                "where you're logged in to this site, then try again.")
    elif "unsupported url" in low:
        msg = "That link isn't supported. Make sure you copied the full link to the post or video."
    elif "could not copy" in low and "cookie" in low:
        msg += "\n\nTip: close that browser completely and try again, or choose Firefox in Settings."
    return msg.strip()


# ---------------------------------------------------------------- password gate (online mode)
def _token():
    return hmac.new(ACCESS_PASSWORD.encode(), b"grabbr-ok", hashlib.sha256).hexdigest()


@app.before_request
def gate():
    if not ACCESS_PASSWORD or request.path in ("/login", "/healthz"):
        return None
    if hmac.compare_digest(request.cookies.get("grabbr_auth", ""), _token()):
        return None
    if request.path.startswith("/api/"):
        return jsonify(error="Please log in again."), 401
    return redirect("/login")


LOGIN_HTML = """<!DOCTYPE html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Grabbr</title><meta name=color-scheme content="light dark"><style>
:root{--bg:#F5F5F7;--grid:rgba(0,0,0,.055);--halo:rgba(10,114,255,.16);--card:rgba(255,255,255,.75);--fill:rgba(0,0,0,.04);
--border:rgba(0,0,0,.08);--hl:rgba(255,255,255,.95);--text:#1D1D1F;--muted:#6E6E73;--faint:#AEAEB2;--a:10,114,255;--sh:0 20px 50px -20px rgba(0,0,0,.18)}
@media(prefers-color-scheme:dark){:root{--bg:#050507;--grid:rgba(255,255,255,.05);--halo:rgba(40,110,255,.24);--card:rgba(24,24,28,.62);
--fill:rgba(255,255,255,.055);--border:rgba(255,255,255,.085);--hl:rgba(255,255,255,.07);--text:#F5F5F7;--muted:#8E8E93;--faint:#48484A;--a:61,139,255;--sh:0 40px 90px -40px #000}}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;display:grid;place-items:center;padding:20px;background:var(--bg);color:var(--text);
font:15px -apple-system,BlinkMacSystemFont,"Segoe UI Variable Text","Segoe UI",Inter,sans-serif;-webkit-font-smoothing:antialiased}
body:before{content:"";position:fixed;inset:0;z-index:-2;background-image:radial-gradient(var(--grid) 1px,transparent 1.3px);background-size:22px 22px;
-webkit-mask-image:radial-gradient(ellipse 70% 60% at 50% 40%,#000 20%,transparent 75%);mask-image:radial-gradient(ellipse 70% 60% at 50% 40%,#000 20%,transparent 75%)}
body:after{content:"";position:fixed;z-index:-1;top:10%;left:50%;width:800px;height:500px;transform:translateX(-50%);background:radial-gradient(closest-side,var(--halo),transparent)}
form{width:min(380px,100%);padding:34px 28px 28px;text-align:center;background:var(--card);border:1px solid var(--border);border-radius:28px;
-webkit-backdrop-filter:blur(28px);backdrop-filter:blur(28px);box-shadow:var(--sh),inset 0 1px 0 var(--hl)}
.m{width:48px;height:48px;border-radius:14px;margin:0 auto 18px;display:grid;place-items:center;
background:radial-gradient(120% 120% at 50% 130%,#fff 0%,transparent 55%),linear-gradient(135deg,#3B82FF,#CFE2FF);box-shadow:0 8px 24px -8px rgba(var(--a),.8)}
h1{margin:0 0 6px;font-size:24px;font-weight:600;letter-spacing:-.03em}p{color:var(--muted);margin:0 0 24px}
input,button{width:100%;font:inherit;border-radius:999px;height:50px;padding:0 20px}
input{background:var(--fill);border:1px solid transparent;color:inherit;margin-bottom:10px;outline:0}input:focus{border-color:rgba(var(--a),.6)}
input::placeholder{color:var(--faint)}
button{border:1px solid rgba(255,255,255,.65);color:#0A0A0F;font-weight:600;cursor:pointer;
background:radial-gradient(110% 130% at 50% 125%,rgba(255,255,255,.95) 0%,rgba(255,255,255,0) 48%),radial-gradient(70% 140% at 0% 50%,#2A74FF 0%,rgba(42,116,255,0) 72%),linear-gradient(90deg,#5B9BFF,#A8CBFF 55%,#E3EEFF);
box-shadow:0 10px 30px -10px rgba(var(--a),.65),inset 0 1px 0 rgba(255,255,255,.85)}
.e{color:#FF453A;font-size:13.5px;margin:-8px 0 14px}</style></head>
<body><form method=post><div class=m><svg width=22 height=22 viewBox="0 0 24 24" fill=none stroke="#0A0A0F" stroke-width=2.4 stroke-linecap=round stroke-linejoin=round><path d="M12 4v12m0 0-5-5m5 5 5-5M5 20h14"/></svg></div>
<h1>Welcome to Grabbr</h1><p>Enter your password to continue.</p>%ERR%
<input type=password name=password autofocus placeholder="Password"><button>Continue</button></form></body></html>"""


@app.route("/login", methods=["GET", "POST"])
def login():
    if not ACCESS_PASSWORD:
        return redirect("/")
    if request.method == "POST":
        if hmac.compare_digest(request.form.get("password", ""), ACCESS_PASSWORD):
            r = make_response(redirect("/"))
            r.set_cookie("grabbr_auth", _token(), max_age=60 * 60 * 24 * 90, httponly=True, samesite="Lax",
                         secure=request.is_secure or request.headers.get("X-Forwarded-Proto") == "https")
            return r
        return LOGIN_HTML.replace("%ERR%", '<div class="e">Incorrect password. Please try again.</div>'), 401
    return LOGIN_HTML.replace("%ERR%", "")


@app.route("/healthz")
def healthz():
    return "ok"


# ---------------------------------------------------------------- routes
@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/info", methods=["POST"])
def api_info():
    url = (request.json or {}).get("url", "").strip()
    if not url:
        return jsonify(error="Paste a link first."), 400
    try:
        with yt_dlp.YoutubeDL(base_opts()) as ydl:
            info = ydl.extract_info(url, download=False)
        if info.get("_type") == "playlist" and info.get("entries"):
            info = next(e for e in info["entries"] if e)
    except Exception as e:
        return jsonify(error=friendly_error(e)), 400

    formats = info.get("formats") or []
    heights = sorted({f["height"] for f in formats
                      if f.get("height") and f.get("vcodec") not in (None, "none")}, reverse=True)
    if not heights and info.get("height"):
        heights = [info["height"]]
    if MAX_HEIGHT:
        heights = [h for h in heights if h <= MAX_HEIGHT] or heights[-1:]
    # vcodec/acodec of None means "unknown" (e.g. direct file links) -> assume present
    has_video = bool(heights) or not formats or any(f.get("vcodec") != "none" for f in formats)
    has_audio = not formats or any(f.get("acodec") != "none" for f in formats)

    # rough size estimate per quality
    def size_for(h):
        best = None
        for f in formats:
            if f.get("height") == h and f.get("vcodec") not in (None, "none"):
                sz = f.get("filesize") or f.get("filesize_approx")
                if sz and (best is None or sz > best):
                    best = sz
        return best

    return jsonify(
        title=info.get("title") or info.get("description", "")[:80] or "Untitled",
        uploader=info.get("uploader") or info.get("channel") or info.get("uploader_id") or "",
        duration=info.get("duration"),
        thumbnail=info.get("thumbnail"),
        platform=detect_platform(url),
        extractor=info.get("extractor_key", ""),
        heights=heights,
        sizes={str(h): size_for(h) for h in heights},
        has_video=has_video,
        has_audio=has_audio,
        webpage_url=info.get("webpage_url") or url,
    )


@app.route("/api/download", methods=["POST"])
def api_download():
    data = request.json or {}
    url = data.get("url", "").strip()
    kind = data.get("kind", "video")          # video | audio
    quality = str(data.get("quality", "best"))  # height e.g. "1080", "best"; audio: "320","192","128","m4a"
    if not url:
        return jsonify(error="Missing link"), 400
    job_id = uuid.uuid4().hex[:12]
    with jobs_lock:
        jobs[job_id] = {"id": job_id, "status": "starting", "percent": 0, "speed": None, "eta": None,
                        "part": 0, "title": data.get("title", ""), "kind": kind, "quality": quality,
                        "file": None, "error": None, "created": time.time()}
    if MAX_HEIGHT and kind == "video" and (not quality.isdigit() or int(quality) > MAX_HEIGHT):
        quality = str(MAX_HEIGHT)
    threading.Thread(target=run_job, args=(job_id, url, kind, quality), daemon=True).start()
    return jsonify(job_id=job_id)


def run_job(job_id, url, kind, quality):
    job = jobs[job_id]
    work = TEMP_DIR / job_id
    work.mkdir(parents=True, exist_ok=True)

    def hook(d):
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            done = d.get("downloaded_bytes") or 0
            job["status"] = "downloading"
            job["percent"] = round(done * 100 / total, 1) if total else job["percent"]
            job["speed"] = d.get("speed")
            job["eta"] = d.get("eta")
            job["downloaded"] = done
            job["total"] = total
        elif d["status"] == "finished":
            job["part"] += 1
            job["percent"] = 100

    def pp_hook(d):
        if d["status"] == "started":
            job["status"] = "processing"

    opts = base_opts()
    opts.update({
        "outtmpl": str(work / "%(title).90B [%(id)s].%(ext)s"),
        "progress_hooks": [hook],
        "postprocessor_hooks": [pp_hook],
    })

    if kind == "audio":
        if quality == "m4a":
            opts["format"] = "ba[ext=m4a]/ba/b"
            opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "m4a"}]
        else:
            opts["format"] = "ba/b"
            opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3",
                                       "preferredquality": quality if quality in ("320", "192", "128") else "192"}]
        opts["postprocessors"].append({"key": "FFmpegMetadata"})
    else:
        if quality.isdigit():
            # best video at or below the chosen height, prefer mp4/h264 for compatibility
            opts["format_sort"] = [f"res:{quality}", "vcodec:h264", "ext:mp4:m4a"]
        else:
            opts["format_sort"] = ["vcodec:h264", "ext:mp4:m4a"]
        opts["format"] = "bv*+ba/b"
        opts["merge_output_format"] = "mp4"

    job["status"] = "queued"
    slots.acquire()
    try:
        job["status"] = "starting"
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if info.get("_type") == "playlist" and info.get("entries"):
                info = next(e for e in info["entries"] if e)
        produced = [p for p in work.iterdir() if p.is_file() and not p.name.endswith((".part", ".ytdl"))]
        if not produced:
            raise RuntimeError("Download finished but no file was produced.")
        src = max(produced, key=lambda p: p.stat().st_size)

        save_dir = Path(get_settings()["save_dir"]).expanduser()
        save_dir.mkdir(parents=True, exist_ok=True)
        dest = save_dir / src.name
        n = 1
        while dest.exists():
            dest = save_dir / f"{src.stem} ({n}){src.suffix}"
            n += 1
        shutil.move(str(src), dest)
        shutil.rmtree(work, ignore_errors=True)

        job.update(status="done", percent=100, file=str(dest), filename=dest.name,
                   size=dest.stat().st_size, title=info.get("title") or job["title"], finished=time.time())
        if HOSTED:
            return
        hist = load_json(HISTORY_FILE, [])
        hist.insert(0, {"title": job["title"], "file": str(dest), "filename": dest.name, "size": job["size"],
                        "kind": kind, "quality": quality, "platform": detect_platform(url),
                        "url": url, "time": time.time(), "thumbnail": info.get("thumbnail")})
        save_json(HISTORY_FILE, hist[:200])
    except Exception as e:
        shutil.rmtree(work, ignore_errors=True)
        job.update(status="error", error=friendly_error(e))
    finally:
        slots.release()


@app.route("/api/get/<job_id>")
def api_get(job_id):
    """Send a finished job's file to the browser (used by the online version)."""
    job = jobs.get(job_id)
    if not job or job.get("status") != "done" or not Path(job["file"]).is_file():
        return jsonify(error="This file has expired. Download it again."), 404
    return send_file(job["file"], as_attachment=True, download_name=job["filename"])


def janitor():
    """Online mode: delete finished files and old jobs after KEEP_MINUTES."""
    while True:
        time.sleep(60)
        cutoff = time.time() - KEEP_MINUTES * 60
        for jid, job in list(jobs.items()):
            if job["created"] < cutoff and job["status"] in ("done", "error"):
                if job.get("file"):
                    Path(job["file"]).unlink(missing_ok=True)
                jobs.pop(jid, None)
        out = TEMP_DIR / "out"
        if out.exists():
            for f in out.iterdir():
                if f.stat().st_mtime < cutoff:
                    f.unlink(missing_ok=True)


if HOSTED:
    threading.Thread(target=janitor, daemon=True).start()


@app.route("/api/progress/<job_id>")
def api_progress(job_id):
    job = jobs.get(job_id)
    if not job:
        return jsonify(error="Unknown job"), 404
    return jsonify(job)


@app.route("/api/file")
def api_file():
    if HOSTED:
        return jsonify(error="Not available in the online version."), 403
    """Send a downloaded file to the browser (only files inside the save folder)."""
    path = Path(request.args.get("path", "")).resolve()
    save_dir = Path(get_settings()["save_dir"]).expanduser().resolve()
    if save_dir not in path.parents or not path.is_file():
        return jsonify(error="File not found"), 404
    return send_file(path, as_attachment=True, download_name=path.name)


@app.route("/api/history", methods=["GET", "DELETE"])
def api_history():
    if HOSTED:
        return jsonify([])
    if request.method == "DELETE":
        save_json(HISTORY_FILE, [])
        return jsonify(ok=True)
    hist = load_json(HISTORY_FILE, [])
    for h in hist:
        h["exists"] = Path(h["file"]).exists()
    return jsonify(hist)


@app.route("/api/open-folder", methods=["POST"])
def api_open_folder():
    if HOSTED:
        return jsonify(error="Not available in the online version."), 403
    folder = Path(get_settings()["save_dir"]).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    try:
        if sys.platform.startswith("win"):
            os.startfile(folder)  # noqa
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)])
        else:
            subprocess.Popen(["xdg-open", str(folder)])
    except Exception as e:
        return jsonify(error=str(e)), 500
    return jsonify(ok=True)


@app.route("/api/settings", methods=["GET", "POST"])
def api_settings():
    if HOSTED:
        return jsonify(hosted=True, max_height=MAX_HEIGHT, keep_minutes=KEEP_MINUTES)
    if request.method == "POST":
        s = get_settings()
        data = request.json or {}
        if "save_dir" in data and data["save_dir"].strip():
            s["save_dir"] = data["save_dir"].strip()
        if "cookies_browser" in data:
            s["cookies_browser"] = data["cookies_browser"]
        save_json(SETTINGS_FILE, s)
    s = get_settings()
    s["engine_version"] = yt_dlp.version.__version__
    s["ffmpeg"] = bool(FFMPEG or shutil.which("ffmpeg"))
    s["hosted"] = False
    return jsonify(s)


@app.route("/api/update", methods=["POST"])
def api_update():
    if HOSTED:
        return jsonify(error="Not available in the online version."), 403
    """Update the download engine. Sites change often; updating fixes most 'it stopped working' issues."""
    try:
        out = subprocess.run([sys.executable, "-m", "pip", "install", "-U", "yt-dlp[default]"],
                             capture_output=True, text=True, timeout=300)
        if out.returncode != 0:
            return jsonify(error=out.stderr[-800:]), 500
        ver = subprocess.run([sys.executable, "-m", "yt_dlp", "--version"], capture_output=True, text=True).stdout.strip()
        return jsonify(ok=True, version=ver, note="Restart Grabbr to use the new version.")
    except Exception as e:
        return jsonify(error=str(e)), 500


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return None


if __name__ == "__main__":
    share = "--lan" in sys.argv
    host = "0.0.0.0" if share else "127.0.0.1"
    url = f"http://localhost:{PORT}"
    print("\n  Grabbr is running.")
    print(f"  Open: {url}")
    if share and lan_ip():
        print(f"  On your phone (same Wi-Fi): http://{lan_ip()}:{PORT}")
    print("  Keep this window open while you use it. Press Ctrl+C to quit.\n")
    if "--no-browser" not in sys.argv and not HOSTED:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    app.run(host=host, port=PORT, threaded=True, debug=False)
