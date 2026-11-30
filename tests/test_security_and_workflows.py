"""Pruebas automáticas sobre la v2, sin credenciales ni registros reales."""
import io
import re
import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from eco_app.app import create_app
from eco_app.db import Activity, User, WebSession, utc_now
from eco_app.security import HASHER


@pytest.fixture
def setup(tmp_path):
    app = create_app("sqlite:///" + str(tmp_path / "case.db"), testing=True)
    with app.state.SessionLocal() as db:
        db.add_all([
            User(username="demo_a", password_hash=HASHER.hash("clave-segura-demo_a-123")),
            User(username="demo_b", password_hash=HASHER.hash("clave-segura-demo_b-123")),
        ])
        db.commit()
    with TestClient(app, follow_redirects=False) as client:
        yield app, client


def token(html):
    m = re.search(r'name="csrf"\s+value="([^"]+)"', html)
    assert m, 'El formulario debe presentar un token CSRF'
    return m.group(1)


def login(client, username="demo_a", password="clave-segura-demo_a-123"):
    page = client.get("/login")
    assert page.status_code == 200
    result = client.post("/login", data={"csrf": token(page.text), "username": username, "password": password})
    return result


def add(client, nombre="prueba", estado="Programada", area="comunicaciones", fecha="2026-11-23", external_id=""):
    p = client.get("/")
    return client.post("/activities", data={"csrf": token(p.text), "nombre": nombre, "area": area, "fecha": fecha, "estado": estado, "external_id": external_id})


def restore(client, records, filename="backup.json"):
    import json
    p = client.get("/")
    return client.post("/restore", data={"csrf": token(p.text)}, files={"file": (filename, json.dumps(records).encode(), "application/json")})


def test_home_redirects_unauthenticated_and_login_page_has_logo(setup):
    _, client = setup
    assert client.get('/').status_code == 303
    assert client.get('/').headers['location'] == '/login'
    p = client.get('/login')
    assert '/static/logo.svg' in p.text
    assert 'Gestión de actividades' in p.text
    assert 'ECO' not in client.cookies.get('eco_sid', '')
    assert client.cookies.get('eco_sid') is not None
    assert 'httponly' in p.headers['set-cookie'].lower()
    assert 'samesite=lax' in p.headers['set-cookie'].lower()
    assert p.headers['x-frame-options'] == 'DENY'
    assert "script-src 'self'" in p.headers['content-security-policy']


def test_own_login_rotation_logout_and_cookie_invalidation(setup):
    app, client = setup
    old_cookie = client.get('/login').cookies['eco_sid']
    assert login(client).status_code == 303
    new_cookie = client.cookies.get('eco_sid')
    assert new_cookie != old_cookie
    home = client.get('/')
    assert home.status_code == 200
    assert 'demo_a' in home.text
    assert '/logout' in home.text
    response = client.post('/logout', data={"csrf": token(home.text)})
    assert response.status_code == 303
    assert client.get('/').status_code == 303
    with app.state.SessionLocal() as db:
        assert db.scalar(select(WebSession).where(WebSession.user_id.is_not(None))) is None


def test_bad_password_and_bruteforce_limiter(setup):
    _, client = setup
    p = client.get('/login')
    for i in range(5):
        r = client.post('/login', data={"username": 'demo_a', 'password': 'incorrecta', 'csrf':token(p.text)})
        assert r.status_code == 401
        assert 'contraseña incorrectos' in r.text
    r = client.post('/login', data={"username": 'demo_a', 'password': 'incorrecta', 'csrf':token(p.text)})
    assert r.status_code == 429
    assert client.get('/').status_code == 303


def test_save_edit_search_filter_and_render_escape(setup):
    _, c = setup
    assert login(c).status_code == 303
    assert add(c, nombre='<img src=x onerror=alert(1)>', estado='Realizada').status_code == 303
    backup = c.get('/backup')
    items = backup.json()
    assert len(items) == 1
    assert items[0]['nombre'] == '<img src=x onerror=alert(1)>'
    h = c.get('/').text
    assert '&lt;img src=x onerror=alert(1)&gt;' in h
    assert '<img src=x onerror=alert(1)>' not in h
    assert 'Realizada' in c.get('/?estado=Realizada').text
    assert '0 de 1 actividades' in c.get('/?estado=Cancelada').text
    assert '1 de 1 actividades' in c.get('/?q=COMUNICACIONES').text
    e = c.get('/?edit='+items[0]['id'])
    assert e.status_code == 200 and 'Editar actividad' in e.text
    assert add(c, nombre='Cambio', estado='Cancelada', external_id=items[0]['id']).status_code == 303
    assert len(c.get('/backup').json()) == 1
    assert c.get('/backup').json()[0]['nombre'] == 'Cambio'


def test_cross_account_isolation_and_insecure_direct_object_reference(setup):
    _, a = setup
    assert login(a).status_code == 303
    assert add(a,nombre='Privado Demo A').status_code == 303
    aid=a.get('/backup').json()[0]['id']
    with TestClient(a.app, follow_redirects=False) as b:
        assert login(b, 'demo_b', 'clave-segura-demo_b-123').status_code == 303
        assert b.get('/backup').json() == []
        assert 'Privado Demo A' not in b.get('/').text
        assert b.get('/?edit='+aid).status_code == 404
        assert add(b,nombre='Robado',external_id=aid).status_code == 404
        assert len(a.get('/backup').json()) == 1
        assert a.get('/backup').json()[0]['nombre'] == 'Privado Demo A'
        assert restore(b, [{"id":aid,"nombre":"Copia permitida","area":"test","estado":"Programada","fecha":"2026-11-23"}]).status_code == 303
        assert b.get('/backup').json()[0]['nombre'] == 'Copia permitida'
        assert a.get('/backup').json()[0]['nombre'] == 'Privado Demo A'


def test_missing_or_wrong_csrf_rejected_without_data_changes(setup):
    _, c = setup
    c.get('/login')
    assert c.post('/login',data={'username':'demo_a','password':'clave-segura-demo_a-123','csrf':'bad'}).status_code==403
    assert login(c).status_code == 303
    assert c.post('/activities', data={'nombre':'Malicioso','fecha':'2026-11-23','area':'x','estado':'Programada','csrf':'bad'}).status_code == 403
    assert c.get('/backup').json()==[]
    assert c.post('/logout',data={'csrf':'bad'}).status_code==403
    assert c.get('/').status_code==200


def test_import_v1_is_idempotent_and_exported_backup_is_compatible(setup):
    _, c = setup
    assert login(c).status_code == 303
    x=[{'id':str(uuid.uuid4()), 'nombre':'Prueba móvil', 'fecha':'2026-11-22','area':'desarrollo', 'estado':'Realizada'}]
    assert restore(c, x).status_code==303
    assert restore(c, x).status_code==303
    actual=c.get('/backup').json()
    assert len(actual)==1 and actual[0]==x[0]
    assert c.get('/backup').headers['content-disposition'].startswith('attachment;')


@pytest.mark.parametrize('payload',[
    b'Esto no es JSON', b'{"id":"x"}', b'[12]', b'[{},{}]',
    b'[{"id":"a","id":"b"}]',
    b'[{"id": "x", "nombre": "x", "fecha": "2026-02-30", "area": "x", "estado": "Programada"}]',
])
def test_invalid_backups_rejected_without_data_loss(setup,payload):
    _, c=setup
    assert login(c).status_code==303
    assert add(c, nombre='Intocable').status_code==303
    p=c.get('/')
    res=c.post('/restore',data={'csrf':token(p.text)}, files={'file':('incorrecto.json',payload,'application/json')})
    assert res.status_code==400
    assert 'inválido' in res.text or 'respaldo' in res.text.lower()
    assert c.get('/backup').json()[0]['nombre']=='Intocable'


def test_upload_rejects_large_files_and_duplicate_ids(setup):
    _,c=setup
    assert login(c).status_code==303
    before=c.get('/')
    oversized=c.post('/restore',data={'csrf':token(before.text)},files={'file':('grande.json',b'A'*(1024*1024+1),'application/json')})
    assert oversized.status_code==413
    rec={'id':str(uuid.uuid4()),'nombre':'A','fecha':'2026-11-23','area':'B','estado':'Programada'}
    dupe=restore(c,[rec,rec])
    assert dupe.status_code==400
    assert c.get('/backup').json()==[]


def test_sessions_expire(setup):
    app,c=setup
    assert login(c).status_code==303
    with app.state.SessionLocal() as db:
        session=db.scalar(select(WebSession).where(WebSession.user_id.is_not(None)))
        session.expires_at=utc_now()-timedelta(minutes=1)
        db.commit()
    assert c.get('/').status_code==303


def test_invalid_date_and_id_cannot_modify_data(setup):
    _,c=setup
    assert login(c).status_code==303
    assert add(c,nombre='fecha invalida',fecha='2026-02-30').status_code==422
    assert add(c,nombre='estado malo',estado='Eliminar').status_code==422
    assert add(c,nombre='invalid js', area='linea\n<script>').status_code==422
    assert c.get('/backup').json()==[]


def test_does_not_advertise_authentication_it_cannot_prove(setup):
    _,c=setup
    r=c.get('/static/logo.svg')
    assert r.status_code==200
    assert r.headers['x-content-type-options']=='nosniff'
    assert c.get('/openapi.json').status_code==404
    assert c.get('/health').json()=={'status':'ok'}


def test_production_refuses_insecure_cookies_and_wildcard_hosts(tmp_path, monkeypatch):
    monkeypatch.setenv("ECO_ENV", "production")
    monkeypatch.setenv("ECO_ALLOWED_HOSTS", "example.org")
    monkeypatch.setenv("ECO_COOKIE_SECURE", "0")
    with pytest.raises(RuntimeError, match="HTTPS"):
        create_app("sqlite:///" + str(tmp_path / "prod.db"))
    monkeypatch.setenv("ECO_COOKIE_SECURE", "1")
    monkeypatch.setenv("ECO_ALLOWED_HOSTS", "*")
    with pytest.raises(RuntimeError, match="sin comodín"):
        create_app("sqlite:///" + str(tmp_path / "prod.db"))
    monkeypatch.setenv("ECO_ALLOWED_HOSTS", "example.org")
    app = create_app("sqlite:///" + str(tmp_path / "prod.db"))
    with TestClient(app) as client:
        p = client.get("http://example.org/login")
        assert p.status_code == 200
        assert "secure" in p.headers["set-cookie"].lower()
        assert "strict-transport-security" in p.headers
        bad_host = client.get("http://unknown.example/login")
        assert bad_host.status_code == 400


def test_dashboard_totals_are_private_and_independent_of_filters(setup):
    _, a = setup
    assert login(a).status_code == 303
    empty = a.get("/").text
    assert 'id="kpi-total">0<' in empty
    assert 'id="kpi-completion">0%' in empty
    assert add(a, nombre="A", estado="Realizada").status_code == 303
    assert add(a, nombre="B", estado="Programada").status_code == 303
    assert add(a, nombre="C", estado="Cancelada").status_code == 303
    for url in ("/", "/?estado=Cancelada", "/?q=sin-coincidencias"):
        page = a.get(url)
        assert page.status_code == 200
        assert 'id="kpi-total">3<' in page.text
        assert 'id="kpi-done">1<' in page.text
        assert 'id="kpi-planned">1<' in page.text
        assert 'id="kpi-cancelled">1<' in page.text
        assert 'id="kpi-completion">33%' in page.text
        assert "script-src 'self'" in page.headers["content-security-policy"]
        assert "/static/theme.js" in page.text
    with TestClient(a.app, follow_redirects=False) as b:
        assert login(b, "demo_b", "clave-segura-demo_b-123").status_code == 303
        assert 'id="kpi-total">0<' in b.get("/").text
