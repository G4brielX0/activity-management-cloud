"""Smoke test for an isolated, disposable candidate container."""
import http.cookiejar
import json
import os
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

from eco_app.app import app
from eco_app.db import User
from eco_app.security import HASHER

BASE = "http://127.0.0.1:8000"
assert os.getuid() == 10001, "Unexpected runtime user"
for attempt in range(30):
    try:
        with urllib.request.urlopen(BASE + "/health", timeout=2) as response:
            assert json.load(response)["status"] == "ok"
        break
    except (OSError, urllib.error.URLError):
        if attempt == 29:
            raise
        time.sleep(1)
username = "ci_smoke"
password = secrets.token_urlsafe(32)
with app.state.SessionLocal() as db:
    db.add(User(username=username, password_hash=HASHER.hash(password)))
    db.commit()

client = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
)

def get(path):
    with client.open(BASE + path, timeout=5) as response:
        assert response.status == 200
        return response.read().decode()

def post(path, fields):
    data = urllib.parse.urlencode(fields).encode()
    with client.open(BASE + path, data=data, timeout=10) as response:
        assert response.status == 200
        return response.read().decode()

def csrf(page):
    match = re.search(r'name="csrf"\s+value="([^"]+)"', page)
    assert match, "Missing CSRF token"
    return match.group(1)

page = get("/login")
home = post("/login", {"username": username, "password": password, "csrf": csrf(page)})
assert 'id="kpi-total">0<' in home
home = post("/activities", {"csrf": csrf(home), "nombre": "CI synthetic activity",
                           "fecha": "2026-11-30", "area": "Testing", "estado": "Realizada"})
assert 'id="kpi-total">1<' in home
assert 'id="kpi-completion">100%' in home
items = json.loads(get("/backup"))
assert len(items) == 1 and items[0]["nombre"] == "CI synthetic activity"
post("/logout", {"csrf": csrf(home)})
assert "Iniciar sesión" in get("/")
print("Candidate smoke checks passed: non-root, health, login, CSRF, create, metrics, backup, logout.")
