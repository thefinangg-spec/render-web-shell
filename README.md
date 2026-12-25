# Flask Hello World

A minimal Python Flask app for Render's free web-service plan.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
flask --app app run
```

Open http://127.0.0.1:5000.

## Deploy on Render

The Render Blueprint uses the free plan, Frankfurt region, and Python runtime. It installs dependencies from `requirements.txt` and starts Gunicorn. No paid disk, secret, or payment information is configured by this project.

The free service may spin down after inactivity; its local filesystem is ephemeral.
