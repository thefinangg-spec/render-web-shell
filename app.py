import json
import os
import select
import struct
import threading
import time
import fcntl
import termios
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory, session
from flask_sock import Sock
from ptyprocess import PtyProcess

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "static"

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "")
app.config.update(
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=60 * 60 * 8,
)
sock = Sock(app)
_shell_slot = threading.BoundedSemaphore(1)
_login_attempts = {}
_attempts_lock = threading.Lock()


@app.get("/")
def index():
    return send_from_directory(SITE, "index.html")


@app.get("/healthz")
def healthz():
    return jsonify(status="ok")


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
        # Keep Render's application environment and credentials out of the shell process.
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
