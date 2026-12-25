from flask import Flask, jsonify

app = Flask(__name__)

@app.get("/")
def index():
    return "<h1>Hello, world!</h1><p>Flask is running on Render.</p>"

@app.get("/healthz")
def healthz():
    return jsonify(status="ok")
