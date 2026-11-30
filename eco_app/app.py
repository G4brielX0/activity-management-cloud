"""Aplicación Activity Management Demo v2: sesiones de servidor, CSRF y actividades aisladas por usuario."""
from __future__ import annotations

import json
import os
import uuid
import secrets
from datetime import timedelta
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .db import Activity, Base, LoginFailure, User, WebSession, utc_now
from .security import (MAX_IMPORT_ITEMS, MAX_UPLOAD_BYTES, check_password, digest,
                       new_token, reject_duplicate_json_keys, validate_activity)

PACKAGE = Path(__file__).resolve().parent
COOKIE_NAME = "eco_sid"
SESSION_HOURS = 12
FAILED_WINDOW_MINUTES = 15
MAX_FAILED_ATTEMPTS = 5


def create_app(database_url: str | None = None, *, testing: bool = False) -> FastAPI:
    default_file = (PACKAGE.parent / "data" / "eco.db").as_posix()
    url = database_url or os.getenv("ECO_DATABASE_URL", f"sqlite:///{default_file}")
    if url.startswith("sqlite:///") and url != "sqlite:///:memory:":
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    engine_kwargs = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite:") else {}
    engine = create_engine(url, **engine_kwargs)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    app = FastAPI(title="Activity Management Demo - Dashboard v3", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.SessionLocal = SessionLocal
    app.state.engine = engine
    # En producción no se permiten cookies de sesión HTTP ni hosts arbitrarios.
    production = os.getenv("ECO_ENV", "development").lower() == "production"
    cookie_secure = os.getenv("ECO_COOKIE_SECURE", "1" if production else "0") == "1"
    if production and not cookie_secure:
        raise RuntimeError("Producción exige ECO_COOKIE_SECURE=1 y HTTPS.")
    if production and "ECO_ALLOWED_HOSTS" not in os.environ:
        raise RuntimeError("Configura ECO_ALLOWED_HOSTS para producción.")
    app.state.cookie_secure = cookie_secure
    allowed_hosts = [h.strip() for h in os.getenv("ECO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",") if h.strip()]
    if production and (not allowed_hosts or "*" in allowed_hosts):
        raise RuntimeError("Producción exige una lista concreta de dominios autorizados, sin comodín '*'.")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
    app.mount("/static", StaticFiles(directory=PACKAGE / "static"), name="static")
    tpl = Jinja2Templates(directory=str(PACKAGE / "templates"))

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if not request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        if cookie_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    def set_cookie(response: Response, token: str):
        response.set_cookie(COOKIE_NAME, token, httponly=True, secure=cookie_secure,
                            samesite="lax", max_age=SESSION_HOURS * 3600, path="/")

    def find_session(request: Request, db: Session, *, create: bool = True):
        token = request.cookies.get(COOKIE_NAME)
        row = db.get(WebSession, digest(token)) if token else None
        if row is not None and row.expires_at <= utc_now():
            db.delete(row)
            db.commit()
            row = None
        if row is not None:
            return row, None
        if not create:
            return None, None
        token = new_token()
        row = WebSession(token_digest=digest(token), csrf_token=new_token(),
                         expires_at=utc_now() + timedelta(hours=SESSION_HOURS))
        db.add(row)
        db.commit()
        return row, token

    def auth(request: Request, db: Session):
        session, fresh_token = find_session(request, db, create=False)
        if not session or session.user_id is None:
            return None, fresh_token, session
        user = db.get(User, session.user_id)
        return user, fresh_token, session

    def check_csrf(session: WebSession | None, supplied: str):
        if not session or not supplied or not secrets.compare_digest(session.csrf_token, supplied):
            raise HTTPException(status_code=403, detail="Token de seguridad inválido.")

    def page(request: Request, name: str, context: dict, *, status_code: int = 200) -> HTMLResponse:
        return tpl.TemplateResponse(request=request, name=name, context=context, status_code=status_code)

    @app.exception_handler(HTTPException)
    async def http_error_handler(request: Request, exc: HTTPException):
        if request.headers.get("accept", "").startswith("application/json"):
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
        return page(request, "error.html", {
            "code": exc.status_code,
            "detail": exc.detail if isinstance(exc.detail, str) else "Solicitud no válida."
        }, status_code=exc.status_code)

    @app.get("/login", response_class=HTMLResponse)
    def login_get(request: Request):
        with SessionLocal() as db:
            session, new = find_session(request, db)
            if session.user_id is not None:
                resp = RedirectResponse("/", status_code=303)
            else:
                resp = page(request, "login.html", {"csrf": session.csrf_token})
            if new:
                set_cookie(resp, new)
            return resp

    @app.post("/login")
    def login_post(request: Request, username: str = Form(""), password: str = Form(""), csrf: str = Form("")):
        with SessionLocal() as db:
            sess, fresh = find_session(request, db, create=False)
            check_csrf(sess, csrf)
            username = username.strip().casefold()[:80]
            ip = request.client.host if request.client else "unknown"
            key = digest(ip + ":" + username)
            now = utc_now()
            failure = db.get(LoginFailure, key)
            if failure and failure.since + timedelta(minutes=FAILED_WINDOW_MINUTES) <= now:
                db.delete(failure)
                db.flush()
                failure = None
            if failure and failure.attempts >= MAX_FAILED_ATTEMPTS:
                return page(request, "login.html", {"csrf": sess.csrf_token, "error": "Demasiados intentos. Espera 15 minutos."}, status_code=429)
            user = db.scalar(select(User).where(User.username == username))
            okay = bool(user and check_password(password, user.password_hash))
            if not user:
                check_password(password, None)  # Coste parecido para usuarios inexistentes.
            if not okay:
                if failure is None:
                    failure = LoginFailure(key=key, attempts=0, since=now)
                    db.add(failure)
                failure.attempts += 1
                db.commit()
                return page(request, "login.html", {"csrf": sess.csrf_token, "error": "Usuario o contraseña incorrectos."}, status_code=401)
            if failure:
                db.delete(failure)
            # Rotación del identificador de sesión al elevar privilegios.
            db.delete(sess)
            token = new_token()
            db.add(WebSession(token_digest=digest(token), csrf_token=new_token(),
                              user_id=user.id, expires_at=utc_now() + timedelta(hours=SESSION_HOURS)))
            db.commit()
            resp = RedirectResponse("/", status_code=303)
            set_cookie(resp, token)
            return resp

    @app.post("/logout")
    def logout(request: Request, csrf: str = Form("")):
        with SessionLocal() as db:
            user, fresh, sess = auth(request, db)
            check_csrf(sess, csrf)
            if sess:
                db.delete(sess)
                db.commit()
            resp = RedirectResponse("/login", status_code=303)
            resp.delete_cookie(COOKIE_NAME, path="/")
            return resp

    def require_user(request: Request, db: Session):
        user, _, sess = auth(request, db)
        if not user:
            return None, None
        return user, sess

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request, q: str = "", estado: str = "", msg: str = "", edit: str = ""):
        with SessionLocal() as db:
            user, sess = require_user(request, db)
            if not user:
                return RedirectResponse("/login", status_code=303)
            q = q.strip()[:120]
            if estado not in ("", "Programada", "Realizada", "Cancelada"):
                estado = ""
            query = select(Activity).where(Activity.owner_id == user.id)
            counts = dict(db.execute(
                select(Activity.estado, func.count()).where(Activity.owner_id == user.id)
                .group_by(Activity.estado)
            ).all())
            total = sum(counts.values())
            summary = {key: counts.get(key, 0) for key in ("Programada", "Realizada", "Cancelada")}
            completion = round(100 * summary["Realizada"] / total) if total else 0
            if estado:
                query = query.where(Activity.estado == estado)
            if q:
                # Escape %, _ y \ en SQL LIKE para que sean literales.
                like = '%' + q.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
                from sqlalchemy import or_
                query = query.where(or_(Activity.nombre.ilike(like, escape='\\'), Activity.area.ilike(like, escape='\\')))
            rows = db.scalars(query.order_by(Activity.created_at.desc(), Activity.id.desc())).all()
            edit_row = None
            if edit:
                try:
                    normalized_edit = str(uuid.UUID(edit))
                except ValueError:
                    raise HTTPException(status_code=400, detail="Identificador de edición inválido.")
                edit_row = db.scalar(select(Activity).where(
                    Activity.owner_id == user.id, Activity.external_id == normalized_edit))
                if edit_row is None:
                    raise HTTPException(status_code=404, detail="Actividad no encontrada.")
            return page(request, "home.html", {
                "username": user.username, "csrf": sess.csrf_token, "rows": rows, "total": total,
                "q": q, "estado": estado, "edit_row": edit_row, "summary": summary, "completion": completion,
                "msg": msg if msg in ("saved", "imported", "updated") else ""
            })

    @app.post("/activities")
    def save_activity(request: Request, csrf: str = Form(""), external_id: str = Form(""),
                      nombre: str = Form(""), fecha: str = Form(""),
                      area: str = Form(""), estado: str = Form("")):
        with SessionLocal() as db:
            user, sess = require_user(request, db)
            if not user:
                return RedirectResponse("/login", status_code=303)
            check_csrf(sess, csrf)
            try:
                clean = validate_activity({"nombre": nombre, "fecha": fecha, "area": area, "estado": estado})
            except ValueError as error:
                raise HTTPException(status_code=422, detail=str(error)) from error
            if external_id:
                try:
                    external_id = str(uuid.UUID(external_id))
                except ValueError:
                    raise HTTPException(status_code=400, detail="Identificador inválido")
                row = db.scalar(select(Activity).where(Activity.owner_id == user.id, Activity.external_id == external_id))
                if row is None:
                    raise HTTPException(status_code=404, detail="Actividad no encontrada.")
                for k in ("nombre", "fecha", "area", "estado"):
                    setattr(row, k, clean[k])
                message = "updated"
            else:
                row = Activity(owner_id=user.id, external_id=str(uuid.uuid4()), **clean)
                db.add(row)
                message = "saved"
            db.commit()
            return RedirectResponse("/?msg=" + message, status_code=303)

    @app.get("/backup")
    def backup(request: Request):
        with SessionLocal() as db:
            user, _ = require_user(request, db)
            if not user:
                return RedirectResponse("/login", status_code=303)
            rows = db.scalars(select(Activity).where(Activity.owner_id == user.id).order_by(Activity.id)).all()
            raw = json.dumps([r.to_legacy_dict() for r in rows], ensure_ascii=False, indent=2)
            stamp = utc_now().strftime("%Y-%m-%d")
            return Response(content=raw, media_type="application/json; charset=utf-8", headers={
                "Content-Disposition": f'attachment; filename="Activity-Management-Demo-{stamp}.json"'
            })

    @app.post("/restore")
    async def restore(request: Request, csrf: str = Form(""), file: UploadFile = File(...)):
        with SessionLocal() as db:
            user, sess = require_user(request, db)
            if not user:
                return RedirectResponse("/login", status_code=303)
            check_csrf(sess, csrf)
            if not file.filename or not file.filename.lower().endswith(".json"):
                raise HTTPException(status_code=400, detail="El archivo debe ser .json")
            blob = await file.read(MAX_UPLOAD_BYTES + 1)
            if len(blob) > MAX_UPLOAD_BYTES:
                raise HTTPException(status_code=413, detail="El archivo supera 1 MB.")
            try:
                payload = json.loads(blob.decode("utf-8-sig"), object_pairs_hook=reject_duplicate_json_keys)
                if not isinstance(payload, list) or len(payload) > MAX_IMPORT_ITEMS:
                    raise ValueError("El respaldo debe ser una lista con hasta 1000 actividades.")
                valid = [validate_activity(row, strict=True) for row in payload]
                ids = [r["id"] for r in valid]
                if len(set(ids)) != len(ids):
                    raise ValueError("El respaldo tiene identificadores duplicados.")
            except (UnicodeError, json.JSONDecodeError, ValueError) as error:
                raise HTTPException(status_code=400, detail="Respaldo JSON inválido: " + str(error)) from error
            existing = set(db.scalars(select(Activity.external_id).where(Activity.owner_id == user.id)).all())
            new_rows = [Activity(owner_id=user.id, external_id=r["id"],
                                 nombre=r["nombre"], fecha=r["fecha"],
                                 area=r["area"], estado=r["estado"])
                        for r in valid if r["id"] not in existing]
            db.add_all(new_rows)
            db.commit()
            return RedirectResponse("/?msg=imported", status_code=303)

    @app.get("/health")
    def health():
        return JSONResponse({"status": "ok"})

    return app


app = create_app()
