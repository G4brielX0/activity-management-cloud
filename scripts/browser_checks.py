"""Browser checks on a disposable localhost container, with synthetic data only."""
import json
import secrets
import subprocess
import time
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright, expect

BASE = "http://127.0.0.1:8000"
OUT = Path("browser-preview")
OUT.mkdir(exist_ok=True)
password_a, password_b = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
seed = """
import json, sys, uuid
from eco_app.app import app
from eco_app.db import Activity, User
from eco_app.security import HASHER
a, b = json.load(sys.stdin)
with app.state.SessionLocal() as db:
    user = User(username='demo_visual', password_hash=HASHER.hash(a))
    other = User(username='demo_isolation', password_hash=HASHER.hash(b))
    db.add_all([user, other])
    db.flush()
    for i, (name, area, state) in enumerate([
        ('Taller de reciclaje', 'Comunidad', 'Realizada'),
        ('Jornada de limpieza', 'Medio ambiente', 'Realizada'),
        ('Revisión de materiales', 'Operaciones', 'Programada'),
        ('Capacitación ambiental', 'Educación', 'Realizada'),
        ('Encuentro de voluntarios', 'Comunidad', 'Programada'),
        ('Visita de seguimiento', 'Proyectos', 'Cancelada'),
    ]):
        db.add(Activity(owner_id=user.id, external_id=str(uuid.uuid4()),
                        nombre=name, area=area, estado=state, fecha=f'2026-11-{20+i:02d}'))
    db.commit()
"""
for attempt in range(30):
    try:
        with urlopen(BASE + "/health", timeout=2) as response:
            assert json.load(response)["status"] == "ok"
        break
    except OSError:
        if attempt == 29:
            raise
        time.sleep(1)
subprocess.run(["docker", "exec", "-i", "activity-browser", "python", "-c", seed],
               input=json.dumps([password_a, password_b]), text=True, check=True)


def authenticate(page, username, password):
    page.goto(BASE + "/login")
    page.locator("#username").fill(username)
    page.locator("#password").fill(password)
    page.get_by_role("button", name="Iniciar sesión").click()
    expect(page.locator("#kpi-total")).to_be_visible()


def check_width(page):
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "Horizontal page overflow"


with sync_playwright() as p:
    browser = p.chromium.launch()
    desktop = browser.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
    desktop.route("**/*", lambda route: route.continue_() if route.request.url.startswith(BASE + "/") else route.abort())
    page = desktop.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(BASE + "/login")
    expect(page.locator("#username")).to_be_visible()
    page.screenshot(path=OUT / "01-login.png", full_page=True)
    authenticate(page, "demo_visual", password_a)
    expect(page.locator("#kpi-total")).to_have_text("6")
    expect(page.locator("#kpi-completion")).to_have_text("50%")
    check_width(page)
    expect(page.locator("#theme-toggle")).to_be_visible()
    page.screenshot(path=OUT / "02-dashboard-dark.png", full_page=True)
    page.locator("#theme-toggle").click()
    expect(page.locator("html")).to_have_attribute("data-theme", "light")
    page.reload()
    expect(page.locator("html")).to_have_attribute("data-theme", "light")
    page.screenshot(path=OUT / "03-dashboard-light.png", full_page=True)
    page.locator("#nombre").fill("Actividad de prueba")
    page.locator("#fecha").fill("2026-11-30")
    page.locator("#area").fill("Pruebas")
    page.locator("#estado").select_option("Realizada")
    page.get_by_role("button", name="Guardar actividad").click()
    expect(page.locator("#kpi-total")).to_have_text("7")
    expect(page.locator("#kpi-completion")).to_have_text("57%")
    assert page.request.post(BASE + "/activities", form={"csrf": "invalid", "nombre": "No guardar"}).status == 403
    records = page.request.get(BASE + "/backup").json()
    assert len(records) == 7
    target_id = records[0]["id"]
    mobile = browser.new_context(viewport={"width": 390, "height": 844},
                                 device_scale_factor=1, is_mobile=True, has_touch=True)
    mobile.route("**/*", lambda route: route.continue_() if route.request.url.startswith(BASE + "/") else route.abort())
    phone = mobile.new_page()
    authenticate(phone, "demo_visual", password_a)
    check_width(phone)
    phone.screenshot(path=OUT / "04-dashboard-mobile.png", full_page=True)
    phone.get_by_role("button", name="Cerrar sesión").click()
    expect(phone.locator("#username")).to_be_visible()
    authenticate(phone, "demo_isolation", password_b)
    expect(phone.locator("#kpi-total")).to_have_text("0")
    assert phone.request.get(BASE + "/backup").json() == []
    assert phone.request.get(BASE + "/?edit=" + target_id).status == 404
    page.get_by_role("button", name="Cerrar sesión").click()
    expect(page.locator("#username")).to_be_visible()
    assert not errors, errors
    browser.close()
print("Browser checks passed; screenshots contain synthetic data only.")
