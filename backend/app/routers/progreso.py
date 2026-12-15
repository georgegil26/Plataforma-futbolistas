from fastapi import APIRouter, Depends, HTTPException, Query

from ..auth import Contexto, contexto, evaluacion_de_org, jugador_de_org
from ..db import get_db
from ..logica import clasificar_cambio, condiciones_comparables

router = APIRouter(prefix="/api", tags=["progreso"])


def _resultados(db, evaluacion_id):
    return {r["prueba_id"]: r for r in db.execute(
        "SELECT * FROM resultado WHERE evaluacion_id = %s", (evaluacion_id,)).fetchall()}


@router.get("/jugadores/{jugador_id}/comparacion")
def comparar(jugador_id: str, inicial: str | None = Query(None), final: str | None = Query(None),
             ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    """Compara dos evaluaciones. Por defecto: la última 'inicial' y la última 'final' (o la más reciente)."""
    jugador_de_org(db, jugador_id, ctx)
    evs = db.execute("SELECT * FROM evaluacion WHERE jugador_id = %s ORDER BY fecha, creado_en", (jugador_id,)).fetchall()
    if len(evs) < 2 and not (inicial and final):
        raise HTTPException(409, "Hacen falta al menos dos evaluaciones para comparar.")
    if inicial:
        ev_a = evaluacion_de_org(db, inicial, ctx)
    else:
        ev_a = next((e for e in reversed(evs) if e["tipo"] == "inicial"), evs[0])
    if final:
        ev_b = evaluacion_de_org(db, final, ctx)
    else:
        ev_b = next((e for e in reversed(evs) if e["tipo"] == "final" and e["fecha"] > ev_a["fecha"]), evs[-1])
    if ev_a["id"] == ev_b["id"]:
        raise HTTPException(409, "Elige dos evaluaciones distintas.")
    avisos = condiciones_comparables(ev_a, ev_b)
    ra, rb = _resultados(db, ev_a["id"]), _resultados(db, ev_b["id"])
    pruebas = {p["id"]: p for p in db.execute(
        """SELECT p.*, c.nombre AS capacidad, c.area, et.valor AS error_tipico FROM prueba p
           JOIN capacidad c ON c.id = p.capacidad_id
           LEFT JOIN error_tipico et ON et.prueba_id = p.id AND et.organizacion_id = %s""",
        (ctx.organizacion_id,)).fetchall()}
    filas = []
    for pid in sorted(set(ra) | set(rb), key=lambda i: pruebas[i]["orden"]):
        p = pruebas[pid]
        a, b = ra.get(pid), rb.get(pid)
        fila = {"prueba_id": pid, "codigo": p["codigo"], "prueba": p["nombre"], "capacidad": p["capacidad"],
                "area": p["area"], "tipo_dato": p["tipo_dato"], "unidad": p["unidad"],
                "mayor_es_mejor": p["mayor_es_mejor"], "version": p["version"],
                "inicial": a and {k: a[k] for k in ("valor", "aciertos", "intentos", "nivel")},
                "final": b and {k: b[k] for k in ("valor", "aciertos", "intentos", "nivel")}}
        if a is None or b is None:
            fila["veredicto"] = "falta_un_dato"
        elif avisos and p["tipo_dato"] != "observacion":
            fila["veredicto"] = "no_comparable"
            fila["nota"] = " ".join(avisos)
        else:
            fila.update(clasificar_cambio(p, a, b, p["error_tipico"]))
        filas.append(fila)

    objetivos = []
    if ev_b.get("plan_id") or ev_a.get("plan_id"):
        plan_id = ev_a.get("plan_id") or ev_b.get("plan_id")
        for o in db.execute("SELECT o.*, p.nombre, p.mayor_es_mejor, p.unidad, r.valor AS inicial FROM objetivo o "
                            "JOIN prueba p ON p.id = o.prueba_id JOIN resultado r ON r.id = o.resultado_inicial_id "
                            "WHERE o.plan_id = %s", (plan_id,)).fetchall():
            fin = rb.get(o["prueba_id"])
            alcanzado = None
            if fin and fin["valor"] is not None:
                v, t = float(fin["valor"]), float(o["valor_objetivo"])
                alcanzado = v >= t if o["mayor_es_mejor"] else v <= t
            objetivos.append({"prueba": o["nombre"], "unidad": o["unidad"], "inicial": o["inicial"],
                              "objetivo": o["valor_objetivo"], "final": fin and fin["valor"], "alcanzado": alcanzado})
    resumen = {k: sum(f.get("veredicto") == k for f in filas)
               for k in ("mejora", "sin_cambio_claro", "empeora", "mejora_sin_umbral", "empeora_sin_umbral",
                         "cambio_observado", "no_comparable", "falta_un_dato")}
    return {"inicial": ev_a, "final": ev_b, "avisos": avisos, "filas": filas, "objetivos": objetivos,
            "resumen": resumen}


@router.get("/jugadores/{jugador_id}/series")
def series(jugador_id: str, ctx: Contexto = Depends(contexto), db=Depends(get_db)):
    """Evolución de cada prueba en todas las evaluaciones (para las curvas S0–S8)."""
    jugador_de_org(db, jugador_id, ctx)
    filas = db.execute(
        """SELECT p.codigo, p.nombre, p.unidad, p.tipo_dato, p.mayor_es_mejor, c.area, e.id AS evaluacion_id,
                  e.fecha, e.tipo, e.semana_plan, r.valor, r.aciertos, r.intentos
           FROM resultado r JOIN evaluacion e ON e.id = r.evaluacion_id JOIN prueba p ON p.id = r.prueba_id
           JOIN capacidad c ON c.id = p.capacidad_id
           WHERE e.jugador_id = %s ORDER BY p.orden, e.fecha""", (jugador_id,)).fetchall()
    salida = {}
    for f in filas:
        s = salida.setdefault(f["codigo"], {k: f[k] for k in ("codigo", "nombre", "unidad", "tipo_dato",
                                                              "mayor_es_mejor", "area")} | {"puntos": []})
        s["puntos"].append({"fecha": f["fecha"], "tipo": f["tipo"], "semana": f["semana_plan"], "valor": f["valor"],
                            "aciertos": f["aciertos"], "intentos": f["intentos"]})
    return list(salida.values())
