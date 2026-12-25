from pathlib import Path
from flask import Flask, jsonify, send_from_directory

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "static"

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
