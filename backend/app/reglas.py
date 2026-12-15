"""Diagnóstico por reglas explícitas. Cada ítem guarda la regla aplicada y los resultados que lo sustentan."""
from datetime import date

from .catalogo import RELEVANCIA_POSICION

UMBRAL_CONTEO_FORTALEZA = 80   # % de aciertos
UMBRAL_CONTEO_MEJORA = 50
UMBRAL_ASIMETRIA = 10          # % entre lados

ORDEN = {"mejora": 0, "limitante": 0, "potencial": 1, "fortaleza": 2}
PARES_BILATERALES = [("SALTO_H_IZQ", "SALTO_H_DER"), ("T505_IZQ", "T505_DER"), ("ESTOCADA_IZQ", "ESTOCADA_DER"),
                     ("PASE_CORTO_IZQ", "PASE_CORTO_DER"), ("DEFINICION_IZQ", "DEFINICION_DER")]


def edad(fecha_nac: date, en: date) -> int:
    return en.year - fecha_nac.year - ((en.month, en.day) < (fecha_nac.month, fecha_nac.day))


def relevancia(posicion: str, capacidad_codigo: str) -> int:
    return RELEVANCIA_POSICION.get((posicion or "").strip().lower(), {}).get(capacidad_codigo, 1)


def _buscar_referencia(refs, prueba_id, posicion, edad_j):
    candidatas = [r for r in refs if r["prueba_id"] == prueba_id
                  and (r["posicion"] is None or r["posicion"].lower() == (posicion or "").lower())
                  and (r["edad_min"] is None or edad_j >= r["edad_min"])
                  and (r["edad_max"] is None or edad_j <= r["edad_max"])]
    # la más específica primero: con posición antes que sin posición
    candidatas.sort(key=lambda r: r["posicion"] is None)
    return candidatas[0] if candidatas else None


def categoria_resultado(prueba, res, ref):
    """Devuelve (categoria, regla) para un resultado individual."""
    tipo = prueba["tipo_dato"]
    if tipo == "observacion":
        n = res["valor"]
        if n is None:
            return "sin_evaluar", "Observación sin nivel de rúbrica"
        n = int(n)
        cat = "fortaleza" if n >= 4 else "potencial" if n == 3 else "mejora"
        return cat, f"Rúbrica nivel {n}: 4 = fortaleza, 3 = potencial, 1–2 = a mejorar"
    if tipo == "conteo" and res["aciertos"] is not None and res["intentos"]:
        pct = 100 * res["aciertos"] / res["intentos"]
        cat = ("fortaleza" if pct >= UMBRAL_CONTEO_FORTALEZA else
               "mejora" if pct < UMBRAL_CONTEO_MEJORA else "potencial")
        return cat, (f"{res['aciertos']}/{res['intentos']} aciertos ({pct:.0f} %): ≥{UMBRAL_CONTEO_FORTALEZA} % "
                     f"fortaleza, <{UMBRAL_CONTEO_MEJORA} % a mejorar")
    if ref is None:
        return "sin_referencia", "Sin valor de referencia definido por el entrenador para esta prueba"
    v, bajo, alto = float(res["valor"]), float(ref["umbral_bajo"]), float(ref["umbral_alto"])
    if prueba["mayor_es_mejor"]:
        cat = "fortaleza" if v >= alto else "mejora" if v < bajo else "potencial"
    else:
        cat = "fortaleza" if v <= alto else "mejora" if v > bajo else "potencial"
    return cat, (f"{v:g} {prueba['unidad']} frente a referencia del entrenador "
                 f"(a mejorar: peor que {bajo:g}; fortaleza: {alto:g} o mejor; fuente: {ref['fuente']})")


def diagnosticar(db, jugador, evaluacion, organizacion_id):
    """Devuelve la lista de ítems de diagnóstico (sin guardar)."""
    caps = db.execute("SELECT * FROM capacidad ORDER BY id").fetchall()
    resultados = db.execute(
        """SELECT r.*, p.codigo AS prueba_codigo, p.capacidad_id, p.tipo_dato AS prueba_tipo, p.mayor_es_mejor,
                  p.unidad AS prueba_unidad, p.nombre AS prueba_nombre
           FROM resultado r JOIN prueba p ON p.id = r.prueba_id WHERE r.evaluacion_id = %s""",
        (evaluacion["id"],)).fetchall()
    refs = db.execute("SELECT * FROM referencia WHERE organizacion_id = %s", (organizacion_id,)).fetchall()
    e = edad(jugador["fecha_nacimiento"], evaluacion["fecha"])
    por_codigo = {r["prueba_codigo"]: r for r in resultados}

    items = []
    for cap in caps:
        propios = [r for r in resultados if r["capacidad_id"] == cap["id"]]
        base = "observacion" if cap["area"] in ("tactica", "mental") else "medicion"
        if not propios:
            items.append(dict(capacidad_id=cap["id"], capacidad=cap["codigo"], area=cap["area"],
                              nombre=cap["nombre"], categoria="sin_evaluar", base=base,
                              regla="No hay resultado de esta capacidad en la evaluación", resultado_ids=[]))
            continue
        cats, reglas = [], []
        for r in propios:
            prueba = {"tipo_dato": r["prueba_tipo"], "mayor_es_mejor": r["mayor_es_mejor"],
                      "unidad": r["prueba_unidad"]}
            ref = _buscar_referencia(refs, r["prueba_id"], jugador["posicion_principal"], e)
            c, regla = categoria_resultado(prueba, r, ref)
            cats.append(c)
            reglas.append(f"{r['prueba_nombre']}: {regla}")
        # asimetría entre lados
        for izq, der in PARES_BILATERALES:
            if izq in por_codigo and der in por_codigo and por_codigo[izq]["capacidad_id"] == cap["id"]:
                a, b = float(por_codigo[izq]["valor"]), float(por_codigo[der]["valor"])
                if max(a, b) > 0:
                    asim = abs(a - b) / max(a, b) * 100
                    if asim > UMBRAL_ASIMETRIA:
                        cats.append("mejora")
                        reglas.append(f"Asimetría entre lados de {asim:.0f} % (> {UMBRAL_ASIMETRIA} %)")
        evaluables = [c for c in cats if c in ORDEN]
        if evaluables:
            categoria = min(evaluables, key=lambda c: ORDEN[c])  # manda el peor resultado
        else:
            categoria = cats[0]
        items.append(dict(capacidad_id=cap["id"], capacidad=cap["codigo"], area=cap["area"], nombre=cap["nombre"],
                          categoria=categoria,
                          base="observacion" if all(r["prueba_tipo"] == "observacion" for r in propios) else "medicion",
                          regla=" · ".join(reglas), resultado_ids=[r["id"] for r in propios]))

    # prioridad: solo para lo que hay que mejorar; ordena por relevancia en la posición
    mejorar = [i for i in items if i["categoria"] in ("mejora", "limitante")]
    mejorar.sort(key=lambda i: (-relevancia(jugador["posicion_principal"], i["capacidad"]),
                                i["base"] != "medicion", i["capacidad_id"]))
    for n, i in enumerate(mejorar, 1):
        i["prioridad"] = n
    return items
