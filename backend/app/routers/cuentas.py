from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field

from ..auth import Contexto, contexto, crear_token, hash_password, verificar_password
from ..db import get_db

router = APIRouter(prefix="/api/auth", tags=["cuentas"])


class Registro(BaseModel):
    email: EmailStr
    nombre: str = Field(min_length=1)
    password: str = Field(min_length=8)
    organizacion: str = Field(min_length=1)
    tipo: str = Field("individual", pattern="^(individual|club|academia)$")


class Login(BaseModel):
    email: EmailStr
    password: str
    organizacion_id: str | None = None


class NuevoMiembro(BaseModel):
    email: EmailStr
    nombre: str
    password_inicial: str = Field(min_length=8)
    rol: str = Field(pattern="^(admin|entrenador|evaluador|padre|jugador)$")


@router.post("/registro")
def registro(d: Registro, db=Depends(get_db)):
    if db.execute("SELECT 1 FROM usuario WHERE email = %s", (d.email.lower(),)).fetchone():
        raise HTTPException(409, "Ya existe una cuenta con ese correo.")
    u = db.execute("INSERT INTO usuario (email, nombre, hash_password) VALUES (%s,%s,%s) RETURNING id",
                   (d.email.lower(), d.nombre, hash_password(d.password))).fetchone()
    o = db.execute("INSERT INTO organizacion (nombre, tipo) VALUES (%s,%s) RETURNING id",
                   (d.organizacion, d.tipo)).fetchone()
    db.execute("INSERT INTO membresia VALUES (%s,%s,'admin')", (o["id"], u["id"]))
    return {"token": crear_token(u["id"], o["id"])}


@router.post("/login")
def login(d: Login, db=Depends(get_db)):
    u = db.execute("SELECT * FROM usuario WHERE email = %s", (d.email.lower(),)).fetchone()
    if not u or not verificar_password(d.password, u["hash_password"]):
        raise HTTPException(401, "Correo o contraseña incorrectos.")
    m = db.execute("SELECT organizacion_id FROM membresia WHERE usuario_id = %s "
                   "AND (%s::uuid IS NULL OR organizacion_id = %s::uuid) ORDER BY organizacion_id LIMIT 1",
                   (u["id"], d.organizacion_id, d.organizacion_id)).fetchone()
    if not m:
        raise HTTPException(403, "La cuenta no pertenece a ninguna organización.")
    return {"token": crear_token(u["id"], m["organizacion_id"])}


@router.get("/yo")
def yo(ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    orgs = db.execute("SELECT o.id, o.nombre, o.tipo, m.rol FROM membresia m JOIN organizacion o "
                      "ON o.id = m.organizacion_id WHERE m.usuario_id = %s", (ctx.usuario_id,)).fetchall()
    return {"usuario_id": ctx.usuario_id, "nombre": ctx.nombre, "rol": ctx.rol,
            "organizacion_id": ctx.organizacion_id, "organizaciones": orgs}


@router.post("/cambiar-organizacion/{org_id}")
def cambiar(org_id: str, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    if not db.execute("SELECT 1 FROM membresia WHERE usuario_id = %s AND organizacion_id = %s",
                      (ctx.usuario_id, org_id)).fetchone():
        raise HTTPException(403, "No perteneces a esa organización.")
    return {"token": crear_token(ctx.usuario_id, org_id)}


@router.get("/miembros")
def miembros(ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    return db.execute("SELECT u.id, u.nombre, u.email, m.rol FROM membresia m JOIN usuario u "
                      "ON u.id = m.usuario_id WHERE m.organizacion_id = %s ORDER BY u.nombre",
                      (ctx.organizacion_id,)).fetchall()


@router.post("/miembros")
def nuevo_miembro(d: NuevoMiembro, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    if ctx.rol != "admin":
        raise HTTPException(403, "Solo un administrador puede añadir miembros.")
    u = db.execute("SELECT id FROM usuario WHERE email = %s", (d.email.lower(),)).fetchone()
    if not u:
        u = db.execute("INSERT INTO usuario (email, nombre, hash_password) VALUES (%s,%s,%s) RETURNING id",
                       (d.email.lower(), d.nombre, hash_password(d.password_inicial))).fetchone()
    db.execute("INSERT INTO membresia VALUES (%s,%s,%s) ON CONFLICT (organizacion_id, usuario_id) "
               "DO UPDATE SET rol = EXCLUDED.rol", (ctx.organizacion_id, u["id"], d.rol))
    return {"usuario_id": u["id"], "rol": d.rol}
