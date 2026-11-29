"""Validación de datos, contraseñas y tokens de sesión."""
from __future__ import annotations

import hashlib
import re
import secrets
import uuid
from datetime import date
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError

HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
DUMMY_HASH = HASHER.hash("dummy-password-to-prevent-user-enumeration")
ESTADOS = frozenset({"Programada", "Realizada", "Cancelada"})
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{2,39}$")
MAX_UPLOAD_BYTES = 1024 * 1024
MAX_IMPORT_ITEMS = 1000


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(40)


def check_password(password: str, password_hash: str | None) -> bool:
    try:
        return bool(HASHER.verify(password_hash or DUMMY_HASH, password))
    except (VerifyMismatchError, VerificationError):
        return False


def validate_username(username: str) -> str:
    name = username.strip().casefold()
    if not USERNAME_RE.fullmatch(name):
        raise ValueError("El usuario debe tener entre 3 y 40 caracteres: letras minúsculas, números, punto, guion o guion bajo.")
    return name


def validate_activity(raw: dict, *, strict: bool = False) -> dict[str, str]:
    if not isinstance(raw, dict):
        raise ValueError("La actividad no es un objeto.")
    expected = {"id", "nombre", "fecha", "area", "estado"}
    if strict and set(raw) != expected:
        raise ValueError("El respaldo contiene campos faltantes o adicionales.")
    data: dict[str, str] = {}
    for field in ("nombre", "fecha", "area", "estado"):
        value = raw.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Campo {field} inválido.")
        data[field] = value.strip()
    if len(data["nombre"]) > 120 or len(data["area"]) > 100:
        raise ValueError("Nombre o área demasiado largos.")
    if any(any(ord(char) < 32 or ord(char) == 127 for char in data[f]) for f in ("nombre", "area")):
        raise ValueError("Hay caracteres de control no permitidos.")
    if data["estado"] not in ESTADOS:
        raise ValueError("Estado no permitido.")
    if not DATE_RE.fullmatch(data["fecha"]):
        raise ValueError("Fecha inválida.")
    try:
        chosen = date.fromisoformat(data["fecha"])
    except ValueError as e:
        raise ValueError("Fecha inválida.") from e
    if not (2000 <= chosen.year <= 2100):
        raise ValueError("Fecha fuera del rango permitido.")
    if strict:
        original_id = raw["id"]
        if not isinstance(original_id, str):
            raise ValueError("Identificador inválido.")
        try:
            normalized = str(uuid.UUID(original_id))
        except (ValueError, AttributeError) as e:
            raise ValueError("Identificador inválido.") from e
        if original_id.lower() != normalized:
            raise ValueError("Identificador no canónico.")
        data["id"] = normalized
    return data


def reject_duplicate_json_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("JSON con claves duplicadas.")
        obj[key] = value
    return obj
