"""WSGI entrypoint. Local: python wsgi.py — production: gunicorn wsgi:app."""
import os

from app.web import create_app

app = create_app()

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000")),
        debug=False,
    )
