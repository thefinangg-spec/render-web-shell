from pathlib import Path
import base64
import io
import zipfile

from flask import Flask, jsonify, send_from_directory

ROOT = Path(__file__).resolve().parent
SITE = Path("/tmp/aura-audio-glass")

if not (SITE / "index.html").is_file():
    encoded = (ROOT / "aura-audio-glass.zip.b64").read_text(encoding="ascii")
    archive = zipfile.ZipFile(io.BytesIO(base64.b64decode(encoded)))
    archive.extractall(SITE.parent)

app = Flask(__name__)

@app.get("/")
def index():
    return send_from_directory(SITE, "index.html")

@app.get("/healthz")
def healthz():
    return jsonify(status="ok")

@app.get("/<path:filename>")
def assets(filename):
    return send_from_directory(SITE, filename)
