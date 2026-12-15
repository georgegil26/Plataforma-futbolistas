from math import sqrt

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..auth import Contexto, contexto, evaluacion_de_org
from ..db import get_db

router = APIRouter(prefix="/api", tags=["catálogo"])


@router.get("/capacidades")
def capacidades(db=Depends(get_db), ctx: Contexto = Depends(contexto)):
    return db.execute("SELECT * FROM capacidad ORDER BY id").fetchall()


@router.get("/pruebas")
def pruebas(db=Depends(get_db), ctx: Contexto = Depends(contexto)):
    return db.execute(
        """SELECT p.*, c.codigo AS capacidad, c.nombre AS capacidad_nombre, c.area, et.valor AS error_tipico_org,
                  et.fuente AS error_tipico_fuente
           FROM prueba p JOIN capacidad c ON c.id = p.capacidad_id
           LEFT JOIN error_tipico et ON et.prueba_id = p.id AND et.organizacion_id = %s
           WHERE p.activa ORDER BY p.orden""", (ctx.organizacion_id,)).fetchall()


@router.get("/ejercicios")
def ejercicios(db=Depends(get_db), ctx: Contexto = Depends(contexto)):
    return db.execute(
        """SELECT e.*, array(SELECT c.codigo FROM capacidad c WHERE c.id = ANY(e.capacidad_ids)) AS capacidades,
                  (e.organizacion_id IS NULL) AS comun
           FROM ejercicio e WHERE e.organizacion_id IS NULL OR e.organizacion_id = %s ORDER BY e.nombre""",
        (ctx.organizacion_id,)).fetchall()


class Ejercicio(BaseModel):
    nombre: str
    descripcion: str
    capacidades: list[str] = Field(min_length=1)
    material: str | None = None
    dificultad: int | None = Field(None, ge=1, le=5)
    criterios: str | None = None
    variaciones: str | None = None
    posiciones: list[str] = []
    edad_minima: int | None = None
    video_url: str | None = None


@router.post("/ejercicios")
def crear_ejercicio(d: Ejercicio, db=Depends(get_db), ctx: Contexto = Depends(contexto)):
    ctx.exigir_escritura()
    ids = [r["id"] for r in db.execute("SELECT id FROM capacidad WHERE codigo = ANY(%s)", (d.capacidades,))]
    if len(ids) != len(set(d.capacidades)):
        raise HTTPException(400, "Alguna capacidad no existe.")
    return db.execute(
        "INSERT INTO ejercicio (organizacion_id, nombre, descripcion, capacidad_ids, material, dificultad, criterios, "
        "variaciones, posiciones, edad_minima, video_url) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (ctx.organizacion_id, d.nombre, d.descripcion, ids, d.material, d.dificultad, d.criterios, d.variaciones,
         d.posiciones, d.edad_minima, d.video_url)).fetchone()


# --- Referencias del entrenador ---
class Referencia(BaseModel):
    prueba_id: int
    posicion: str | None = None
    edad_min: int | None = None
    edad_max: int | None = None
    umbral_bajo: float
    umbral_alto: float
    fuente: str = Field(min_length=3, description="De dónde sale el valor (criterio propio, estudio, club…)")


@router.get("/referencias")
def referencias(db=Depends(get_db), ctx: Contexto = Depends(contexto)):
    return db.execute("SELECT r.*, p.codigo, p.nombre, p.unidad, p.mayor_es_mejor FROM referencia r "
                      "JOIN prueba p ON p.id = r.prueba_id WHERE r.organizacion_id = %s ORDER BY p.orden",
                      (ctx.organizacion_id,)).fetchall()


@router.post("/referencias")
def crear_referencia(d: Referencia, db=Depends(get_db), ctx: Contexto = Depends(contexto)):
    ctx.exigir_decision()
    p = db.execute("SELECT * FROM prueba WHERE id = %s", (d.prueba_id,)).fetchone()
    if not p:
        raise HTTPException(404, "Prueba no encontrada.")
    bien_ordenado = d.umbral_alto >= d.umbral_bajo if p["mayor_es_mejor"] else d.umbral_alto <= d.umbral_bajo
    if not bien_ordenado:
        raise HTTPException(400, "El umbral de fortaleza debe ser mejor que el umbral de 'a mejorar'.")
    return db.execute(
        "INSERT INTO referencia (organizacion_id, prueba_id, posicion, edad_min, edad_max, umbral_bajo, umbral_alto, "
        "fuente) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (ctx.organizacion_id, d.prueba_id, d.posicion, d.edad_min, d.edad_max, d.umbral_bajo, d.umbral_alto,
         d.fuente)).fetchone()


@router.delete("/referencias/{ref_id}")
def borrar_referencia(ref_id: str, db=Depends(get_db), ctx: Contexto = Depends(contexto)):
    ctx.exigir_decision()
    db.execute("DELETE FROM referencia WHERE id = %s AND organizacion_id = %s", (ref_id, ctx.organizacion_id))
    return {"ok": True}


# --- Error típico ---
class ErrorTipico(BaseModel):
    valor: float = Field(ge=0)
    fuente: str = Field(min_length=3)


@router.put("/pruebas/{prueba_id}/error-tipico")
def fijar_error_tipico(prueba_id: int, d: ErrorTipico, db=Depends(get_db), ctx: Contexto = Depends(contexto)):
    ctx.exigir_decision()
    return db.execute(
        "INSERT INTO error_tipico (organizacion_id, prueba_id, valor, fuente) VALUES (%s,%s,%s,%s) "
        "ON CONFLICT (organizacion_id, prueba_id) DO UPDATE SET valor = EXCLUDED.valor, fuente = EXCLUDED.fuente, "
        "actualizado_en = now() RETURNING *", (ctx.organizacion_id, prueba_id, d.valor, d.fuente)).fetchone()


class PruebaReprueba(BaseModel):
    evaluacion_a: str
    evaluacion_b: str
    guardar: bool = False


@router.post("/error-tipico/prueba-reprueba")
def prueba_reprueba(d: PruebaReprueba, db=Depends(get_db), ctx: Contexto = Depends(contexto)):
    """Estima el error típico con dos evaluaciones del mismo jugador en días seguidos.

    Con un solo jugador: ET = |a − b| / √2. Es una estimación poco precisa; mejora con más pares."""
    a = evaluacion_de_org(db, d.evaluacion_a, ctx)
    b = evaluacion_de_org(db, d.evaluacion_b, ctx)
    if a["jugador_id"] != b["jugador_id"]:
        raise HTTPException(400, "Las dos evaluaciones deben ser del mismo jugador.")
    pares = db.execute(
        """SELECT p.id, p.codigo, p.nombre, p.unidad, ra.valor AS a, rb.valor AS b FROM resultado ra
           JOIN resultado rb ON rb.prueba_id = ra.prueba_id AND rb.evaluacion_id = %s
           JOIN prueba p ON p.id = ra.prueba_id
           WHERE ra.evaluacion_id = %s AND p.tipo_dato = 'instrumental' ORDER BY p.orden""",
        (d.evaluacion_b, d.evaluacion_a)).fetchall()
    salida = []
    for p in pares:
        et = round(abs(float(p["a"]) - float(p["b"])) / sqrt(2), 3)
        salida.append({**p, "error_tipico": et})
        if d.guardar:
            db.execute(
                "INSERT INTO error_tipico (organizacion_id, prueba_id, valor, fuente) VALUES (%s,%s,%s,%s) "
                "ON CONFLICT (organizacion_id, prueba_id) DO UPDATE SET valor = EXCLUDED.valor, "
                "fuente = EXCLUDED.fuente, actualizado_en = now()",
                (ctx.organizacion_id, p["id"], et,
                 f"Prueba–reprueba {a['fecha']} / {b['fecha']} (1 jugador, estimación provisional)"))
    return salida
