"""WSGI entry point (gunicorn wsgi:app)."""
from gameflow import create_app

app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
