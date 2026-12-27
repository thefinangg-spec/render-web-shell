import json
import hashlib
import io
import os
import select
import struct
import threading
import time
import fcntl
import termios
import uuid
from pathlib import Path
from urllib.parse import quote

import boto3
from botocore.config import Config
from flask import Flask, jsonify, request, send_file, send_from_directory, session
from mutagen import File as MutagenFile
from mutagen.flac import Picture
from flask_sock import Sock
from ptyprocess import PtyProcess
from werkzeug.utils import secure_filename

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "static"

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "")
app.config.update(
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=60 * 60 * 8,
    MAX_CONTENT_LENGTH=22 * 1024 * 1024,
)
sock = Sock(app)
_shell_slot = threading.BoundedSemaphore(1)
_login_attempts = {}
_attempts_lock = threading.Lock()
_upload_attempts = {}
_upload_lock = threading.Lock()

AUDIO_EXTENSIONS = {".mp3", ".flac", ".m4a", ".aac", ".ogg", ".wav", ".opus", ".wma"}
MAX_AUDIO_BYTES = 18 * 1024 * 1024
AUDIO_MIME = {
    ".mp3": "audio/mpeg", ".flac": "audio/flac", ".m4a": "audio/mp4",
    ".aac": "audio/aac", ".ogg": "audio/ogg", ".wav": "audio/wav",
    ".opus": "audio/ogg", ".wma": "audio/x-ms-wma",
}


def storage_configured():
    return all(os.environ.get(k) for k in (
        "DBBYTE_ACCESS_KEY_ID", "DBBYTE_SECRET_ACCESS_KEY",
        "DBBYTE_BUCKET", "DBBYTE_CDN_TOKEN"
    ))


def s3_client():
    if not storage_configured():
        raise RuntimeError("DBByte storage is not configured.")
    return boto3.client(
        "s3",
        endpoint_url=os.environ.get("DBBYTE_ENDPOINT", "https://s3.dbbyte.com"),
        region_name=os.environ.get("DBBYTE_REGION", "us-east-1"),
        aws_access_key_id=os.environ["DBBYTE_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["DBBYTE_SECRET_ACCESS_KEY"],
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def public_audio_url(key):
    bucket = os.environ["DBBYTE_BUCKET"]
    token = os.environ["DBBYTE_CDN_TOKEN"]
    return f"https://cdn.dbbyte.com/{token}/{bucket}/{quote(key, safe='/')}"


def image_mime(data):
    if data.startswith(b"\\xff\\xd8\\xff"): return "image/jpeg"
    if data.startswith(b"\\x89PNG\\r\\n\\x1a\\n"): return "image/png"
    if data.startswith((b"GIF87a", b"GIF89a")): return "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP": return "image/webp"
    return None


def embedded_artwork(audio_data):
    try:
        audio = MutagenFile(io.BytesIO(audio_data))
        if audio is None: return None, None
        pictures = getattr(audio, "pictures", None) or []
        if pictures:
            data = pictures[0].data
            return (data, image_mime(data)) if image_mime(data) else (None, None)
        tags = getattr(audio, "tags", None) or {}
        for key in list(tags.keys()):
            value = tags.get(key)
            if key.upper().startswith("APIC") and getattr(value, "data", None):
                data = value.data
                return (data, image_mime(data)) if image_mime(data) else (None, None)
            if key.lower() == "covr" and value:
                data = bytes(value[0])
                return (data, image_mime(data)) if image_mime(data) else (None, None)
            if key.lower() == "metadata_block_picture" and value:
                import base64
                raw = base64.b64decode(value[0])
                picture = Picture(raw)
                data = picture.data
                return (data, image_mime(data)) if image_mime(data) else (None, None)
            if key.lower() == "coverart" and value:
                import base64
                data = base64.b64decode(value[0])
                return (data, image_mime(data)) if image_mime(data) else (None, None)
    except Exception:
        app.logger.exception("Embedded artwork extraction failed")
    return None, None


@app.get("/")
def index():
    return send_from_directory(SITE, "index.html")


@app.get("/healthz")
def healthz():
    return jsonify(status="ok", storage_configured=storage_configured())


@app.get("/api/music")
def list_music():
    if not storage_configured():
        return jsonify(error="Music storage is not configured yet."), 503
    try:
        client = s3_client()
        paginator = client.get_paginator("list_objects_v2")
        tracks = []
        for page in paginator.paginate(Bucket=os.environ["DBBYTE_BUCKET"]):
            for item in page.get("Contents", []):
                key = item["Key"]
                suffix = Path(key).suffix.lower()
                if suffix not in AUDIO_EXTENSIONS:
                    continue
                try:
                    metadata = client.head_object(Bucket=os.environ["DBBYTE_BUCKET"], Key=key).get("Metadata", {})
                except Exception:
                    metadata = {}
                original_name = metadata.get("original-filename", Path(key).name.split("-", 1)[-1])
                tracks.append({
                    "id": key,
                    "name": metadata.get("track-title") or Path(original_name).stem,
                    "artist": metadata.get("track-artist", ""),
                    "cover": "/api/music/cover/" + quote(key, safe="/"),
                    "url": public_audio_url(key),
                    "size": item.get("Size", 0),
                    "lastModified": item.get("LastModified").isoformat() if item.get("LastModified") else "",
                })
        tracks.sort(key=lambda t: t["lastModified"], reverse=True)
        return jsonify(tracks=tracks)
    except Exception:
        app.logger.exception("DBByte library listing failed")
        return jsonify(error="Unable to load the shared music library."), 502


@app.get("/api/music/cover/<path:key>")
def music_cover(key):
    if not storage_configured(): return jsonify(error="Music storage is not configured."), 503
    if not key.startswith("music/") or Path(key).suffix.lower() not in AUDIO_EXTENSIONS:
        return jsonify(error="Invalid artwork request."), 400
    try:
        client = s3_client()
        head = client.head_object(Bucket=os.environ["DBBYTE_BUCKET"], Key=key)
        cover_key = head.get("Metadata", {}).get("cover-key")
        if cover_key:
            obj = client.get_object(Bucket=os.environ["DBBYTE_BUCKET"], Key=cover_key)
            data = obj["Body"].read(2 * 1024 * 1024 + 1)
            mime = image_mime(data) or obj.get("ContentType")
        else:
            obj = client.get_object(Bucket=os.environ["DBBYTE_BUCKET"], Key=key)
            audio_data = obj["Body"].read(MAX_AUDIO_BYTES + 1)
            data, mime = embedded_artwork(audio_data)
        if not data or not mime: return jsonify(error="No embedded album artwork found."), 404
        response = send_file(io.BytesIO(data), mimetype=mime, max_age=86400)
        response.headers["Cache-Control"] = "public, max-age=86400, stale-while-revalidate=604800"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
    except Exception:
        app.logger.exception("Artwork retrieval failed")
        return jsonify(error="Unable to retrieve album artwork."), 502


@app.post("/api/music/upload")
def upload_music():
    if not storage_configured(): return jsonify(error="Music storage is not configured yet."), 503
    uploaded = request.files.get("file")
    if not uploaded or not uploaded.filename: return jsonify(error="Choose an audio file first."), 400
    original = secure_filename(uploaded.filename)
    suffix = Path(original).suffix.lower()
    if suffix not in AUDIO_EXTENSIONS: return jsonify(error="Unsupported audio format."), 415
    data = uploaded.stream.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES: return jsonify(error="File exceeds the 18 MB maximum."), 413
    if not data: return jsonify(error="The selected file is empty."), 400
    signatures = {
        ".mp3": lambda x: x.startswith(b"ID3") or (len(x)>1 and x[0]==255 and (x[1]&224)==224),
        ".flac": lambda x: x.startswith(b"fLaC"),
        ".m4a": lambda x: len(x)>=8 and x[4:8]==b"ftyp",
        ".aac": lambda x: len(x)>1 and x[0]==255 and (x[1]&246)==240,
        ".ogg": lambda x: x.startswith(b"OggS"), ".opus": lambda x: x.startswith(b"OggS"),
        ".wav": lambda x: len(x)>=12 and x[:4]==b"RIFF" and x[8:12]==b"WAVE",
        ".wma": lambda x: x.startswith(bytes.fromhex("3026B2758E66CF11A6D900AA0062CE6C")),
    }
    if not signatures[suffix](data): return jsonify(error="File content does not match its audio extension."), 415
    digest = hashlib.sha256(data).hexdigest()
    ip = request.remote_addr or "unknown"; now = time.monotonic()
    with _upload_lock:
        recent = [t for t in _upload_attempts.get(ip, []) if now-t<3600]
        if len(recent)>=10: return jsonify(error="Upload limit reached. Try again later."), 429
        _upload_attempts[ip] = recent
    title = (request.form.get("title") or Path(original).stem).strip()[:180] or Path(original).stem
    artist = (request.form.get("artist") or "").strip()[:180]
    client = s3_client()
    try:
        for page in client.get_paginator("list_objects_v2").paginate(Bucket=os.environ["DBBYTE_BUCKET"], Prefix="music/"):
            for item in page.get("Contents", []):
                try:
                    meta = client.head_object(Bucket=os.environ["DBBYTE_BUCKET"], Key=item["Key"]).get("Metadata", {})
                    if meta.get("sha256") == digest: return jsonify(error="Duplicate detected: this audio file is already in the shared library.", duplicate=True), 409
                except Exception: continue
        key = f"music/{uuid.uuid4().hex}-{original}"
        metadata = {"original-filename": original[:200], "track-title": title, "track-artist": artist, "sha256": digest}
        cover = request.files.get("cover")
        cover_data = None
        cover_type = None
        if cover and cover.filename:
            cover_data = cover.stream.read(2 * 1024 * 1024 + 1)
            if len(cover_data) > 2 * 1024 * 1024: return jsonify(error="Album artwork exceeds 2 MB."), 413
            cover_type = image_mime(cover_data)
            if not cover_type: return jsonify(error="Unsupported or invalid album artwork format."), 415
        else:
            cover_data, cover_type = embedded_artwork(data)
        if cover_data and cover_type:
            cover_key = f"artwork/{uuid.uuid4().hex}"
            client.put_object(Bucket=os.environ["DBBYTE_BUCKET"], Key=cover_key, Body=cover_data, ContentType=cover_type)
            metadata["cover-key"] = cover_key
        client.upload_fileobj(io.BytesIO(data), os.environ["DBBYTE_BUCKET"], key, ExtraArgs={"ContentType": AUDIO_MIME[suffix], "Metadata": metadata})
        with _upload_lock: _upload_attempts.setdefault(ip, []).append(now)
        return jsonify(track={"id":key,"name":title,"artist":artist,"url":public_audio_url(key),"cover":"/api/music/cover/" + quote(key, safe="/"),"size":len(data)}), 201
    except Exception:
        app.logger.exception("DBByte upload failed")
        return jsonify(error="Upload failed. Please try again."), 502

@app.get("/tty")
def tty_page():
    response = send_from_directory(SITE, "tty.html")
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/tty/auth")
def tty_auth_status():
    return jsonify(authenticated=bool(session.get("tty_authenticated")))


@app.post("/tty/login")
def tty_login():
    expected = os.environ.get("TTY_PASSWORD", "")
    secret = os.environ.get("FLASK_SECRET_KEY", "")
    if not expected or not secret:
        return jsonify(error="TTY authentication is not configured."), 503

    ip = request.remote_addr or "unknown"
    now = time.monotonic()
    with _attempts_lock:
        attempts = [t for t in _login_attempts.get(ip, []) if now - t < 600]
        _login_attempts[ip] = attempts
        if len(attempts) >= 8:
            return jsonify(error="Too many attempts. Try again in 10 minutes."), 429

    supplied = (request.get_json(silent=True) or {}).get("password", "")
    import hmac
    if not isinstance(supplied, str) or not hmac.compare_digest(supplied, expected):
        with _attempts_lock:
            _login_attempts.setdefault(ip, []).append(now)
        return jsonify(error="Incorrect password."), 401

    with _attempts_lock:
        _login_attempts.pop(ip, None)
    session.clear()
    session["tty_authenticated"] = True
    return jsonify(ok=True)


@app.post("/tty/logout")
def tty_logout():
    session.clear()
    return jsonify(ok=True)


@sock.route("/tty/ws")
def tty_websocket(ws):
    if not session.get("tty_authenticated"):
        ws.close()
        return
    if not _shell_slot.acquire(blocking=False):
        ws.send(json.dumps({"type": "error", "data": "A terminal session is already active. Close it before opening another."}))
        ws.close()
        return

    proc = None
    stop = threading.Event()
    try:
        shell_env = {
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "HOME": "/tmp",
            "PWD": "/tmp",
            "TERM": "xterm-256color",
            "COLORTERM": "truecolor",
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "SHELL": "/bin/bash",
        }
        proc = PtyProcess.spawn(
            ["/bin/bash", "--noprofile", "--norc", "-i"],
            cwd="/tmp",
            env=shell_env,
            dimensions=(24, 80),
        )

        def stream_output():
            try:
                while not stop.is_set() and proc.isalive():
                    ready, _, _ = select.select([proc.fd], [], [], 0.2)
                    if not ready:
                        continue
                    try:
                        chunk = os.read(proc.fd, 8192)
                    except OSError:
                        break
                    if not chunk:
                        break
                    ws.send(json.dumps({
                        "type": "output",
                        "data": chunk.decode("utf-8", errors="replace"),
                    }))
            except Exception:
                pass
            finally:
                stop.set()
                try:
                    ws.close()
                except Exception:
                    pass

        threading.Thread(target=stream_output, daemon=True).start()

        while not stop.is_set():
            message = ws.receive()
            if message is None:
                break
            try:
                payload = json.loads(message)
            except (TypeError, ValueError):
                continue

            kind = payload.get("type")
            if kind == "input":
                data = payload.get("data", "")
                if isinstance(data, str) and data:
                    try:
                        os.write(proc.fd, data.encode("utf-8"))
                    except OSError:
                        break
            elif kind == "resize":
                rows = max(2, min(int(payload.get("rows", 24)), 200))
                cols = max(10, min(int(payload.get("cols", 80)), 500))
                try:
                    fcntl.ioctl(proc.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
                except OSError:
                    break
    except Exception:
        try:
            ws.send(json.dumps({"type": "error", "data": "Unable to start the PTY in this runtime."}))
        except Exception:
            pass
    finally:
        stop.set()
        if proc is not None:
            try:
                if proc.isalive():
                    proc.terminate(force=True)
            except Exception:
                pass
            try:
                proc.close()
            except Exception:
                pass
        _shell_slot.release()


@app.get("/<path:filename>")
def assets(filename):
    return send_from_directory(SITE, filename)
