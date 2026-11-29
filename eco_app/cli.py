"""CLI: crea credenciales sin contraseñas predeterminadas ni usuarios públicos."""
from __future__ import annotations

import argparse
import getpass
import os

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from .db import Base, User
from .security import HASHER, validate_username


def create_user():
    default = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "eco.db")
    url = os.getenv("ECO_DATABASE_URL", "sqlite:///" + default.replace("\\", "/"))
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    try:
        username = validate_username(input("Usuario nuevo (3-40 caracteres): "))
        password = getpass.getpass("Contraseña (mínimo 12 caracteres): ")
        confirm = getpass.getpass("Confirma la contraseña: ")
        if len(password) < 12 or len(password) > 128 or password != confirm:
            raise ValueError("La contraseña debe coincidir y tener entre 12 y 128 caracteres.")
        with Session(engine) as db:
            if db.scalar(select(User).where(User.username == username)):
                raise ValueError("El usuario ya existe.")
            db.add(User(username=username, password_hash=HASHER.hash(password)))
            db.commit()
            print("Usuario creado. No se ha mostrado ni almacenado la contraseña en texto plano.")
    except ValueError as exc:
        print("ERROR:", exc)
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Administración segura de Activity Management Demo")
    parser.add_argument("action", choices=["create-user"])
    args = parser.parse_args()
    if args.action == "create-user":
        create_user()
