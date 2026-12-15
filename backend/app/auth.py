import os
import time
from dataclasses import dataclass

import bcrypt
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .db import get_db

SECRETO = os.environ.get("JWT_SECRET", "cambia-este-secreto-en-produccion")
DURACION_S = 60 * 60 * 24 * 7
_bearer = HTTPBearer(auto_error=False)

ROLES_ESCRITURA = {"admin", "entrenador", "evaluador"}
ROLES_DECISION = {"admin", "entrenador"}


def hash_password(p: str) -> str:
    return bcrypt.hashpw(p.encode(), bcrypt.gensalt()).decode()


def verificar_password(p: str, h: str) -> bool:
    return bcrypt.checkpw(p.encode(), h.encode())


def crear_token(usuario_id, organizacion_id) -> str:
    return jwt.encode({"sub": str(usuario_id), "org": str(organizacion_id),
                       "exp": int(time.time()) + DURACION_S}, SECRETO, algorithm="HS256")


@dataclass
class Contexto:
    usuario_id: str
    organizacion_id: str
    rol: str
    nombre: str

    def exigir_escritura(self):
        if self.rol not in ROLES_ESCRITURA:
            raise HTTPException(403, "Tu rol solo permite consultar.")

    def exigir_decision(self):
        if self.rol not in ROLES_DECISION:
            raise HTTPException(403, "Solo un entrenador o administrador puede tomar esta decisión.")


def contexto(cred: HTTPAuthorizationCredentials | None = Depends(_bearer), db=Depends(get_db)) -> Contexto:
    if cred is None:
        raise HTTPException(401, "Falta iniciar sesión.")
    try:
        datos = jwt.decode(cred.credentials, SECRETO, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Sesión no válida o caducada.")
    fila = db.execute(
        "SELECT m.rol, u.nombre FROM membresia m JOIN usuario u ON u.id = m.usuario_id "
        "WHERE m.usuario_id = %s AND m.organizacion_id = %s", (datos["sub"], datos["org"])).fetchone()
    if not fila:
        raise HTTPException(403, "No perteneces a esta organización.")
    return Contexto(datos["sub"], datos["org"], fila["rol"], fila["nombre"])


def jugador_de_org(db, jugador_id, ctx: Contexto):
    j = db.execute("SELECT * FROM jugador WHERE id = %s AND organizacion_id = %s",
                   (jugador_id, ctx.organizacion_id)).fetchone()
    if not j:
        raise HTTPException(404, "Jugador no encontrado.")
    return j


def evaluacion_de_org(db, evaluacion_id, ctx: Contexto):
    e = db.execute("SELECT e.* FROM evaluacion e JOIN jugador j ON j.id = e.jugador_id "
                   "WHERE e.id = %s AND j.organizacion_id = %s", (evaluacion_id, ctx.organizacion_id)).fetchone()
    if not e:
        raise HTTPException(404, "Evaluación no encontrada.")
    return e
